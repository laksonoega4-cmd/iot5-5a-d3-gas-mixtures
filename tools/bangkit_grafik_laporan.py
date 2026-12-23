"""
tools/bangkit_grafik_laporan.py — Membangkitkan 5 grafik evaluasi & latensi bergaya
akademik (PNG 300 DPI + PDF vektor) langsung dari berkas keluaran nyata di hasil/.
Seluruh angka dihitung ulang dari CSV/JSON sumber (tanpa nilai hardcoded).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


OUT_DIR = Path("dok/gbr")


def terapkan_gaya() -> None:
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif"],
        "font.size": 9,
        "axes.titlesize": 9.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9,
        "legend.fontsize": 7.5,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "axes.linewidth": 0.8,
        "axes.edgecolor": "#222222",
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.08,
        "pdf.fonttype": 42,
    })


def simpan(fig: plt.Figure, nama: str) -> None:
    fig.savefig(OUT_DIR / f"{nama}.png")
    fig.savefig(OUT_DIR / f"{nama}.pdf")
    plt.close(fig)
    print(f"[grafik] Disimpan: dok/gbr/{nama}.png & .pdf")


def baca_skor_lipatan() -> dict[str, list[dict[str, float]]]:
    data: dict[str, list[dict[str, float]]] = {"ethylene_CO": [], "ethylene_methane": []}
    with Path("hasil/skor_per_lipatan.csv").open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            k = row["kampanye"]
            if k in data:
                data[k].append({
                    "lipatan": int(row["lipatan"]) + 1,
                    "ridge_p": float(row["ridge_mae_pendamping"]),
                    "mlp_p": float(row["mlp_mae_pendamping"]),
                    "ridge_e": float(row["ridge_mae_etilena"]),
                    "mlp_e": float(row["mlp_mae_etilena"]),
                })
    return data


def baca_residu() -> dict[str, dict[str, np.ndarray]]:
    out: dict[str, dict[str, list[float]]] = {
        "ethylene_CO": {"idx": [], "pa": [], "pp": [], "pr": [], "ea": [], "ep": [], "er": []},
        "ethylene_methane": {"idx": [], "pa": [], "pp": [], "pr": [], "ea": [], "ep": [], "er": []},
    }
    with Path("hasil/residu_P3.csv").open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            k = row["kampanye"]
            if k in out:
                out[k]["idx"].append(float(row["indeks_sampel"]))
                out[k]["pa"].append(float(row["pendamping_acuan_ppm"]))
                out[k]["pp"].append(float(row["pendamping_pred_ppm"]))
                out[k]["pr"].append(float(row["pendamping_residu_ppm"]))
                out[k]["ea"].append(float(row["etilena_acuan_ppm"]))
                out[k]["ep"].append(float(row["etilena_pred_ppm"]))
                out[k]["er"].append(float(row["etilena_residu_ppm"]))
    return {k: {c: np.asarray(v, dtype=np.float64) for c, v in d.items()} for k, d in out.items()}


def gambar_1_skor_per_lipatan() -> None:
    skor = baca_skor_lipatan()
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.35), sharey=False)

    konfig = [
        ("ethylene_CO", "(a) Kampanye ethylene_CO", "CO"),
        ("ethylene_methane", "(b) Kampanye ethylene_methane", "CH₄"),
    ]
    w = 0.19
    for ax, (kamp, judul, nama_gas) in zip(axes, konfig):
        rows = skor[kamp]
        x = np.arange(len(rows))
        rp = [r["ridge_p"] for r in rows]
        mp = [r["mlp_p"] for r in rows]
        re_ = [r["ridge_e"] for r in rows]
        me = [r["mlp_e"] for r in rows]

        b1 = ax.bar(x - 1.5 * w, rp, w, label=f"{nama_gas} (Ridge)", color="#ffffff",
                    edgecolor="#c62828", hatch="///", linewidth=0.9)
        b2 = ax.bar(x - 0.5 * w, mp, w, label=f"{nama_gas} (TinyMLP)", color="#1e5cb3",
                    edgecolor="#123a75", linewidth=0.8)
        ax.bar(x + 0.5 * w, re_, w, label="C₂H₄ (Ridge)", color="#ffffff",
               edgecolor="#d97706", hatch="xxx", linewidth=0.9)
        ax.bar(x + 1.5 * w, me, w, label="C₂H₄ (TinyMLP)", color="#2e7d32",
               edgecolor="#1b5e20", linewidth=0.8)

        ax.set_yscale("log")
        ax.set_xticks(x)
        ax.set_xticklabels([str(r["lipatan"]) for r in rows])
        ax.set_xlabel("Lipatan luar (blok waktu)")
        ax.set_title(judul, pad=8)
        ax.grid(axis="y", which="major", linestyle=":", alpha=0.55)
        ax.set_axisbelow(True)
        ax.legend(loc="upper right", frameon=True, facecolor="#ffffff", edgecolor="#cccccc")

        if kamp == "ethylene_CO":
            ax.set_ylabel("MAE (ppm)")
            ax.set_ylim(1, 7000)
            ax.annotate(f"{rp[0]:.1f}", (x[0] - 1.5 * w, rp[0]),
                        textcoords="offset points", xytext=(0, 3), ha="center",
                        fontsize=6.5, color="#c62828", fontweight="bold")
            ax.annotate(f"{mp[0]:.1f}", (x[0] - 0.5 * w, mp[0]),
                        textcoords="offset points", xytext=(2, 3), ha="center",
                        fontsize=6.5, color="#123a75", fontweight="bold")
        else:
            ax.set_ylim(1, 160)

    fig.tight_layout(w_pad=2.0)
    simpan(fig, "skor_per_lipatan")


def gambar_2_sebar_prediksi(residu: dict[str, dict[str, np.ndarray]], eval_p3: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.85))
    konfig = [
        ("ethylene_CO", "(a) CO (ethylene_CO)", "#2563eb", 540, eval_p3["ethylene_CO"]["uji_beku"]["mlp_f32"]["CO"]),
        ("ethylene_methane", "(b) Metana (ethylene_methane)", "#059669", 300, eval_p3["ethylene_methane"]["uji_beku"]["mlp_f32"]["methane"]),
    ]

    for ax, (kamp, judul, warna, lim_max, met) in zip(axes, konfig):
        y_true = residu[kamp]["pa"]
        y_pred = residu[kamp]["pp"]
        rmse = float(met["rmse"])
        mae = float(met["mae"])
        r2 = float(met["r2"])
        r = float(np.corrcoef(y_true, y_pred)[0, 1])
        m, b = np.polyfit(y_true, y_pred, 1)

        xg = np.linspace(0, lim_max, 200)
        ax.fill_between(xg, xg - rmse, xg + rmse, color=warna, alpha=0.10, label="Pita ±RMSE")
        ax.scatter(y_true, y_pred, s=11, alpha=0.45, color=warna, edgecolors="none", label="Jendela uji")
        ax.plot(xg, xg, "--", color="#111827", linewidth=1.0, label="Ideal (y = x)")
        ax.plot(xg, m * xg + b, "-.", color="#dc2626", linewidth=1.1, label="Regresi linier")

        ax.set_xlim(-lim_max * 0.03, lim_max)
        ax.set_ylim(-lim_max * 0.03, lim_max)
        ax.set_xlabel("Konsentrasi acuan (ppm)")
        if kamp == "ethylene_CO":
            ax.set_ylabel("Prediksi TinyMLP (ppm)")
        ax.set_title(judul, pad=8)
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.legend(loc="upper left", frameon=True, facecolor="#ffffff", edgecolor="#cccccc")

        teks = (
            f"$R^2$ = {r2:.3f} (r = {r:.3f})\n"
            f"MAE = {mae:.2f} ppm\n"
            f"RMSE = {rmse:.2f} ppm\n"
            f"Fit: {m:.2f}x + {b:.1f}"
        )
        ax.text(
            0.97, 0.04, teks, transform=ax.transAxes, ha="right", va="bottom",
            fontsize=7.2, bbox=dict(boxstyle="round,pad=0.35", facecolor="#ffffff", edgecolor="#d1d5db", alpha=0.92),
        )

    fig.tight_layout(w_pad=2.0)
    simpan(fig, "sebar_prediksi_P3")


def gambar_3_residu(residu: dict[str, dict[str, np.ndarray]], eval_p3: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.35))
    konfig = [
        ("ethylene_CO", "(a) CO (ethylene_CO)", "#2563eb", 540, eval_p3["ethylene_CO"]["uji_beku"]["mlp_f32"]["CO"]),
        ("ethylene_methane", "(b) Metana (ethylene_methane)", "#059669", 300, eval_p3["ethylene_methane"]["uji_beku"]["mlp_f32"]["methane"]),
    ]

    for ax, (kamp, judul, warna, lim_max, met) in zip(axes, konfig):
        y_true = residu[kamp]["pa"]
        err = residu[kamp]["pr"]
        bias = float(met["bias"])
        rmse = float(met["rmse"])

        ax.axhline(0.0, color="#111827", linestyle="--", linewidth=0.9, label="Nol (y = 0)")
        ax.axhline(bias, color="#dc2626", linestyle="-.", linewidth=1.0, label="Bias rerata")
        ax.axhline(rmse, color="#9ca3af", linestyle=":", linewidth=0.8)
        ax.axhline(-rmse, color="#9ca3af", linestyle=":", linewidth=0.8)
        ax.scatter(y_true, err, s=11, alpha=0.45, color=warna, edgecolors="none", label="Residu uji")

        ax.set_xlim(-lim_max * 0.03, lim_max)
        ax.set_xlabel("Konsentrasi acuan (ppm)")
        if kamp == "ethylene_CO":
            ax.set_ylabel("Residu = Prediksi - Acuan (ppm)")
        ax.set_title(judul, pad=8)
        ax.grid(True, linestyle=":", alpha=0.45)
        ax.legend(loc="upper right", frameon=True, facecolor="#ffffff", edgecolor="#cccccc")

        teks = f"Bias = {bias:+.2f} ppm\n±RMSE = {rmse:.2f} ppm"
        ax.text(
            0.97, 0.05, teks, transform=ax.transAxes, ha="right", va="bottom",
            fontsize=7.2, bbox=dict(boxstyle="round,pad=0.35", facecolor="#ffffff", edgecolor="#d1d5db", alpha=0.92),
        )

    fig.tight_layout(w_pad=2.0)
    simpan(fig, "residu_P3")


def pilih_rentang_dinamis(arr: np.ndarray, panjang: int = 600) -> tuple[int, int]:
    """Pilih potongan deret waktu sepanjang `panjang` jendela dengan variasi konsentrasi terbesar."""
    n = len(arr)
    if n <= panjang:
        return 0, n
    best_s, best_var = 0, -1.0
    for s in range(0, n - panjang + 1, 60):
        v = float(np.std(arr[s : s + panjang]))
        if v > best_var:
            best_var = v
            best_s = s
    return best_s, best_s + panjang


def gambar_4_deret_waktu(residu: dict[str, dict[str, np.ndarray]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.2))
    konfig = [
        ("ethylene_CO", "CO", "#1d4ed8"),
        ("ethylene_methane", "Metana", "#047857"),
    ]

    for ax, (kamp, nama, warna) in zip(axes, konfig):
        pa = residu[kamp]["pa"]
        pp = residu[kamp]["pp"]
        s, e = pilih_rentang_dinamis(pa, 600)
        t_menit = np.arange(s, e) * 5.0 / 60.0  # langkah 5 detik per jendela

        ax.plot(t_menit, pa[s:e], "--", color="#374151", linewidth=0.9, label="Acuan (referensi)")
        ax.plot(t_menit, pp[s:e], "-", color=warna, linewidth=0.95, alpha=0.9, label="Prediksi TinyMLP")
        ax.set_xlabel("Waktu blok uji (menit)")
        if kamp == "ethylene_CO":
            ax.set_ylabel("Konsentrasi (ppm)")
        ax.set_title(f"({'a' if kamp == 'ethylene_CO' else 'b'}) Pelacakan {nama} (t = {t_menit[0]:.0f}–{t_menit[-1]:.0f} mnt)", pad=8)
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.legend(loc="upper right", frameon=True, facecolor="#ffffff", edgecolor="#cccccc")

    fig.tight_layout(w_pad=2.0)
    simpan(fig, "deret_waktu_P3")


def gambar_5_cdf_latensi() -> None:
    vals = []
    with Path("hasil/waktu_inferensi.csv").open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vals.append(float(row["waktu_us"]))
    arr = np.sort(np.asarray(vals, dtype=np.float64))
    y = np.arange(1, len(arr) + 1) / len(arr)

    med = float(np.median(arr))
    p95 = float(np.percentile(arr, 95))
    mx = float(np.max(arr))

    fig, ax = plt.subplots(figsize=(7.6, 2.85))
    ax.step(arr, y, where="post", color="#1d4ed8", linewidth=1.6, label=f"CDF empiris (n = {len(arr)}, 240 MHz)")
    ax.axvline(med, color="#1f2937", linestyle="--", linewidth=0.9)
    ax.axvline(p95, color="#b91c1c", linestyle="--", linewidth=0.9)
    ax.axvline(mx, color="#4b5563", linestyle=":", linewidth=0.9)

    ax.annotate(f"Median = {med:.0f} µs", xy=(med, 0.50), xytext=(med + 1.8, 0.34),
                arrowprops=dict(arrowstyle="->", color="#1f2937", lw=0.8), fontsize=7.6, fontweight="bold")
    ax.annotate(f"p95 = {p95:.0f} µs", xy=(p95, 0.95), xytext=(p95 - 5.2, 0.78),
                arrowprops=dict(arrowstyle="->", color="#b91c1c", lw=0.8), fontsize=7.6, fontweight="bold", color="#b91c1c")
    ax.annotate(f"Maks = {mx:.0f} µs", xy=(mx, 1.0), xytext=(mx - 3.6, 0.58),
                arrowprops=dict(arrowstyle="->", color="#4b5563", lw=0.8), fontsize=7.6, color="#374151")

    ax.set_xlim(arr.min() - 1.5, mx + 1.5)
    ax.set_ylim(-0.02, 1.05)
    ax.set_xlabel("Waktu inferensi (µs)")
    ax.set_ylabel("Proporsi kumulatif")
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(loc="lower right", frameon=True, facecolor="#ffffff", edgecolor="#cccccc")

    fig.tight_layout()
    simpan(fig, "waktu_inferensi_cdf")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    terapkan_gaya()
    eval_p3 = json.loads(Path("hasil/ringkasan_evaluasi_P3.json").read_text(encoding="utf-8"))
    residu = baca_residu()
    gambar_1_skor_per_lipatan()
    gambar_2_sebar_prediksi(residu, eval_p3)
    gambar_3_residu(residu, eval_p3)
    gambar_4_deret_waktu(residu)
    gambar_5_cdf_latensi()


if __name__ == "__main__":
    main()
