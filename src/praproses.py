"""
src/praproses.py — Ekstraksi jendela waktu bertahap (6 fitur/sensor = 96 fitur),
pembagian blok waktu berjeda anti-kebocoran, dan penskalaan khusus di lipatan latih.

Memenuhi Tahap 5.3.2, Bagian 6.2.3, serta pengujian T-VAL-01 dan T-VAL-03.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def muat_konfigurasi(jalur: Path) -> dict[str, Any]:
    with jalur.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def hitung_fitur_jendela(segmen_kohm: np.ndarray) -> np.ndarray:
    """
    Menghitung 6 fitur per sensor untuk satu jendela (panjang_jendela, 16) -> vektor (96,).
    Urutan fitur per sensor s0..s15:
      [mean, std, delta_half, slope_quarter, min, max]
    - delta_half    : rerata paruh akhir (50%..100%) - rerata paruh awal (0%..50%)
    - slope_quarter : rerata kuartal akhir (75%..100%) - rerata kuartal awal (0%..25%)
    Rumus ini identik persis dengan `ekstrak_fitur_jendela` pada `firmware/src/akuisisi.rs`.
    """
    w = segmen_kohm.shape[0]
    paruh = w // 2
    kuartal = max(1, w // 4)

    mean_v = np.mean(segmen_kohm, axis=0, dtype=np.float64)
    std_v = np.std(segmen_kohm, axis=0, ddof=0, dtype=np.float64)
    delta_half = np.mean(segmen_kohm[paruh:, :], axis=0, dtype=np.float64) - np.mean(
        segmen_kohm[:paruh, :], axis=0, dtype=np.float64
    )
    slope_quarter = np.mean(segmen_kohm[w - kuartal :, :], axis=0, dtype=np.float64) - np.mean(
        segmen_kohm[:kuartal, :], axis=0, dtype=np.float64
    )
    min_v = np.min(segmen_kohm, axis=0)
    max_v = np.max(segmen_kohm, axis=0)

    fitur = np.stack([mean_v, std_v, delta_half, slope_quarter, min_v, max_v], axis=1).reshape(-1)
    return fitur.astype(np.float32)


def _parse_chunk(teks_chunk: list[str], sensor_min: float) -> tuple[np.ndarray, int]:
    valid = []
    dibuang = 0
    for ln in teks_chunk:
        bagian = ln.strip().replace(",", " ").split()
        if len(bagian) != 19:
            dibuang += 1
            continue
        try:
            vals = [float(x) for x in bagian]
        except ValueError:
            dibuang += 1
            continue
        valid.append(vals)
    if not valid:
        return np.empty((0, 19), dtype=np.float64), dibuang
    arr = np.asarray(valid, dtype=np.float64)
    mask = np.all(np.isfinite(arr), axis=1) & np.all(arr[:, 3:19] > sensor_min, axis=1)
    dibuang += int(np.sum(~mask))
    return arr[mask], dibuang


def ekstrak_jendela_bertahap(
    jalur_txt: Path,
    jalur_npz: Path,
    konfig: dict[str, Any],
) -> dict[str, Any]:
    """
    Membaca berkas D3 secara bertahap (chunked), mengonversi S_i -> kOhm = 40000/S_i,
    dan mengekstrak jendela waktu berindeks tanpa memuat seluruh berkas ke RAM.
    """
    ds = konfig["dataset"]
    pp = konfig["praproses"]
    ukuran_chunk = int(ds["ukuran_chunk_baris"])
    pembilang = float(ds["konversi_kohm_pembilang"])
    sensor_min = float(ds["nilai_sensor_min_valid"])
    win_len = int(pp["panjang_jendela_baris"])
    stride = int(pp["langkah_geser_baris"])

    daftar_X: list[np.ndarray] = []
    daftar_y: list[np.ndarray] = []
    daftar_start_row: list[int] = []
    daftar_end_row: list[int] = []
    daftar_t_start: list[float] = []
    daftar_t_end: list[float] = []

    carry_arr: np.ndarray | None = None
    global_row_offset = 0
    total_valid_rows = 0
    total_dibuang = 0

    def proses_blok_array(arr_chunk: np.ndarray) -> None:
        nonlocal carry_arr, global_row_offset
        if carry_arr is not None and carry_arr.shape[0] > 0:
            gabung = np.vstack([carry_arr, arr_chunk])
        else:
            gabung = arr_chunk

        n = gabung.shape[0]
        if n < win_len:
            carry_arr = gabung
            return

        sensor_kohm = pembilang / gabung[:, 3:19]
        posisi = 0
        while posisi + win_len <= n:
            segmen = sensor_kohm[posisi : posisi + win_len, :]
            fitur = hitung_fitur_jendela(segmen)
            y_akhir = gabung[posisi + win_len - 1, 1:3].astype(np.float32)
            start_idx = global_row_offset + posisi
            end_idx = start_idx + win_len - 1

            daftar_X.append(fitur)
            daftar_y.append(y_akhir)
            daftar_start_row.append(start_idx)
            daftar_end_row.append(end_idx)
            daftar_t_start.append(float(gabung[posisi, 0]))
            daftar_t_end.append(float(gabung[posisi + win_len - 1, 0]))
            posisi += stride

        carry_arr = gabung[posisi:, :]
        global_row_offset += posisi

    buf: list[str] = []
    with jalur_txt.open("r", encoding="utf-8", errors="replace") as f:
        for idx, line in enumerate(f):
            stripped = line.strip()
            if not stripped:
                continue
            if idx == 0 and (
                stripped.lower().startswith("time")
                or any(ch.isalpha() for ch in stripped.replace("e", "").replace("E", ""))
            ):
                continue
            buf.append(line)
            if len(buf) >= ukuran_chunk:
                arr, n_bad = _parse_chunk(buf, sensor_min)
                buf.clear()
                total_dibuang += n_bad
                if arr.shape[0] > 0:
                    total_valid_rows += arr.shape[0]
                    proses_blok_array(arr)
        if buf:
            arr, n_bad = _parse_chunk(buf, sensor_min)
            buf.clear()
            total_dibuang += n_bad
            if arr.shape[0] > 0:
                total_valid_rows += arr.shape[0]
                proses_blok_array(arr)

    X = np.vstack(daftar_X).astype(np.float32)
    y = np.vstack(daftar_y).astype(np.float32)
    start_row = np.asarray(daftar_start_row, dtype=np.int64)
    end_row = np.asarray(daftar_end_row, dtype=np.int64)
    t_start = np.asarray(daftar_t_start, dtype=np.float64)
    t_end = np.asarray(daftar_t_end, dtype=np.float64)

    jalur_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        jalur_npz,
        X=X,
        y=y,
        start_row=start_row,
        end_row=end_row,
        t_start=t_start,
        t_end=t_end,
        total_valid_rows=np.asarray([total_valid_rows], dtype=np.int64),
        total_dibuang=np.asarray([total_dibuang], dtype=np.int64),
    )

    return {
        "berkas_sumber": jalur_txt.name,
        "total_valid_rows": int(total_valid_rows),
        "total_dibuang": int(total_dibuang),
        "jumlah_jendela": int(X.shape[0]),
        "jumlah_fitur": int(X.shape[1]),
        "panjang_jendela_baris": win_len,
        "langkah_geser_baris": stride,
    }


class PenskalaStandard:
    """
    StandardScaler bebas kebocoran: rerata dan simpangan baku hanya dihitung
    pada lipatan latih (`fit`), lalu diterapkan ke lipatan validasi/uji (`transform`).
    """

    def __init__(self, eps: float = 1e-8) -> None:
        self.eps = eps
        self.rerata_: np.ndarray | None = None
        self.skala_: np.ndarray | None = None

    def fit(self, X_latih: np.ndarray) -> "PenskalaStandard":
        self.rerata_ = np.mean(X_latih, axis=0, dtype=np.float64).astype(np.float32)
        std = np.std(X_latih, axis=0, ddof=0, dtype=np.float64).astype(np.float32)
        self.skala_ = np.where(std < self.eps, 1.0, std).astype(np.float32)
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        if self.rerata_ is None or self.skala_ is None:
            raise RuntimeError("PenskalaStandard belum di-fit pada data latih.")
        return ((X - self.rerata_) / self.skala_).astype(np.float32)

    def fit_transform(self, X_latih: np.ndarray) -> np.ndarray:
        return self.fit(X_latih).transform(X_latih)


def buat_batas_blok(total_baris: int, jumlah_blok: int) -> list[tuple[int, int]]:
    ukuran = total_baris // jumlah_blok
    batas: list[tuple[int, int]] = []
    for b in range(jumlah_blok):
        awal = b * ukuran
        akhir = (b + 1) * ukuran - 1 if b < jumlah_blok - 1 else total_baris - 1
        batas.append((awal, akhir))
    return batas


def bagi_indeks_blok_dengan_jeda(
    start_row: np.ndarray,
    end_row: np.ndarray,
    blok_kandidat: list[int],
    blok_uji: int,
    batas_blok: list[tuple[int, int]],
    jeda_baris: int,
    panjang_jendela_baris: int,
) -> dict[str, Any]:
    """
    Memisahkan jendela ke sisi latih dan uji berdasarkan blok waktu berurutan,
    membuang jeda selebar >= panjang_jendela_baris di sekitar blok uji.
    """
    if jeda_baris < panjang_jendela_baris:
        raise ValueError(
            f"Lebar jeda ({jeda_baris}) harus >= panjang jendela ({panjang_jendela_baris})."
        )

    uji_awal, uji_akhir = batas_blok[blok_uji]
    mask_uji = (start_row >= uji_awal) & (end_row <= uji_akhir)

    mask_blok_latih = np.zeros_like(mask_uji)
    for b in blok_kandidat:
        if b == blok_uji:
            continue
        b_awal, b_akhir = batas_blok[b]
        mask_blok_latih |= (start_row >= b_awal) & (end_row <= b_akhir)

    zona_terlarang_awal = uji_awal - jeda_baris
    zona_terlarang_akhir = uji_akhir + jeda_baris
    mask_aman_jeda = (end_row < zona_terlarang_awal) | (start_row > zona_terlarang_akhir)
    mask_latih = mask_blok_latih & mask_aman_jeda

    semua_awal = min(batas_blok[b][0] for b in blok_kandidat)
    semua_akhir = max(batas_blok[b][1] for b in blok_kandidat)
    mask_dalam_kandidat = (start_row >= semua_awal) & (end_row <= semua_akhir)
    jumlah_dibuang_total = int(np.sum(mask_dalam_kandidat & ~(mask_latih | mask_uji)))
    jumlah_dibuang_jeda = int(np.sum(mask_blok_latih & ~mask_aman_jeda))

    idx_latih = np.where(mask_latih)[0]
    idx_uji = np.where(mask_uji)[0]

    # Verifikasi keras anti-kebocoran jendela dan jeda minimum
    if idx_latih.size > 0 and idx_uji.size > 0:
        min_uji_start = int(np.min(start_row[idx_uji]))
        max_uji_end = int(np.max(end_row[idx_uji]))
        tumpang = np.any(
            (end_row[idx_latih] >= min_uji_start - jeda_baris)
            & (start_row[idx_latih] <= max_uji_end + jeda_baris)
        )
        if tumpang:
            raise AssertionError("Kebocoran jendela atau pelanggaran zona jeda terdeteksi!")

    return {
        "idx_latih": idx_latih,
        "idx_uji": idx_uji,
        "jumlah_dibuang_jeda": jumlah_dibuang_jeda,
        "jumlah_dibuang_total": jumlah_dibuang_total,
    }


def jalankan_uji_unit() -> None:
    """Uji unit T-VAL-01 dan T-VAL-03: penskalaan hanya di latih & jeda bebas bocor."""
    rng = np.random.default_rng(20260503)
    X_latih = rng.normal(loc=12.0, scale=2.5, size=(200, 6)).astype(np.float32)
    X_uji = np.full((60, 6), 5000.0, dtype=np.float32)
    sk = PenskalaStandard().fit(X_latih)
    assert np.all(np.abs(sk.rerata_ - 12.0) < 1.0), "Penskala tercemar data uji!"
    _ = sk.transform(X_uji)

    # Uji bentuk & nilai fitur jendela 6 fitur/sensor
    seg = np.linspace(10.0, 20.0, 1000, dtype=np.float64)[:, None] * np.ones((1, 16))
    f = hitung_fitur_jendela(seg)
    assert f.shape == (96,)
    assert abs(float(f[0]) - 15.0) < 1e-3  # mean
    assert float(f[2]) > 4.9               # delta_half ~ 5.0
    assert float(f[3]) > 7.4               # slope_quarter ~ 7.5

    start_row = np.arange(0, 12000, 500, dtype=np.int64)
    end_row = start_row + 999
    batas = buat_batas_blok(13000, 3)
    res = bagi_indeks_blok_dengan_jeda(
        start_row, end_row, blok_kandidat=[0, 1, 2], blok_uji=1,
        batas_blok=batas, jeda_baris=2000, panjang_jendela_baris=1000,
    )
    assert res["idx_latih"].size > 0 and res["idx_uji"].size > 0
    assert res["jumlah_dibuang_jeda"] > 0
    print("[praproses] Uji unit T-VAL-01 & T-VAL-03 (96 fitur + blok berjeda) LULUS.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pra-pemrosesan jendela waktu D3")
    parser.add_argument("--config", default="src/konfigurasi.yaml")
    parser.add_argument("--uji-unit", action="store_true")
    args = parser.parse_args()

    if args.uji_unit:
        jalankan_uji_unit()
        return

    konfig = muat_konfigurasi(Path(args.config))
    ds = konfig["dataset"]
    dir_raw = Path(ds["direktori_raw"])
    dir_int = Path(ds["direktori_interim"])
    dir_int.mkdir(parents=True, exist_ok=True)

    ringkasan = {}
    for kamp in ds["kampanye"]:
        nama = kamp["nama"]
        jalur_txt = dir_raw / kamp["berkas"]
        jalur_npz = dir_int / f"{nama}_jendela.npz"
        print(f"[praproses] Ekstraksi jendela {nama} -> {jalur_npz} ...")
        meta = ekstrak_jendela_bertahap(jalur_txt, jalur_npz, konfig)
        ringkasan[nama] = meta
        print(f"[praproses] {nama}: {meta}")

    (dir_int / "ringkasan_praproses.json").write_text(
        json.dumps(ringkasan, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
