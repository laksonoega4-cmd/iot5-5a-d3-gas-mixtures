"""
src/evaluasi.py — Ringkasan metrik per lipatan (mean, std, min, max),
verifikasi reproduktibilitas dua jalan (T-VAL-04), serta pembangkit berkas .dat untuk gnuplot
(skor per lipatan, scatter prediksi vs acuan, sebaran residu, dan CDF latensi inferensi).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np


def rangkum_metrik(jalur_json: Path) -> dict[str, Any]:
    data = json.loads(jalur_json.read_text(encoding="utf-8"))
    ringkasan: dict[str, Any] = {}
    for nama, kamp in data["hasil"].items():
        gp = kamp["gas_pendamping"]
        lipatan = kamp["lipatan_cv"]
        ringkasan[nama] = {"cv_luar": {}, "uji_beku": kamp["uji_beku"]}
        for model_key in ("ridge", "mlp"):
            ringkasan[nama]["cv_luar"][model_key] = {}
            for gas in (gp, "etilena"):
                ringkasan[nama]["cv_luar"][model_key][gas] = {}
                for metrik in ("mae", "rmse", "bias", "r2"):
                    vals = [f[model_key][gas][metrik] for f in lipatan]
                    ringkasan[nama]["cv_luar"][model_key][gas][metrik] = {
                        "mean": float(np.mean(vals)),
                        "std": float(np.std(vals, ddof=0)),
                        "min": float(np.min(vals)),
                        "max": float(np.max(vals)),
                        "per_lipatan": vals,
                    }
    return ringkasan


def ekspor_dat_gnuplot(
    jalur_skor_csv: Path,
    jalur_residu_csv: Path,
    dir_dat: Path,
    kampanye_utama: str,
) -> None:
    """Mengubah keluaran CSV menjadi berkas .dat bersih untuk gnuplot (tanpa angka di skrip .gp)."""
    dir_dat.mkdir(parents=True, exist_ok=True)

    # 1. Skor per lipatan untuk kedua kampanye
    for kamp, nama_file in [
        (kampanye_utama, "skor_per_lipatan.dat"),
        ("ethylene_methane", "skor_per_lipatan_methane.dat"),
    ]:
        baris = [
            "# lipatan ridge_mae_p mlp_mae_p ridge_mae_e mlp_mae_e ridge_rmse_p mlp_rmse_p ridge_rmse_e mlp_rmse_e"
        ]
        with jalur_skor_csv.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["kampanye"] != kamp:
                    continue
                baris.append(
                    f"{row['lipatan']} "
                    f"{row['ridge_mae_pendamping']} {row['mlp_mae_pendamping']} "
                    f"{row['ridge_mae_etilena']} {row['mlp_mae_etilena']} "
                    f"{row['ridge_rmse_pendamping']} {row['mlp_rmse_pendamping']} "
                    f"{row['ridge_rmse_etilena']} {row['mlp_rmse_etilena']}"
                )
        (dir_dat / nama_file).write_text("\n".join(baris) + "\n", encoding="utf-8")

    # 2. Scatter prediksi vs acuan & sebaran residu untuk kampanye utama
    baris_semua = []
    with jalur_residu_csv.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["kampanye"] == kampanye_utama:
                baris_semua.append(row)

    langkah = max(1, len(baris_semua) // 2000)
    baris_dat_res = [
        "# indeks_sampel pendamping_acuan_ppm pendamping_pred_ppm pendamping_residu_ppm "
        "etilena_acuan_ppm etilena_pred_ppm etilena_residu_ppm"
    ]
    res_p = []
    res_e = []
    for row in baris_semua:
        res_p.append(float(row["pendamping_residu_ppm"]))
        res_e.append(float(row["etilena_residu_ppm"]))

    for row in baris_semua[::langkah]:
        baris_dat_res.append(
            f"{row['indeks_sampel']} {row['pendamping_acuan_ppm']} {row['pendamping_pred_ppm']} "
            f"{row['pendamping_residu_ppm']} {row['etilena_acuan_ppm']} {row['etilena_pred_ppm']} "
            f"{row['etilena_residu_ppm']}"
        )
    (dir_dat / "residu_p3.dat").write_text("\n".join(baris_dat_res) + "\n", encoding="utf-8")

    # 3. Histogram sebaran residu (dihitung di tahap statistik Python, bukan di gnuplot)
    if res_e:
        arr_e = np.asarray(res_e, dtype=np.float64)
        hist_e, edges_e = np.histogram(arr_e, bins=30, range=(-10.0, 10.0))
        lines_he = ["# pusat_bin_ppm jumlah_sampel"]
        for cnt, lo, hi in zip(hist_e, edges_e[:-1], edges_e[1:]):
            lines_he.append(f"{0.5 * (lo + hi):.4f} {int(cnt)}")
        (dir_dat / "hist_residu_etilena.dat").write_text("\n".join(lines_he) + "\n", encoding="utf-8")

    if res_p:
        arr_p = np.asarray(res_p, dtype=np.float64)
        hist_p, edges_p = np.histogram(arr_p, bins=30, range=(-150.0, 150.0))
        lines_hp = ["# pusat_bin_ppm jumlah_sampel"]
        for cnt, lo, hi in zip(hist_p, edges_p[:-1], edges_p[1:]):
            lines_hp.append(f"{0.5 * (lo + hi):.4f} {int(cnt)}")
        (dir_dat / "hist_residu_co.dat").write_text("\n".join(lines_hp) + "\n", encoding="utf-8")


def ekspor_cdf_latensi(jalur_csv: Path, jalur_dat: Path) -> dict[str, float] | None:
    """Menghitung CDF empiris dan persentil waktu inferensi (Lampiran D.2.3)."""
    if not jalur_csv.exists():
        return None
    vals = []
    with jalur_csv.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vals.append(float(row["waktu_us"]))
    if not vals:
        return None
    arr = np.sort(np.asarray(vals, dtype=np.float64))
    n = arr.size
    probs = np.arange(1, n + 1, dtype=np.float64) / float(n)
    lines = ["# waktu_us proporsi_kumulatif"]
    for x, p in zip(arr, probs):
        lines.append(f"{x:.2f} {p:.6f}")
    jalur_dat.parent.mkdir(parents=True, exist_ok=True)
    jalur_dat.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "n": int(n),
        "median_us": float(np.median(arr)),
        "p95_us": float(np.percentile(arr, 95)),
        "maks_us": float(np.max(arr)),
    }


def cek_reproduktibilitas(jalur_1: Path, jalur_2: Path) -> bool:
    d1 = json.loads(jalur_1.read_text(encoding="utf-8"))["hasil"]
    d2 = json.loads(jalur_2.read_text(encoding="utf-8"))["hasil"]
    for nama in d1:
        for f1, f2 in zip(d1[nama]["lipatan_cv"], d2[nama]["lipatan_cv"]):
            gp = d1[nama]["gas_pendamping"]
            for m in ("ridge", "mlp"):
                for g in (gp, "etilena"):
                    for k in ("mae", "rmse", "bias", "r2"):
                        if abs(f1[m][g][k] - f2[m][g][k]) > 1e-6:
                            return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluasi dan ekspor .dat gnuplot P3")
    parser.add_argument("--metrik", default="hasil/metrik_P3_utama.json")
    parser.add_argument("--metrik-pembanding", default="")
    parser.add_argument("--kampanye-utama", default="ethylene_CO")
    parser.add_argument("--latensi-csv", default="")
    args = parser.parse_args()

    if args.latensi_csv:
        stat = ekspor_cdf_latensi(Path(args.latensi_csv), Path("dok/dat/waktu_inferensi_cdf.dat"))
        print(f"[evaluasi] CDF latensi diekspor -> {stat}")
        return

    jalur_metrik = Path(args.metrik)
    ringkasan = rangkum_metrik(jalur_metrik)
    Path("hasil/ringkasan_evaluasi_P3.json").write_text(
        json.dumps(ringkasan, indent=2), encoding="utf-8"
    )

    ekspor_dat_gnuplot(
        Path("hasil/skor_per_lipatan.csv"),
        Path("hasil/residu_P3.csv"),
        Path("dok/dat"),
        args.kampanye_utama,
    )

    if args.metrik_pembanding:
        identik = cek_reproduktibilitas(jalur_metrik, Path(args.metrik_pembanding))
        print(f"[evaluasi] Reproduktibilitas dua jalan (T-VAL-04): {'LULUS' if identik else 'GAGAL'}")
        if not identik:
            raise SystemExit(1)

    print("[evaluasi] Selesai -> hasil/ringkasan_evaluasi_P3.json dan dok/dat/*.dat")


if __name__ == "__main__":
    main()
