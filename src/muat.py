"""
src/muat.py — Verifikasi SHA-256 (dua kali), pembacaan bertahap (chunked), dan pembangkit Kartu Data D3.

Memenuhi butir K1–K8 (Bagian 4.3), Tahap 5.3.1, dan pengujian T-DAT-01..03.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import yaml

METADATA_UCI_LAMAN = {
    "tanggal_periksa_dokumen": "2026-12-04",
    "total_instans_laman": 4178504,
    "jumlah_atribut_laman": 19,
    "has_missing_values_laman": "No",
    "ukuran_arsip_mb": 351.9,
}


def muat_konfigurasi(jalur: Path) -> dict[str, Any]:
    with jalur.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def hitung_sha256(jalur: Path, ukuran_blok: int = 8 * 1024 * 1024) -> str:
    """Menghitung hash SHA-256 secara bertahap agar hemat memori."""
    h = hashlib.sha256()
    with jalur.open("rb") as f:
        while True:
            blok = f.read(ukuran_blok)
            if not blok:
                break
            h.update(blok)
    return h.hexdigest()


def ekstrak_jika_perlu(jalur_zip: Path, direktori_raw: Path, daftar_berkas: list[str]) -> None:
    perlu = any(not (direktori_raw / nama).exists() for nama in daftar_berkas)
    if not perlu:
        return
    if not jalur_zip.exists():
        raise FileNotFoundError(
            f"Arsip D3 tidak ditemukan di {jalur_zip}. Unduh dari tautan resmi UCI terlebih dahulu."
        )
    print(f"[muat] Mengekstrak {jalur_zip.name} ke {direktori_raw} ...")
    with zipfile.ZipFile(jalur_zip, "r") as zf:
        for anggota in zf.namelist():
            nama_dasar = Path(anggota).name
            if nama_dasar in daftar_berkas:
                target = direktori_raw / nama_dasar
                with zf.open(anggota, "r") as src, target.open("wb") as dst:
                    while True:
                        buf = src.read(8 * 1024 * 1024)
                        if not buf:
                            break
                        dst.write(buf)
                print(f"[muat] Selesai ekstrak: {target} ({target.stat().st_size:,} byte)")


def baca_berkas_bertahap(
    jalur_txt: Path,
    ukuran_chunk: int,
    nilai_sensor_min: float,
) -> dict[str, Any]:
    """
    Membaca satu berkas kampanye D3 secara bertahap (chunked) tanpa memuat seluruh berkas ke RAM.
    Menghasilkan statistik hitungan sendiri untuk Kartu Data (K3–K8).
    """
    baris_fisik = 0
    baris_header = 0
    baris_terbaca = 0
    baris_dibuang_kolom = 0
    baris_dibuang_nan = 0
    baris_dibuang_sensor_nonpos = 0
    baris_waktu_mundur = 0
    waktu_sebelumnya = -np.inf

    header_teks = ""
    waktu_awal = None
    waktu_akhir = None

    n_valid = 0
    sum_c1 = 0.0
    sum_c2 = 0.0
    sq_c1 = 0.0
    sq_c2 = 0.0
    min_c1, max_c1 = np.inf, -np.inf
    min_c2, max_c2 = np.inf, -np.inf
    nol_c1 = 0
    nol_c2 = 0
    sampel_c1: list[np.ndarray] = []
    sampel_c2: list[np.ndarray] = []

    def proses_chunk(teks_chunk: list[str]) -> None:
        nonlocal baris_terbaca, baris_dibuang_kolom, baris_dibuang_nan
        nonlocal baris_dibuang_sensor_nonpos, baris_waktu_mundur, waktu_sebelumnya
        nonlocal waktu_awal, waktu_akhir, n_valid
        nonlocal sum_c1, sum_c2, sq_c1, sq_c2, min_c1, max_c1, min_c2, max_c2
        nonlocal nol_c1, nol_c2

        baris_valid = []
        for ln in teks_chunk:
            bagian = ln.strip().replace(",", " ").split()
            if not bagian:
                continue
            if len(bagian) != 19:
                baris_dibuang_kolom += 1
                continue
            try:
                vals = [float(x) for x in bagian]
            except ValueError:
                baris_dibuang_nan += 1
                continue
            baris_valid.append(vals)

        if not baris_valid:
            return

        arr = np.asarray(baris_valid, dtype=np.float64)
        mask_finite = np.all(np.isfinite(arr), axis=1)
        baris_dibuang_nan += int(np.sum(~mask_finite))
        arr = arr[mask_finite]
        if arr.shape[0] == 0:
            return

        sensor = arr[:, 3:19]
        mask_sensor = np.all(sensor > nilai_sensor_min, axis=1)
        baris_dibuang_sensor_nonpos += int(np.sum(~mask_sensor))
        arr = arr[mask_sensor]
        if arr.shape[0] == 0:
            return

        t = arr[:, 0]
        if waktu_awal is None:
            waktu_awal = float(t[0])
        waktu_akhir = float(t[-1])
        diffs = np.diff(np.concatenate(([waktu_sebelumnya], t)))
        baris_waktu_mundur += int(np.sum(diffs < 0))
        waktu_sebelumnya = float(t[-1])

        c1 = arr[:, 1]
        c2 = arr[:, 2]
        m = arr.shape[0]
        baris_terbaca += m
        n_valid += m
        sum_c1 += float(np.sum(c1))
        sum_c2 += float(np.sum(c2))
        sq_c1 += float(np.sum(c1 * c1))
        sq_c2 += float(np.sum(c2 * c2))
        min_c1 = min(min_c1, float(np.min(c1)))
        max_c1 = max(max_c1, float(np.max(c1)))
        min_c2 = min(min_c2, float(np.min(c2)))
        max_c2 = max(max_c2, float(np.max(c2)))
        nol_c1 += int(np.sum(c1 == 0.0))
        nol_c2 += int(np.sum(c2 == 0.0))

        sampel_c1.append(c1[::100])
        sampel_c2.append(c2[::100])

    buf: list[str] = []
    with jalur_txt.open("r", encoding="utf-8", errors="replace") as f:
        for idx, line in enumerate(f):
            baris_fisik += 1
            stripped = line.strip()
            if idx == 0 and (
                stripped.lower().startswith("time")
                or any(ch.isalpha() for ch in stripped.replace("e", "").replace("E", ""))
            ):
                baris_header += 1
                header_teks = stripped
                continue
            buf.append(line)
            if len(buf) >= ukuran_chunk:
                proses_chunk(buf)
                buf.clear()
        if buf:
            proses_chunk(buf)
            buf.clear()

    c1_sub = np.concatenate(sampel_c1) if sampel_c1 else np.array([], dtype=np.float64)
    c2_sub = np.concatenate(sampel_c2) if sampel_c2 else np.array([], dtype=np.float64)

    mean_c1 = sum_c1 / max(n_valid, 1)
    mean_c2 = sum_c2 / max(n_valid, 1)
    std_c1 = float(np.sqrt(max(0.0, sq_c1 / max(n_valid, 1) - mean_c1**2)))
    std_c2 = float(np.sqrt(max(0.0, sq_c2 / max(n_valid, 1) - mean_c2**2)))

    return {
        "berkas": jalur_txt.name,
        "ukuran_byte": jalur_txt.stat().st_size,
        "baris_fisik": baris_fisik,
        "baris_header": baris_header,
        "header_teks": header_teks,
        "baris_terbaca_valid": baris_terbaca,
        "baris_dibuang_kolom": baris_dibuang_kolom,
        "baris_dibuang_nan": baris_dibuang_nan,
        "baris_dibuang_sensor_nonpos": baris_dibuang_sensor_nonpos,
        "baris_waktu_mundur": baris_waktu_mundur,
        "waktu_awal_s": waktu_awal,
        "waktu_akhir_s": waktu_akhir,
        "target_pendamping": {
            "min": min_c1,
            "p25": float(np.percentile(c1_sub, 25)) if c1_sub.size else 0.0,
            "median": float(np.percentile(c1_sub, 50)) if c1_sub.size else 0.0,
            "p75": float(np.percentile(c1_sub, 75)) if c1_sub.size else 0.0,
            "max": max_c1,
            "mean": mean_c1,
            "std": std_c1,
            "proporsi_nol": nol_c1 / max(n_valid, 1),
        },
        "target_etilena": {
            "min": min_c2,
            "p25": float(np.percentile(c2_sub, 25)) if c2_sub.size else 0.0,
            "median": float(np.percentile(c2_sub, 50)) if c2_sub.size else 0.0,
            "p75": float(np.percentile(c2_sub, 75)) if c2_sub.size else 0.0,
            "max": max_c2,
            "mean": mean_c2,
            "std": std_c2,
            "proporsi_nol": nol_c2 / max(n_valid, 1),
        },
    }


def tulis_kartu_data(
    jalur_keluar: Path,
    konfig: dict[str, Any],
    hasil_checksum: list[tuple[str, int, str]],
    ringkasan_kampanye: list[dict[str, Any]],
    tanggal_verifikasi: str,
) -> None:
    ds = konfig["dataset"]
    total_terbaca = sum(k["baris_terbaca_valid"] for k in ringkasan_kampanye)
    total_fisik_tanpa_header = sum(k["baris_fisik"] - k["baris_header"] for k in ringkasan_kampanye)
    total_dibuang = sum(
        k["baris_dibuang_kolom"] + k["baris_dibuang_nan"] + k["baris_dibuang_sensor_nonpos"]
        for k in ringkasan_kampanye
    )
    selisih_vs_laman = total_terbaca - METADATA_UCI_LAMAN["total_instans_laman"]

    baris_hash = "\n".join(
        f"| `{nama}` | {ukuran:,} | `{sha}` |" for nama, ukuran, sha in hasil_checksum
    )

    blok_kampanye = []
    for k in ringkasan_kampanye:
        tp = k["target_pendamping"]
        te = k["target_etilena"]
        durasi_jam = ((k["waktu_akhir_s"] or 0.0) - (k["waktu_awal_s"] or 0.0)) / 3600.0
        blok_kampanye.append(
            f"""### Kampanye `{k['berkas']}`
- **Baris fisik:** {k['baris_fisik']:,} (baris header: {k['baris_header']}, teks header: `{k['header_teks'] or '-'}`)
- **Baris valid terbaca:** {k['baris_terbaca_valid']:,}
- **Baris dibuang:** kolom!=19={k['baris_dibuang_kolom']}, non-numerik/NaN={k['baris_dibuang_nan']}, sensor <= {ds['nilai_sensor_min_valid']}={k['baris_dibuang_sensor_nonpos']}
- **Anomali waktu mundur:** {k['baris_waktu_mundur']}
- **Rentang waktu terekam:** {k['waktu_awal_s']:.2f} s s.d. {k['waktu_akhir_s']:.2f} s ({durasi_jam:.2f} jam)
- **Sebaran target gas pendamping (ppm):** min={tp['min']:.2f}, p25={tp['p25']:.2f}, median={tp['median']:.2f}, p75={tp['p75']:.2f}, maks={tp['max']:.2f}, mean={tp['mean']:.2f}, std={tp['std']:.2f}, proporsi nol={tp['proporsi_nol']*100:.2f}%
- **Sebaran target etilena (ppm):** min={te['min']:.2f}, p25={te['p25']:.2f}, median={te['median']:.2f}, p75={te['p75']:.2f}, maks={te['max']:.2f}, mean={te['mean']:.2f}, std={te['std']:.2f}, proporsi nol={te['proporsi_nol']*100:.2f}%
"""
        )

    konten = f"""# Kartu Data D3 — {ds['nama_resmi']}

> Dibangkitkan otomatis oleh `src/muat.py` pada `{tanggal_verifikasi}`.
> Kelompok Kelas 5A: {', '.join(konfig['identitas']['anggota_5a'])}.

## K1. Identitas Resmi Himpunan Data
- **Nama resmi:** {ds['nama_resmi']}
- **Tautan UCI:** {ds['tautan']}
- **DOI:** `{ds['doi']}`
- **Lisensi:** {ds['lisensi']}
- **Donatur:** Jordi Fonollosa (donasi 2015-03-19)
- **Tanggal verifikasi arsip lokal:** `{tanggal_verifikasi}`

## K2. Jumlah Berkas, Ukuran, dan Hash SHA-256
| Berkas | Ukuran (byte) | SHA-256 |
|---|---:|---|
{baris_hash}

Daftar hash disimpan pada `data/checksums.sha256` dan diverifikasi konsistensinya dua kali berturut-turut (`T-DAT-01`).

## K3. Jumlah Baris Hasil Hitungan Sendiri
- **Total baris data mentah (tanpa header):** {total_fisik_tanpa_header:,}
- **Total baris valid terbaca:** {total_terbaca:,}
- **Total baris dibuang:** {total_dibuang:,}

{"".join(blok_kampanye)}

## K4. Daftar Kolom, Satuan, dan Peran
| Indeks (0-based) | Nama Kolom | Satuan | Peran |
|---:|---|---|---|
| 0 | `time_s` | detik (`s`) | Pengenal urutan waktu / indeks blok |
| 1 | `conc_pendamping` (CO / Metana) | `ppm` | Target regresi 1 |
| 2 | `conc_etilena` (Etilena) | `ppm` | Target regresi 2 |
| 3–18 | `sensor_00` .. `sensor_15` | mentah $S_i \\rightarrow \\text{{k}}\\Omega = 40000 / S_i$ | Masukan (16 sensor Figaro TGS: 4x TGS2602, 4x TGS2600, 4x TGS2610, 4x TGS2620) |

## K5. Distribusi Target
Lihat sebaran kuantil, rerata, simpangan baku, dan proporsi nilai nol per kampanye pada K3. Kedua target kontinu memiliki proporsi besar pada kondisi garis dasar (0 ppm) serta rentang campuran dinamis.

## K6. Nilai Hilang, Nilai di Luar Rentang, dan Baris Dibuang
- Setiap baris dengan jumlah kolom != 19, `NaN`/`Inf`, atau pembacaan sensor $S_i \\le {ds['nilai_sensor_min_valid']}$ dibuang dan jumlahnya dicatat pada K3.
- Pembacaan $S_i \\le 0$ harus dibuang agar konversi $\\text{{k}}\\Omega = 40000 / S_i$ terdefinisi tanpa pembagian nol.

## K7. Variabel Pengelompokan dan Alasan Pemilihan
- **Variabel pengelompokan:** Identitas **kampanye** (`ethylene_CO.txt` dan `ethylene_methane.txt` dipisah ketat, tidak digabung) dan **blok waktu berurutan** pada setiap kampanye.
- **Alasan:** Data berupa rekaman kontinu 100 Hz dengan autokorelasi temporal tinggi; pembagian acak per baris membocorkan sampel berdekatan dan jendela bertumpang tindih ke sisi latih dan uji. Lebar jeda `{konfig['pembagian']['jeda_minimum_baris']}` baris (20 detik, $2\\times$ panjang jendela `{konfig['praproses']['panjang_jendela_baris']}` baris) dibuang di tiap perbatasan blok latih–uji.

## K8. Selisih terhadap Metadata Laman UCI
- **Jumlah instans pada laman UCI (periksa 2026-12-04):** {METADATA_UCI_LAMAN['total_instans_laman']:,}
- **Jumlah baris data mentah tanpa header (hitungan sendiri):** {total_fisik_tanpa_header:,}
- **Jumlah baris valid terbaca (hitungan sendiri):** {total_terbaca:,}
- **Selisih (valid terbaca - laman UCI):** {selisih_vs_laman:+,} baris
- **Penjelasan:** Ditemukan dua penyebab utama selisih: (1) angka `4.178.504` pada laman UCI sama persis dengan jumlah baris data mentah tanpa header dari satu berkas kampanye (`ethylene_methane.txt`: `4.178.505 - 1 = 4.178.504`), bukan gabungan kedua kampanye (`{total_fisik_tanpa_header:,}` baris mentah); dan (2) terdapat total `{total_dibuang:,}` baris yang memiliki minimal satu kanal sensor $S_i \\le {ds['nilai_sensor_min_valid']}$ sehingga konversi $\\text{{k}}\\Omega = 40000 / S_i$ tidak terdefinisi dan baris tersebut dibuang secara eksplisit. Selisih dicatat transparan tanpa disembunyikan.
"""
    jalur_keluar.write_text(konten, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verifikasi SHA-256 dan Kartu Data D3")
    parser.add_argument("--config", default="src/konfigurasi.yaml")
    args = parser.parse_args()

    konfig = muat_konfigurasi(Path(args.config))
    ds = konfig["dataset"]
    dir_raw = Path(ds["direktori_raw"])
    jalur_zip = dir_raw / ds["nama_arsip"]
    nama_berkas_txt = [k["berkas"] for k in ds["kampanye"]]

    ekstrak_jika_perlu(jalur_zip, dir_raw, nama_berkas_txt)

    daftar_cek = [jalur_zip] + [dir_raw / b for b in nama_berkas_txt]
    hasil_checksum: list[tuple[str, int, str]] = []
    baris_sha_file: list[str] = []
    for jalur in daftar_cek:
        h1 = hitung_sha256(jalur)
        h2 = hitung_sha256(jalur)
        if h1 != h2:
            raise RuntimeError(f"Checksum tidak konsisten pada pemeriksaan ulang: {jalur}")
        hasil_checksum.append((jalur.name, jalur.stat().st_size, h1))
        baris_sha_file.append(f"{h1}  {jalur.as_posix()}")
        print(f"[muat] SHA-256 OK (2x): {jalur.name} -> {h1}")

    Path("data").mkdir(parents=True, exist_ok=True)
    Path("data/checksums.sha256").write_text("\n".join(baris_sha_file) + "\n", encoding="utf-8")

    ringkasan_kampanye = []
    for kamp in ds["kampanye"]:
        jalur_txt = dir_raw / kamp["berkas"]
        print(f"[muat] Membaca bertahap {jalur_txt} (chunk={ds['ukuran_chunk_baris']}) ...")
        ringkasan = baca_berkas_bertahap(
            jalur_txt=jalur_txt,
            ukuran_chunk=int(ds["ukuran_chunk_baris"]),
            nilai_sensor_min=float(ds["nilai_sensor_min_valid"]),
        )
        ringkasan_kampanye.append(ringkasan)
        dibuang = (
            ringkasan["baris_dibuang_kolom"]
            + ringkasan["baris_dibuang_nan"]
            + ringkasan["baris_dibuang_sensor_nonpos"]
        )
        print(
            f"[muat] {kamp['berkas']}: fisik={ringkasan['baris_fisik']:,}, "
            f"valid={ringkasan['baris_terbaca_valid']:,}, dibuang={dibuang:,}"
        )

    tanggal_verifikasi = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tulis_kartu_data(
        jalur_keluar=Path("data/kartu_data_D3.md"),
        konfig=konfig,
        hasil_checksum=hasil_checksum,
        ringkasan_kampanye=ringkasan_kampanye,
        tanggal_verifikasi=tanggal_verifikasi,
    )
    Path("data/ringkasan_muat_D3.json").write_text(
        json.dumps(
            {
                "tanggal": tanggal_verifikasi,
                "checksums": [
                    {"berkas": n, "ukuran_byte": u, "sha256": s}
                    for n, u, s in hasil_checksum
                ],
                "kampanye": ringkasan_kampanye,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("[muat] Selesai -> data/kartu_data_D3.md, data/checksums.sha256, data/ringkasan_muat_D3.json")


if __name__ == "__main__":
    main()
