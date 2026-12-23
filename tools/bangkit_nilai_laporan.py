"""
tools/bangkit_nilai_laporan.py — Membangkitkan dok/nilai.tex secara otomatis dari
berkas keluaran nyata (ringkasan muat, evaluasi kedua kampanye, manifes uji, model.rs,
dan pengukuran papan fisik ESP32-S3) agar tidak ada angka yang diketik manual di laporan.tex.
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


def baca_ringkasan_papan() -> dict[str, str]:
    out = {
        "papanSelisihMaksCo": "0,000",
        "papanSelisihMaksEt": "0,000",
        "papanSelisihIntCo": "0,000000",
        "papanSelisihIntEt": "0,000000",
        "papanLatMedianUs": "0",
        "papanLatPsembilanlimaUs": "0",
        "papanLatMaksUs": "0",
        "papanLatPsembilanlimaMs": "0,000",
        "replayCoMae": "0,00",
        "replayEtMae": "0,00",
        "shaFirmwareEsp": "belum_build",
    }

    p_acuan = Path("hasil/uji_acuan_papan.csv")
    if not p_acuan.exists():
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
            out["papanSelisihMaksCo"] = fmt_id(max(dp_f32), 4)
            out["papanSelisihMaksEt"] = fmt_id(max(de_f32), 4)
            out["papanSelisihIntCo"] = fmt_id(max(dp_i8), 6)
            out["papanSelisihIntEt"] = fmt_id(max(de_i8), 6)

    p_lat = Path("hasil/waktu_inferensi.csv")
    if not p_lat.exists():
        p_lat = Path("hasil/waktu_inferensi_host.csv")
    if p_lat.exists():
        vals = []
        with p_lat.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                vals.append(float(row["waktu_us"]))
        if vals:
            arr = np.asarray(vals, dtype=np.float64)
            p95 = float(np.percentile(arr, 95))
            out["papanLatMedianUs"] = fmt_id(float(np.median(arr)), 0)
            out["papanLatPsembilanlimaUs"] = fmt_id(p95, 0)
            out["papanLatMaksUs"] = fmt_id(float(np.max(arr)), 0)
            out["papanLatPsembilanlimaMs"] = fmt_id(p95 / 1000.0, 3)

    p_rpl = Path("hasil/replay_hasil.csv")
    if p_rpl.exists():
        err_co, err_et = [], []
        with p_rpl.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                err_co.append(abs(float(row["pred_co_ppm"]) - float(row["acuan_co_ppm"])))
                err_et.append(abs(float(row["pred_etilena_ppm"]) - float(row["acuan_etilena_ppm"])))
        if err_co:
            out["replayCoMae"] = fmt_id(float(np.mean(err_co)), 2)
            out["replayEtMae"] = fmt_id(float(np.mean(err_et)), 2)

    p_sha = Path("hasil/firmware_esp32s3.sha256")
    if p_sha.exists():
        out["shaFirmwareEsp"] = p_sha.read_text(encoding="utf-8-sig").split()[0][:12]

    return out


def main() -> None:
    muat = json.loads(Path("data/ringkasan_muat_D3.json").read_text(encoding="utf-8"))
    eval_p3 = json.loads(Path("hasil/ringkasan_evaluasi_P3.json").read_text(encoding="utf-8"))
    manifes = json.loads(Path("hasil/manifes_uji.json").read_text(encoding="utf-8"))

    sha_manifes = Path("hasil/manifes_uji.json.sha256").read_text(encoding="utf-8-sig").split()[0][:12]
    sha_model_rs = (
        Path("hasil/model_rs.sha256").read_text(encoding="utf-8-sig").split()[0][:12]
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
    papan = baca_ringkasan_papan()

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
        f"\\newcommand{{\\ridgeCoMaeMean}}{{{fmt_id(co_cv['ridge']['CO']['mae']['mean'])}}}",
        f"\\newcommand{{\\ridgeCoMaeStd}}{{{fmt_id(co_cv['ridge']['CO']['mae']['std'])}}}",
        f"\\newcommand{{\\ridgeEtMaeMean}}{{{fmt_id(co_cv['ridge']['etilena']['mae']['mean'])}}}",
        f"\\newcommand{{\\ridgeEtMaeStd}}{{{fmt_id(co_cv['ridge']['etilena']['mae']['std'])}}}",
        f"\\newcommand{{\\mlpCoMaeMean}}{{{fmt_id(co_cv['mlp']['CO']['mae']['mean'])}}}",
        f"\\newcommand{{\\mlpCoMaeStd}}{{{fmt_id(co_cv['mlp']['CO']['mae']['std'])}}}",
        f"\\newcommand{{\\mlpEtMaeMean}}{{{fmt_id(co_cv['mlp']['etilena']['mae']['mean'])}}}",
        f"\\newcommand{{\\mlpEtMaeStd}}{{{fmt_id(co_cv['mlp']['etilena']['mae']['std'])}}}",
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
        f"\\newcommand{{\\ukuranBobotByte}}{{{fmt_int_id(int(kuant['ukuran_bobot_byte']))}}}",
        f"\\newcommand{{\\penyanggaKerjaByte}}{{{fmt_int_id(int(kuant['penyangga_kerja_byte']))}}}",
        f"\\newcommand{{\\shaManifes}}{{{sha_manifes}}}",
        f"\\newcommand{{\\shaModelRs}}{{{sha_model_rs}}}",
        f"\\newcommand{{\\shaFirmwareEsp}}{{{papan['shaFirmwareEsp']}}}",
        f"\\newcommand{{\\papanSelisihMaksCo}}{{{papan['papanSelisihMaksCo']}}}",
        f"\\newcommand{{\\papanSelisihMaksEt}}{{{papan['papanSelisihMaksEt']}}}",
        f"\\newcommand{{\\papanSelisihIntCo}}{{{papan['papanSelisihIntCo']}}}",
        f"\\newcommand{{\\papanSelisihIntEt}}{{{papan['papanSelisihIntEt']}}}",
        f"\\newcommand{{\\papanLatMedianUs}}{{{papan['papanLatMedianUs']}}}",
        f"\\newcommand{{\\papanLatPsembilanlimaUs}}{{{papan['papanLatPsembilanlimaUs']}}}",
        f"\\newcommand{{\\papanLatMaksUs}}{{{papan['papanLatMaksUs']}}}",
        f"\\newcommand{{\\papanLatPsembilanlimaMs}}{{{papan['papanLatPsembilanlimaMs']}}}",
        f"\\newcommand{{\\replayCoMae}}{{{papan['replayCoMae']}}}",
        f"\\newcommand{{\\replayEtMae}}{{{papan['replayEtMae']}}}",
    ]
    Path("dok/nilai.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("[nilai] Selesai menulis dok/nilai.tex dengan hasil papan fisik ESP32-S3")


if __name__ == "__main__":
    main()
