"""
tools/ekspor_bobot.py — Mengekspor bobot terlatih (TinyMLP int8 simetris) ke firmware/src/model.rs
secara deterministik, memeriksa anggaran memori (Gerbang G3), dan mencatat hash SHA-256.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def muat_konfigurasi(jalur: Path) -> dict[str, Any]:
    with jalur.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def hitung_sha256(jalur: Path) -> str:
    h = hashlib.sha256()
    with jalur.open("rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def kuantisasi_simetris_int8_per_kanal(w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Kuantisasi int8 simetris per kanal keluaran (perbaikan Gerbang G3)."""
    maks = np.max(np.abs(w), axis=0)
    skala = np.where(maks > 1e-12, maks / 127.0, 1.0).astype(np.float32)
    q = np.clip(np.round(w / skala[None, :]), -127, 127).astype(np.int8)
    return q, skala


def format_f32_array(arr: np.ndarray, per_baris: int = 8) -> str:
    vals = [f"{float(v):.9g}_f32" for v in arr.reshape(-1)]
    baris = [
        "    " + ", ".join(vals[i : i + per_baris])
        for i in range(0, len(vals), per_baris)
    ]
    return "[\n" + ",\n".join(baris) + "\n]"


def format_i8_2d(arr_2d: np.ndarray) -> str:
    mat = arr_2d.T  # shape: (out_dim, in_dim)
    baris_luar = []
    for row in mat:
        elems = ", ".join(str(int(x)) for x in row)
        baris_luar.append(f"    [{elems}]")
    return "[\n" + ",\n".join(baris_luar) + "\n]"


def main() -> None:
    parser = argparse.ArgumentParser(description="Ekspor bobot TinyMLP ke firmware/src/model.rs")
    parser.add_argument("--config", default="src/konfigurasi.yaml")
    parser.add_argument("--model", default="")
    parser.add_argument("--keluar", default="firmware/src/model.rs")
    args = parser.parse_args()

    konfig = muat_konfigurasi(Path(args.config))
    kampanye = konfig["pelatihan"]["kampanye_utama"]
    jalur_model = Path(args.model) if args.model else Path(f"hasil/model_P3_{kampanye}.npz")
    if not jalur_model.exists():
        raise FileNotFoundError(f"Berkas model tidak ditemukan: {jalur_model}")

    sha_model = hitung_sha256(jalur_model)
    m = np.load(jalur_model)
    rerata = m["rerata"].astype(np.float32)
    skala_fitur = m["skala"].astype(np.float32)
    w0, b0 = m["w0"].astype(np.float32), m["b0"].astype(np.float32)
    w1, b1 = m["w1"].astype(np.float32), m["b1"].astype(np.float32)
    w2, b2 = m["w2"].astype(np.float32), m["b2"].astype(np.float32)

    q0, s0 = kuantisasi_simetris_int8_per_kanal(w0)
    q1, s1 = kuantisasi_simetris_int8_per_kanal(w1)
    q2, s2 = kuantisasi_simetris_int8_per_kanal(w2)

    n_fitur = int(rerata.shape[0])
    h1 = int(w0.shape[1])
    h2 = int(w1.shape[1])
    n_target = int(w2.shape[1])

    ukuran_bobot_byte = (
        q0.nbytes + q1.nbytes + q2.nbytes
        + s0.nbytes + s1.nbytes + s2.nbytes
        + b0.nbytes + b1.nbytes + b2.nbytes
        + rerata.nbytes + skala_fitur.nbytes
    )
    penyangga_kerja_byte = (n_fitur + 2 * max(h1, h2)) * 4

    anggaran = konfig["anggaran_perangkat"]
    if ukuran_bobot_byte > int(anggaran["max_bobot_byte"]):
        raise RuntimeError(
            f"Gerbang G3 GAGAL: ukuran bobot {ukuran_bobot_byte} B > batas {anggaran['max_bobot_byte']} B"
        )
    if penyangga_kerja_byte > int(anggaran["max_penyangga_byte"]):
        raise RuntimeError(
            f"Gerbang G3 GAGAL: penyangga kerja {penyangga_kerja_byte} B > batas {anggaran['max_penyangga_byte']} B"
        )

    kode_rust = f"""// DIBANGKITKAN OLEH tools/ekspor_bobot.py -- JANGAN DIEDIT MANUAL.
// sumber_model   : {jalur_model.as_posix()}
// sha256_model   : {sha_model}
// kampanye       : {kampanye}
// seed           : {konfig['seed']}
// skema          : int8 simetris per kanal keluaran (perbaikan Gerbang G3)
// ukuran_bobot   : {ukuran_bobot_byte} byte (anggaran: {anggaran['max_bobot_byte']} byte)
// penyangga_kerja: {penyangga_kerja_byte} byte (anggaran: {anggaran['max_penyangga_byte']} byte)

pub const MODEL_ID: &str = "P3-{kampanye}-v1";
pub const MODEL_SHA256: &str = "{sha_model}";
pub const KAMPANYE_MODEL: &str = "{kampanye}";

pub const JUMLAH_FITUR: usize = {n_fitur};
pub const JUMLAH_H1: usize = {h1};
pub const JUMLAH_H2: usize = {h2};
pub const JUMLAH_TARGET: usize = {n_target};

pub const UKURAN_BOBOT_BYTE: usize = {ukuran_bobot_byte};
pub const PENYANGGA_KERJA_BYTE: usize = {penyangga_kerja_byte};

// Parameter penskalaan dihitung HANYA dari lipatan latih (B0..B4).
pub const FITUR_RERATA: [f32; JUMLAH_FITUR] = {format_f32_array(rerata)};
pub const FITUR_SKALA: [f32; JUMLAH_FITUR] = {format_f32_array(skala_fitur)};

// Lapis 0: {n_fitur} -> {h1} (ReLU)
pub const W0_Q: [[i8; JUMLAH_FITUR]; JUMLAH_H1] = {format_i8_2d(q0)};
pub const W0_SKALA: [f32; JUMLAH_H1] = {format_f32_array(s0)};
pub const B0: [f32; JUMLAH_H1] = {format_f32_array(b0)};

// Lapis 1: {h1} -> {h2} (ReLU)
pub const W1_Q: [[i8; JUMLAH_H1]; JUMLAH_H2] = {format_i8_2d(q1)};
pub const W1_SKALA: [f32; JUMLAH_H2] = {format_f32_array(s1)};
pub const B1: [f32; JUMLAH_H2] = {format_f32_array(b1)};

// Lapis 2: {h2} -> {n_target} (Linear, keluaran langsung dalam ppm)
pub const W2_Q: [[i8; JUMLAH_H2]; JUMLAH_TARGET] = {format_i8_2d(q2)};
pub const W2_SKALA: [f32; JUMLAH_TARGET] = {format_f32_array(s2)};
pub const B2: [f32; JUMLAH_TARGET] = {format_f32_array(b2)};
"""

    jalur_keluar = Path(args.keluar)
    jalur_keluar.parent.mkdir(parents=True, exist_ok=True)
    jalur_keluar.write_text(kode_rust, encoding="utf-8")
    sha_rs = hitung_sha256(jalur_keluar)
    Path("hasil").mkdir(parents=True, exist_ok=True)
    Path("hasil/model_rs.sha256").write_text(
        f"{sha_rs}  {jalur_keluar.as_posix()}\n", encoding="utf-8"
    )
    print(
        f"[ekspor] {jalur_keluar} dibangkitkan (bobot={ukuran_bobot_byte} B, "
        f"penyangga={penyangga_kerja_byte} B, SHA-256={sha_rs})"
    )


if __name__ == "__main__":
    main()
