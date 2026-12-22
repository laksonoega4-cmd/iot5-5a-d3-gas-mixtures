"""
tools/buat_vektor_acuan.py — Memilih >= 100 vektor uji acuan dari sisi uji beku B5 (termasuk kasus batas),
menyimpan hasil/vektor_acuan.csv, dan membangkitkan firmware/src/vektor_acuan.rs.

Memenuhi Bagian 7.4 serta pengujian T-INF-01 dan T-INF-02.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from latih import prediksi_mlp_simulasi_int8  # noqa: E402


def muat_konfigurasi(jalur: Path) -> dict[str, Any]:
    with jalur.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def pilih_indeks_kasus_batas(X_uji: np.ndarray, y_uji: np.ndarray, jumlah_total: int) -> np.ndarray:
    n = X_uji.shape[0]
    wajib: list[int] = [
        int(np.argmin(y_uji[:, 0])),
        int(np.argmax(y_uji[:, 0])),
        int(np.argmin(y_uji[:, 1])),
        int(np.argmax(y_uji[:, 1])),
        int(np.argmax(y_uji[:, 0] + y_uji[:, 1])),
    ]
    norms = np.linalg.norm(X_uji, axis=1)
    wajib.extend([int(np.argmin(norms)), int(np.argmax(norms))])
    for col in range(min(12, X_uji.shape[1])):
        wajib.append(int(np.argmin(X_uji[:, col])))
        wajib.append(int(np.argmax(X_uji[:, col])))

    terpilih: list[int] = []
    sudah: set[int] = set()
    for idx in wajib:
        if idx not in sudah:
            terpilih.append(idx)
            sudah.add(idx)

    sisa_perlu = max(0, jumlah_total - len(terpilih))
    if sisa_perlu > 0:
        grid = np.linspace(0, n - 1, sisa_perlu * 2, dtype=int)
        for idx in grid:
            i = int(idx)
            if i not in sudah:
                terpilih.append(i)
                sudah.add(i)
            if len(terpilih) >= jumlah_total:
                break

    return np.asarray(terpilih[:jumlah_total], dtype=np.int64)


def main() -> None:
    parser = argparse.ArgumentParser(description="Buat vektor uji acuan Python vs papan")
    parser.add_argument("--config", default="src/konfigurasi.yaml")
    args = parser.parse_args()

    konfig = muat_konfigurasi(Path(args.config))
    kamp = konfig["pelatihan"]["kampanye_utama"]
    n_vektor = int(konfig["anggaran_perangkat"]["jumlah_vektor_acuan"])

    data = np.load(Path(konfig["dataset"]["direktori_interim"]) / f"{kamp}_jendela.npz")
    model = np.load(f"hasil/model_P3_{kamp}.npz")

    idx_uji_beku = model["idx_uji_beku"]
    X_uji = data["X"][idx_uji_beku]
    y_uji = data["y"][idx_uji_beku]

    pilihan = pilih_indeks_kasus_batas(X_uji, y_uji, n_vektor)
    X_sel = X_uji[pilihan].astype(np.float32)
    y_sel = y_uji[pilihan].astype(np.float32)

    rerata = model["rerata"].astype(np.float32)
    skala = model["skala"].astype(np.float32)
    w0, b0 = model["w0"].astype(np.float32), model["b0"].astype(np.float32)
    w1, b1 = model["w1"].astype(np.float32), model["b1"].astype(np.float32)
    w2, b2 = model["w2"].astype(np.float32), model["b2"].astype(np.float32)

    xs = ((X_sel - rerata) / skala).astype(np.float32)
    a1 = np.maximum(0.0, xs @ w0 + b0)
    a2 = np.maximum(0.0, a1 @ w1 + b1)
    py_f32 = (a2 @ w2 + b2).astype(np.float32)

    py_int8, _ = prediksi_mlp_simulasi_int8(X_sel, rerata, skala, [w0, w1, w2], [b0, b1, b2])

    Path("hasil").mkdir(parents=True, exist_ok=True)
    header_fitur = ",".join(f"f{j}" for j in range(X_sel.shape[1]))
    baris_csv = [
        f"indeks,y_true_p,y_true_e,py_f32_p,py_f32_e,py_int8_p,py_int8_e,{header_fitur}"
    ]
    for i in range(X_sel.shape[0]):
        fitur_str = ",".join(f"{float(v):.7g}" for v in X_sel[i])
        baris_csv.append(
            f"{i},{y_sel[i,0]:.4f},{y_sel[i,1]:.4f},"
            f"{py_f32[i,0]:.6f},{py_f32[i,1]:.6f},"
            f"{py_int8[i,0]:.6f},{py_int8[i,1]:.6f},{fitur_str}"
        )
    Path("hasil/vektor_acuan.csv").write_text("\n".join(baris_csv) + "\n", encoding="utf-8")

    baris_x, baris_y_f32, baris_y_int8, baris_y_true = [], [], [], []
    for i in range(X_sel.shape[0]):
        xs_str = ", ".join(f"{float(v):.7g}_f32" for v in X_sel[i])
        baris_x.append(f"    [{xs_str}]")
        baris_y_f32.append(f"    [{py_f32[i,0]:.6f}_f32, {py_f32[i,1]:.6f}_f32]")
        baris_y_int8.append(f"    [{py_int8[i,0]:.6f}_f32, {py_int8[i,1]:.6f}_f32]")
        baris_y_true.append(f"    [{y_sel[i,0]:.4f}_f32, {y_sel[i,1]:.4f}_f32]")

    isi_x = ",\n".join(baris_x)
    isi_f32 = ",\n".join(baris_y_f32)
    isi_int8 = ",\n".join(baris_y_int8)
    isi_true = ",\n".join(baris_y_true)

    kode_rs = f"""// DIBANGKITKAN OLEH tools/buat_vektor_acuan.py -- JANGAN DIEDIT MANUAL.
// Sumber: hasil/vektor_acuan.csv ({X_sel.shape[0]} vektor uji acuan termasuk kasus batas)

use crate::model::{{JUMLAH_FITUR, JUMLAH_TARGET}};

pub const JUMLAH_VEKTOR_ACUAN: usize = {X_sel.shape[0]};

pub const VEKTOR_UJI: [[f32; JUMLAH_FITUR]; JUMLAH_VEKTOR_ACUAN] = [
{isi_x}
];

pub const KELUARAN_ACUAN_F32: [[f32; JUMLAH_TARGET]; JUMLAH_VEKTOR_ACUAN] = [
{isi_f32}
];

pub const KELUARAN_ACUAN_INT8: [[f32; JUMLAH_TARGET]; JUMLAH_VEKTOR_ACUAN] = [
{isi_int8}
];

pub const TARGET_ACUAN_PPM: [[f32; JUMLAH_TARGET]; JUMLAH_VEKTOR_ACUAN] = [
{isi_true}
];
"""
    Path("firmware/src/vektor_acuan.rs").write_text(kode_rs, encoding="utf-8")
    print(f"[acuan] {X_sel.shape[0]} vektor acuan ditulis -> hasil/vektor_acuan.csv & firmware/src/vektor_acuan.rs")


if __name__ == "__main__":
    main()
