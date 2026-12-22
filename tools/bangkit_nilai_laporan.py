"""
tools/bangkit_nilai_laporan.py — Membangkitkan dok/nilai.tex secara otomatis dari
berkas keluaran nyata (ringkasan muat, evaluasi kedua kampanye, manifes uji, model.rs,
dan simulasi host Rust) agar tidak ada angka yang diketik manual di laporan.tex.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


def fmt_id(val: float, dec: int = 2) -> str:
    return f"{val:.{dec}f}".replace(".", ",")


def fmt_int_id(val: int) -> str:
    return f"{val:,}".replace(",", ".")


def baca_ringkasan_host() -> dict[str, str]:
    out = {
        "hostSelisihMaksCo": "0,000",
        "hostSelisihMaksEt": "0,000",
        "hostSelisihIntCo": "0,0000",
        "hostSelisihIntEt": "0,0000",
        "hostLatMedianUs": "0",
        "hostLatPsembilanlimaUs": "0",
        "hostLatMaksUs": "0",
    }
    p_acuan = Path("hasil/uji_acuan_rust_host.csv")
    if p_acuan.exists():
        dp_f32, de_f32, dp_i8, de_i8 = [], [], [], []
        with p_acuan.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                dp_f32.append(float(row["selisih_f32_p"]))
                de_f32.append(float(row["selisih_f32_e"]))
                dp_i8.append(abs(float(row["rust_p"]) - float(row["py_int8_p"])))
                de_i8.append(abs(float(row["rust_e"]) - float(row["py_int8_e"])))
        if dp_f32:
            out["hostSelisihMaksCo"] = fmt_id(max(dp_f32), 3)
            out["hostSelisihMaksEt"] = fmt_id(max(de_f32), 3)
            out["hostSelisihIntCo"] = fmt_id(max(dp_i8), 5)
            out["hostSelisihIntEt"] = fmt_id(max(de_i8), 5)

    p_lat = Path("hasil/waktu_inferensi_host.csv")
    if p_lat.exists():
        vals = []
        with p_lat.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                vals.append(float(row["waktu_us"]))
        if vals:
            arr = np.asarray(vals, dtype=np.float64)
            out["hostLatMedianUs"] = fmt_id(float(np.median(arr)), 1)
            out["hostLatPsembilanlimaUs"] = fmt_id(float(np.percentile(arr, 95)), 1)
            out["hostLatMaksUs"] = fmt_id(float(np.max(arr)), 1)
    return out


def main() -> None:
    muat = json.loads(Path("data/ringkasan_muat_D3.json").read_text(encoding="utf-8"))
    eval_p3 = json.loads(Path("hasil/ringkasan_evaluasi_P3.json").read_text(encoding="utf-8"))
    manifes = json.loads(Path("hasil/manifes_uji.json").read_text(encoding="utf-8"))

    sha_manifes = Path("hasil/manifes_uji.json.sha256").read_text(encoding="utf-8").split()[0][:12]
    sha_model_rs = (
        Path("hasil/model_rs.sha256").read_text(encoding="utf-8").split()[0][:12]
        if Path("hasil/model_rs.sha256").exists()
        else "belum_ekspor"
    )

    k_co = next(k for k in muat["kampanye"] if k["berkas"] == "ethylene_CO.txt")
    k_me = next(k for k in muat["kampanye"] if k["berkas"] == "ethylene_methane.txt")
    baris_co = int(k_co["baris_terbaca_valid"])
    baris_me = int(k_me["baris_terbaca_valid"])
    baris_total = baris_co + baris_me
    selisih = baris_total - 4178504

    co_cv = eval_p3["ethylene_CO"]["cv_luar"]
    co_beku = eval_p3["ethylene_CO"]["uji_beku"]
    me_cv = eval_p3["ethylene_methane"]["cv_luar"]
    me_beku = eval_p3["ethylene_methane"]["uji_beku"]
    kuant = co_beku["kuantisasi_info"]
    host = baca_ringkasan_host()

    jendela_co = int(manifes["kampanye"]["ethylene_CO"]["total_jendela"])
    jendela_me = int(manifes["kampanye"]["ethylene_methane"]["total_jendela"])
    dibuang_co = int(manifes["kampanye"]["ethylene_CO"]["jumlah_jendela_dibuang_jeda"])
    dibuang_me = int(manifes["kampanye"]["ethylene_methane"]["jumlah_jendela_dibuang_jeda"])

    lines = [
        "% DIBANGKITKAN OLEH tools/bangkit_nilai_laporan.py -- JANGAN DIEDIT MANUAL.",
        f"\\newcommand{{\\tanggalLaporan}}{{{datetime.now(timezone.utc).strftime('%Y-%m-%d')}}}",
        f"\\newcommand{{\\barisTotalValid}}{{{fmt_int_id(baris_total)}}}",
        f"\\newcommand{{\\barisCOValid}}{{{fmt_int_id(baris_co)}}}",
        f"\\newcommand{{\\barisMethaneValid}}{{{fmt_int_id(baris_me)}}}",
        f"\\newcommand{{\\selisihLaman}}{{{selisih:+,}}}".replace(",", "."),
        f"\\newcommand{{\\jendelaCO}}{{{fmt_int_id(jendela_co)}}}",
        f"\\newcommand{{\\jendelaMethane}}{{{fmt_int_id(jendela_me)}}}",
        f"\\newcommand{{\\jedaBaris}}{{{manifes['jeda_minimum_baris']}}}",
        f"\\newcommand{{\\jendelaDibuangCO}}{{{dibuang_co}}}",
        f"\\newcommand{{\\jendelaDibuangMethane}}{{{dibuang_me}}}",
        # Kampanye ethylene_CO — CV Luar
        f"\\newcommand{{\\ridgeCoMaeMean}}{{{fmt_id(co_cv['ridge']['CO']['mae']['mean'])}}}",
        f"\\newcommand{{\\ridgeCoMaeStd}}{{{fmt_id(co_cv['ridge']['CO']['mae']['std'])}}}",
        f"\\newcommand{{\\ridgeEtMaeMean}}{{{fmt_id(co_cv['ridge']['etilena']['mae']['mean'])}}}",
        f"\\newcommand{{\\ridgeEtMaeStd}}{{{fmt_id(co_cv['ridge']['etilena']['mae']['std'])}}}",
        f"\\newcommand{{\\mlpCoMaeMean}}{{{fmt_id(co_cv['mlp']['CO']['mae']['mean'])}}}",
        f"\\newcommand{{\\mlpCoMaeStd}}{{{fmt_id(co_cv['mlp']['CO']['mae']['std'])}}}",
        f"\\newcommand{{\\mlpEtMaeMean}}{{{fmt_id(co_cv['mlp']['etilena']['mae']['mean'])}}}",
        f"\\newcommand{{\\mlpEtMaeStd}}{{{fmt_id(co_cv['mlp']['etilena']['mae']['std'])}}}",
        # Kampanye ethylene_CO — Uji Beku B5
        f"\\newcommand{{\\ridgeBekuCoMae}}{{{fmt_id(co_beku['ridge_f32']['CO']['mae'])}}}",
        f"\\newcommand{{\\ridgeBekuEtMae}}{{{fmt_id(co_beku['ridge_f32']['etilena']['mae'])}}}",
        f"\\newcommand{{\\mlpBekuCoMae}}{{{fmt_id(co_beku['mlp_f32']['CO']['mae'])}}}",
        f"\\newcommand{{\\mlpBekuCoRmse}}{{{fmt_id(co_beku['mlp_f32']['CO']['rmse'])}}}",
        f"\\newcommand{{\\mlpBekuCoBias}}{{{fmt_id(co_beku['mlp_f32']['CO']['bias'])}}}",
        f"\\newcommand{{\\mlpBekuCoRdua}}{{{fmt_id(co_beku['mlp_f32']['CO']['r2'], 3)}}}",
        f"\\newcommand{{\\mlpBekuEtMae}}{{{fmt_id(co_beku['mlp_f32']['etilena']['mae'])}}}",
        f"\\newcommand{{\\mlpBekuEtRmse}}{{{fmt_id(co_beku['mlp_f32']['etilena']['rmse'])}}}",
        f"\\newcommand{{\\mlpBekuEtBias}}{{{fmt_id(co_beku['mlp_f32']['etilena']['bias'])}}}",
        f"\\newcommand{{\\mlpBekuEtRdua}}{{{fmt_id(co_beku['mlp_f32']['etilena']['r2'], 3)}}}",
        f"\\newcommand{{\\simIntCoMae}}{{{fmt_id(co_beku['mlp_simulasi_int8']['CO']['mae'])}}}",
        f"\\newcommand{{\\simIntEtMae}}{{{fmt_id(co_beku['mlp_simulasi_int8']['etilena']['mae'])}}}",
        # Kampanye ethylene_methane — CV Luar & Uji Beku B5
        f"\\newcommand{{\\ridgeMeMaeMean}}{{{fmt_id(me_cv['ridge']['methane']['mae']['mean'])}}}",
        f"\\newcommand{{\\ridgeMeMaeStd}}{{{fmt_id(me_cv['ridge']['methane']['mae']['std'])}}}",
        f"\\newcommand{{\\ridgeMeEtMaeMean}}{{{fmt_id(me_cv['ridge']['etilena']['mae']['mean'])}}}",
        f"\\newcommand{{\\ridgeMeEtMaeStd}}{{{fmt_id(me_cv['ridge']['etilena']['mae']['std'])}}}",
        f"\\newcommand{{\\mlpMeMaeMean}}{{{fmt_id(me_cv['mlp']['methane']['mae']['mean'])}}}",
        f"\\newcommand{{\\mlpMeMaeStd}}{{{fmt_id(me_cv['mlp']['methane']['mae']['std'])}}}",
        f"\\newcommand{{\\mlpMeEtMaeMean}}{{{fmt_id(me_cv['mlp']['etilena']['mae']['mean'])}}}",
        f"\\newcommand{{\\mlpMeEtMaeStd}}{{{fmt_id(me_cv['mlp']['etilena']['mae']['std'])}}}",
        f"\\newcommand{{\\mlpBekuMeMae}}{{{fmt_id(me_beku['mlp_f32']['methane']['mae'])}}}",
        f"\\newcommand{{\\mlpBekuMeRmse}}{{{fmt_id(me_beku['mlp_f32']['methane']['rmse'])}}}",
        f"\\newcommand{{\\mlpBekuMeRdua}}{{{fmt_id(me_beku['mlp_f32']['methane']['r2'], 3)}}}",
        f"\\newcommand{{\\mlpBekuMeEtMae}}{{{fmt_id(me_beku['mlp_f32']['etilena']['mae'])}}}",
        f"\\newcommand{{\\mlpBekuMeEtRmse}}{{{fmt_id(me_beku['mlp_f32']['etilena']['rmse'])}}}",
        f"\\newcommand{{\\mlpBekuMeEtRdua}}{{{fmt_id(me_beku['mlp_f32']['etilena']['r2'], 3)}}}",
        # Kuantisasi, Memori, Hash, dan Host Rust
        f"\\newcommand{{\\ukuranBobotByte}}{{{fmt_int_id(int(kuant['ukuran_bobot_byte']))}}}",
        f"\\newcommand{{\\penyanggaKerjaByte}}{{{fmt_int_id(int(kuant['penyangga_kerja_byte']))}}}",
        f"\\newcommand{{\\shaManifes}}{{{sha_manifes}}}",
        f"\\newcommand{{\\shaModelRs}}{{{sha_model_rs}}}",
        f"\\newcommand{{\\hostSelisihMaksCo}}{{{host['hostSelisihMaksCo']}}}",
        f"\\newcommand{{\\hostSelisihMaksEt}}{{{host['hostSelisihMaksEt']}}}",
        f"\\newcommand{{\\hostSelisihIntCo}}{{{host['hostSelisihIntCo']}}}",
        f"\\newcommand{{\\hostSelisihIntEt}}{{{host['hostSelisihIntEt']}}}",
        f"\\newcommand{{\\hostLatMedianUs}}{{{host['hostLatMedianUs']}}}",
        f"\\newcommand{{\\hostLatPsembilanlimaUs}}{{{host['hostLatPsembilanlimaUs']}}}",
        f"\\newcommand{{\\hostLatMaksUs}}{{{host['hostLatMaksUs']}}}",
    ]
    Path("dok/nilai.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("[nilai] Selesai menulis dok/nilai.tex")


if __name__ == "__main__":
    main()
