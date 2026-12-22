"""
src/latih.py — Pembekuan manifes uji, pelatihan garis dasar (Ridge) dan model utama (TinyMLP)
dengan validasi silang bersarang (nested CV) berbasis blok waktu berjeda pada kedua kampanye D3.

Memenuhi Tahap 5.3.3, Bagian 6.2.3, 6.3, 6.4, serta pengujian T-VAL-02, T-VAL-04, T-MOD-01..03.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from praproses import (
    PenskalaStandard,
    bagi_indeks_blok_dengan_jeda,
    buat_batas_blok,
)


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


def hitung_metrik_regresi(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Menghitung MAE, RMSE, Bias (rata-rata galat bertanda), dan R^2 untuk 1 target."""
    err = y_pred - y_true
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err**2)))
    bias = float(np.mean(err))
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-12 else 0.0
    return {"mae": mae, "rmse": rmse, "bias": bias, "r2": r2}


def evaluasi_dua_gas(
    y_true: np.ndarray, y_pred: np.ndarray, nama_pendamping: str
) -> dict[str, dict[str, float]]:
    return {
        nama_pendamping: hitung_metrik_regresi(y_true[:, 0], y_pred[:, 0]),
        "etilena": hitung_metrik_regresi(y_true[:, 1], y_pred[:, 1]),
    }


def latih_ridge(X: np.ndarray, y: np.ndarray, alpha: float) -> tuple[np.ndarray, np.ndarray]:
    """Regresi Ridge deterministik bentuk tertutup dengan intersep tanpa penalti."""
    x_mean = np.mean(X, axis=0, dtype=np.float64)
    y_mean = np.mean(y, axis=0, dtype=np.float64)
    Xc = X.astype(np.float64) - x_mean
    yc = y.astype(np.float64) - y_mean
    d = Xc.shape[1]
    gram = Xc.T @ Xc + alpha * np.eye(d, dtype=np.float64)
    rhs = Xc.T @ yc
    W = np.linalg.solve(gram, rhs)
    b = y_mean - x_mean @ W
    return W.astype(np.float32), b.astype(np.float32)


def prediksi_ridge(X: np.ndarray, W: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (X @ W + b).astype(np.float32)


class TinyMLP:
    """
    MLP 2 lapis tersembunyi (ReLU -> ReLU -> Linear) dalam NumPy murni.
    Deterministik penuh terhadap seed dan muat di bawah anggaran memori ESP32-S3.
    """

    def __init__(self, in_dim: int, hidden: list[int], out_dim: int, seed: int) -> None:
        assert len(hidden) == 2
        rng = np.random.default_rng(seed)
        dims = [in_dim, hidden[0], hidden[1], out_dim]
        self.weights: list[np.ndarray] = []
        self.biases: list[np.ndarray] = []
        for d_in, d_out in zip(dims[:-1], dims[1:]):
            std = np.sqrt(2.0 / d_in) if d_out != out_dim else np.sqrt(1.0 / d_in)
            self.weights.append(rng.normal(0.0, std, size=(d_in, d_out)).astype(np.float32))
            self.biases.append(np.zeros(d_out, dtype=np.float32))

    def fit(
        self,
        X: np.ndarray,
        y: np.ndarray,
        lr: float,
        l2: float,
        epochs: int,
        batch_size: int,
        seed: int,
    ) -> "TinyMLP":
        rng = np.random.default_rng(seed)
        y_mean = np.mean(y, axis=0, dtype=np.float64).astype(np.float32)
        y_std = np.std(y, axis=0, dtype=np.float64).astype(np.float32)
        y_std = np.where(y_std < 1e-6, 1.0, y_std).astype(np.float32)
        yn = ((y - y_mean) / y_std).astype(np.float32)

        n = X.shape[0]
        m_w = [np.zeros_like(w) for w in self.weights]
        v_w = [np.zeros_like(w) for w in self.weights]
        m_b = [np.zeros_like(b) for b in self.biases]
        v_b = [np.zeros_like(b) for b in self.biases]
        t_step = 0
        beta1, beta2, eps = 0.9, 0.999, 1e-8

        for _ in range(epochs):
            perm = rng.permutation(n)
            for start in range(0, n, batch_size):
                idx = perm[start : start + batch_size]
                xb = X[idx]
                yb = yn[idx]
                m = float(xb.shape[0])

                z1 = xb @ self.weights[0] + self.biases[0]
                a1 = np.maximum(0.0, z1)
                z2 = a1 @ self.weights[1] + self.biases[1]
                a2 = np.maximum(0.0, z2)
                pred = a2 @ self.weights[2] + self.biases[2]

                diff = (pred - yb) * (2.0 / m)
                g_w2 = a2.T @ diff + l2 * self.weights[2]
                g_b2 = np.sum(diff, axis=0)

                da2 = diff @ self.weights[2].T
                dz2 = da2 * (z2 > 0)
                g_w1 = a1.T @ dz2 + l2 * self.weights[1]
                g_b1 = np.sum(dz2, axis=0)

                da1 = dz2 @ self.weights[1].T
                dz1 = da1 * (z1 > 0)
                g_w0 = xb.T @ dz1 + l2 * self.weights[0]
                g_b0 = np.sum(dz1, axis=0)

                t_step += 1
                bc1 = 1.0 - beta1**t_step
                bc2 = 1.0 - beta2**t_step
                for k, (gw, gb) in enumerate([(g_w0, g_b0), (g_w1, g_b1), (g_w2, g_b2)]):
                    m_w[k] = beta1 * m_w[k] + (1.0 - beta1) * gw
                    v_w[k] = beta2 * v_w[k] + (1.0 - beta2) * (gw * gw)
                    self.weights[k] -= lr * (m_w[k] / bc1) / (np.sqrt(v_w[k] / bc2) + eps)

                    m_b[k] = beta1 * m_b[k] + (1.0 - beta1) * gb
                    v_b[k] = beta2 * v_b[k] + (1.0 - beta2) * (gb * gb)
                    self.biases[k] -= lr * (m_b[k] / bc1) / (np.sqrt(v_b[k] / bc2) + eps)

        # Gabungkan unscaling target ke lapis keluaran agar inferensi menghasilkan ppm langsung
        self.weights[2] = (self.weights[2] * y_std[None, :]).astype(np.float32)
        self.biases[2] = (self.biases[2] * y_std + y_mean).astype(np.float32)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        a1 = np.maximum(0.0, X @ self.weights[0] + self.biases[0])
        a2 = np.maximum(0.0, a1 @ self.weights[1] + self.biases[1])
        return (a2 @ self.weights[2] + self.biases[2]).astype(np.float32)


def kuantisasi_simetris_int8_per_kanal(w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Kuantisasi int8 simetris per kanal keluaran (satu skala per kolom/neuron keluaran).
    Mencegah target berskala kecil (etilena 0..20 ppm) kehilangan resolusi oleh target
    berskala besar (CO 0..533 ppm) pada lapis keluaran (perbaikan Gerbang Mutu G3).
    """
    maks = np.max(np.abs(w), axis=0)
    skala = np.where(maks > 1e-12, maks / 127.0, 1.0).astype(np.float32)
    q = np.clip(np.round(w / skala[None, :]), -127, 127).astype(np.int8)
    return q, skala


def prediksi_mlp_simulasi_int8(
    X_mentah: np.ndarray,
    rerata: np.ndarray,
    skala_fitur: np.ndarray,
    weights_f32: list[np.ndarray],
    biases_f32: list[np.ndarray],
) -> tuple[np.ndarray, dict[str, Any]]:
    xs = ((X_mentah - rerata) / skala_fitur).astype(np.float32)
    q_list, s_list = [], []
    for w in weights_f32:
        q, s = kuantisasi_simetris_int8_per_kanal(w)
        q_list.append(q)
        s_list.append(s)

    a = xs
    for idx_lapis, (q, s, b) in enumerate(zip(q_list, s_list, biases_f32)):
        w_deq = q.astype(np.float32) * s[None, :]
        z = a @ w_deq + b.astype(np.float32)
        a = np.maximum(0.0, z).astype(np.float32) if idx_lapis < len(q_list) - 1 else z.astype(np.float32)

    ukuran_bobot = (
        sum(q.nbytes for q in q_list)
        + sum(s.nbytes for s in s_list)
        + sum(b.nbytes for b in biases_f32)
        + rerata.nbytes
        + skala_fitur.nbytes
    )
    dim_tersembunyi_maks = max(w.shape[1] for w in weights_f32)
    penyangga_kerja = (X_mentah.shape[1] + 2 * dim_tersembunyi_maks) * 4
    return a, {
        "ukuran_bobot_byte": int(ukuran_bobot),
        "penyangga_kerja_byte": int(penyangga_kerja),
        "skala_bobot": [s.tolist() for s in s_list],
        "bobot_q": q_list,
    }


def bekukan_manifes_uji(konfig: dict[str, Any]) -> None:
    ds = konfig["dataset"]
    pp = konfig["praproses"]
    pb = konfig["pembagian"]
    dir_int = Path(ds["direktori_interim"])

    win_len = int(pp["panjang_jendela_baris"])
    jeda = int(pb["jeda_minimum_baris"])
    n_blok = int(pb["jumlah_blok_total"])
    b_uji = int(pb["indeks_blok_uji_beku"])

    info_kampanye = {}
    for kamp in ds["kampanye"]:
        nama = kamp["nama"]
        data = np.load(dir_int / f"{nama}_jendela.npz")
        start_row = data["start_row"]
        end_row = data["end_row"]
        total_valid_rows = int(data["total_valid_rows"][0])

        batas = buat_batas_blok(total_valid_rows, n_blok)
        split = bagi_indeks_blok_dengan_jeda(
            start_row=start_row,
            end_row=end_row,
            blok_kandidat=list(range(n_blok)),
            blok_uji=b_uji,
            batas_blok=batas,
            jeda_baris=jeda,
            panjang_jendela_baris=win_len,
        )
        idx_latih = split["idx_latih"]
        idx_uji = split["idx_uji"]
        info_kampanye[nama] = {
            "berkas_sumber": kamp["berkas"],
            "total_baris_valid": total_valid_rows,
            "total_jendela": int(start_row.shape[0]),
            "batas_blok_baris": [[int(a), int(b)] for a, b in batas],
            "blok_latih_cv": [b for b in range(n_blok) if b != b_uji],
            "blok_uji_beku": [b_uji],
            "jeda_minimum_baris": jeda,
            "jumlah_jendela_latih_cv": int(idx_latih.size),
            "jumlah_jendela_uji_beku": int(idx_uji.size),
            "jumlah_jendela_dibuang_jeda": int(split["jumlah_dibuang_jeda"]),
            "rentang_indeks_jendela_uji": [int(idx_uji[0]), int(idx_uji[-1])],
            "rentang_baris_uji": [int(start_row[idx_uji[0]]), int(end_row[idx_uji[-1]])],
        }

    manifes = {
        "schema_version": "1.0",
        "dataset": ds["kode"],
        "dataset_doi": ds["doi"],
        "protokol": pb["protokol"],
        "panjang_jendela_baris": win_len,
        "langkah_geser_baris": int(pp["langkah_geser_baris"]),
        "jeda_minimum_baris": jeda,
        "seed": int(konfig["seed"]),
        "dibekukan_pada": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kampanye": info_kampanye,
        "catatan": "Dibekukan dan di-commit sebelum penyetelan hiperparameter dimulai (Bagian 6.4).",
    }

    Path("hasil").mkdir(parents=True, exist_ok=True)
    jalur_manifes = Path("hasil/manifes_uji.json")
    jalur_manifes.write_text(json.dumps(manifes, indent=2), encoding="utf-8")
    sha = hitung_sha256(jalur_manifes)
    Path("hasil/manifes_uji.json.sha256").write_text(
        f"{sha}  hasil/manifes_uji.json\n", encoding="utf-8"
    )
    print(f"[latih] Manifes uji dibekukan -> {jalur_manifes} (SHA-256: {sha})")


def jalankan_nested_cv_kampanye(
    kamp: dict[str, Any],
    konfig: dict[str, Any],
    manifes_kamp: dict[str, Any],
) -> dict[str, Any]:
    nama = kamp["nama"]
    gas_pendamping = kamp["gas_pendamping"]
    seed = int(konfig["seed"])
    pp = konfig["praproses"]
    pb = konfig["pembagian"]
    pl = konfig["pelatihan"]
    anggaran = konfig["anggaran_perangkat"]

    data = np.load(Path(konfig["dataset"]["direktori_interim"]) / f"{nama}_jendela.npz")
    X_all = data["X"]
    y_all = data["y"]
    start_row = data["start_row"]
    end_row = data["end_row"]

    batas = [tuple(x) for x in manifes_kamp["batas_blok_baris"]]
    blok_cv = manifes_kamp["blok_latih_cv"]
    blok_uji_beku = manifes_kamp["blok_uji_beku"][0]
    win_len = int(pp["panjang_jendela_baris"])
    jeda = int(pb["jeda_minimum_baris"])

    split_akhir = bagi_indeks_blok_dengan_jeda(
        start_row, end_row, list(range(len(batas))), blok_uji_beku, batas, jeda, win_len
    )
    idx_uji_beku = split_akhir["idx_uji"]

    hasil_lipatan = []
    for fold_idx, outer_val_blok in enumerate(blok_cv):
        outer_split = bagi_indeks_blok_dengan_jeda(
            start_row, end_row, blok_cv, outer_val_blok, batas, jeda, win_len
        )
        idx_outer_tr = outer_split["idx_latih"]
        idx_outer_va = outer_split["idx_uji"]
        sisa_blok = [b for b in blok_cv if b != outer_val_blok]

        # 1. Inner CV Ridge (baseline)
        best_alpha = pl["ridge_alphas"][0]
        best_ridge_score = np.inf
        for alpha in pl["ridge_alphas"]:
            skor_inner = []
            for inner_val_blok in sisa_blok:
                in_split = bagi_indeks_blok_dengan_jeda(
                    start_row, end_row, sisa_blok, inner_val_blok, batas, jeda, win_len
                )
                sk_in = PenskalaStandard()
                X_in_tr = sk_in.fit_transform(X_all[in_split["idx_latih"]])
                X_in_va = sk_in.transform(X_all[in_split["idx_uji"]])
                W_in, b_in = latih_ridge(X_in_tr, y_all[in_split["idx_latih"]], float(alpha))
                pred_in = prediksi_ridge(X_in_va, W_in, b_in)
                err_p = np.sqrt(np.mean((pred_in[:, 0] - y_all[in_split["idx_uji"], 0]) ** 2))
                err_e = np.sqrt(np.mean((pred_in[:, 1] - y_all[in_split["idx_uji"], 1]) ** 2))
                skor_inner.append(
                    err_p / kamp["rentang_pendamping_ppm"][1] + err_e / kamp["rentang_etilena_ppm"][1]
                )
            mean_inner = float(np.mean(skor_inner))
            if mean_inner < best_ridge_score:
                best_ridge_score = mean_inner
                best_alpha = alpha

        sk_out = PenskalaStandard()
        X_out_tr = sk_out.fit_transform(X_all[idx_outer_tr])
        X_out_va = sk_out.transform(X_all[idx_outer_va])
        W_r, b_r = latih_ridge(X_out_tr, y_all[idx_outer_tr], float(best_alpha))
        pred_r_va = prediksi_ridge(X_out_va, W_r, b_r)
        metrik_ridge = evaluasi_dua_gas(y_all[idx_outer_va], pred_r_va, gas_pendamping)

        # 2. Inner CV TinyMLP
        best_mlp_cfg = pl["mlp_kandidat"][0]
        best_mlp_score = np.inf
        for cand_idx, cand in enumerate(pl["mlp_kandidat"]):
            skor_inner = []
            for inner_val_blok in sisa_blok:
                in_split = bagi_indeks_blok_dengan_jeda(
                    start_row, end_row, sisa_blok, inner_val_blok, batas, jeda, win_len
                )
                sk_in = PenskalaStandard()
                X_in_tr = sk_in.fit_transform(X_all[in_split["idx_latih"]])
                X_in_va = sk_in.transform(X_all[in_split["idx_uji"]])
                mlp_in = TinyMLP(
                    X_in_tr.shape[1], cand["hidden"], 2, seed=seed + fold_idx * 10 + cand_idx
                ).fit(
                    X_in_tr,
                    y_all[in_split["idx_latih"]],
                    lr=float(cand["lr"]),
                    l2=float(cand["l2"]),
                    epochs=int(cand["epochs"]),
                    batch_size=int(cand["batch_size"]),
                    seed=seed + fold_idx * 10 + cand_idx,
                )
                pred_in = mlp_in.predict(X_in_va)
                err_p = np.sqrt(np.mean((pred_in[:, 0] - y_all[in_split["idx_uji"], 0]) ** 2))
                err_e = np.sqrt(np.mean((pred_in[:, 1] - y_all[in_split["idx_uji"], 1]) ** 2))
                skor_inner.append(
                    err_p / kamp["rentang_pendamping_ppm"][1] + err_e / kamp["rentang_etilena_ppm"][1]
                )
            mean_inner = float(np.mean(skor_inner))
            if mean_inner < best_mlp_score:
                best_mlp_score = mean_inner
                best_mlp_cfg = cand

        mlp_out = TinyMLP(
            X_out_tr.shape[1], best_mlp_cfg["hidden"], 2, seed=seed + fold_idx
        ).fit(
            X_out_tr,
            y_all[idx_outer_tr],
            lr=float(best_mlp_cfg["lr"]),
            l2=float(best_mlp_cfg["l2"]),
            epochs=int(best_mlp_cfg["epochs"]),
            batch_size=int(best_mlp_cfg["batch_size"]),
            seed=seed + fold_idx,
        )
        pred_m_va = mlp_out.predict(X_out_va)
        metrik_mlp = evaluasi_dua_gas(y_all[idx_outer_va], pred_m_va, gas_pendamping)

        hasil_lipatan.append(
            {
                "lipatan": fold_idx,
                "blok_validasi_luar": outer_val_blok,
                "n_latih": int(idx_outer_tr.size),
                "n_uji": int(idx_outer_va.size),
                "jendela_dibuang_jeda": int(outer_split["jumlah_dibuang_jeda"]),
                "ridge_alpha": float(best_alpha),
                "mlp_cfg": best_mlp_cfg,
                "ridge": metrik_ridge,
                "mlp": metrik_mlp,
            }
        )
        print(
            f"[latih:{nama}] Lipatan {fold_idx} (blok {outer_val_blok}): "
            f"Ridge MAE({gas_pendamping}/etilena)="
            f"{metrik_ridge[gas_pendamping]['mae']:.2f}/{metrik_ridge['etilena']['mae']:.2f} | "
            f"MLP MAE={metrik_mlp[gas_pendamping]['mae']:.2f}/{metrik_mlp['etilena']['mae']:.2f}"
        )

    # Latih final di seluruh blok CV (B0..B4), evaluasi sekali pada B5 beku
    idx_cv_all = split_akhir["idx_latih"]
    sk_final = PenskalaStandard()
    X_cv_scaled = sk_final.fit_transform(X_all[idx_cv_all])
    X_test_scaled = sk_final.transform(X_all[idx_uji_beku])

    alpha_final = float(np.median([f["ridge_alpha"] for f in hasil_lipatan]))
    W_rf, b_rf = latih_ridge(X_cv_scaled, y_all[idx_cv_all], alpha_final)
    pred_ridge_beku = prediksi_ridge(X_test_scaled, W_rf, b_rf)
    metrik_ridge_beku = evaluasi_dua_gas(y_all[idx_uji_beku], pred_ridge_beku, gas_pendamping)

    skor_luar_mlp = [
        f["mlp"][gas_pendamping]["rmse"] / kamp["rentang_pendamping_ppm"][1]
        + f["mlp"]["etilena"]["rmse"] / kamp["rentang_etilena_ppm"][1]
        for f in hasil_lipatan
    ]
    cfg_terbaik = hasil_lipatan[int(np.argmin(skor_luar_mlp))]["mlp_cfg"]
    mlp_final = TinyMLP(X_cv_scaled.shape[1], cfg_terbaik["hidden"], 2, seed=seed).fit(
        X_cv_scaled,
        y_all[idx_cv_all],
        lr=float(cfg_terbaik["lr"]),
        l2=float(cfg_terbaik["l2"]),
        epochs=int(cfg_terbaik["epochs"]),
        batch_size=int(cfg_terbaik["batch_size"]),
        seed=seed,
    )
    pred_mlp_beku_f32 = mlp_final.predict(X_test_scaled)
    metrik_mlp_beku_f32 = evaluasi_dua_gas(y_all[idx_uji_beku], pred_mlp_beku_f32, gas_pendamping)

    pred_mlp_beku_int8, info_kuant = prediksi_mlp_simulasi_int8(
        X_all[idx_uji_beku],
        sk_final.rerata_,
        sk_final.skala_,
        mlp_final.weights,
        mlp_final.biases,
    )
    metrik_mlp_beku_int8 = evaluasi_dua_gas(y_all[idx_uji_beku], pred_mlp_beku_int8, gas_pendamping)

    selisih_sim_maks_p = float(np.max(np.abs(pred_mlp_beku_int8[:, 0] - pred_mlp_beku_f32[:, 0])))
    selisih_sim_maks_e = float(np.max(np.abs(pred_mlp_beku_int8[:, 1] - pred_mlp_beku_f32[:, 1])))

    assert info_kuant["ukuran_bobot_byte"] <= int(anggaran["max_bobot_byte"]), (
        f"Anggaran bobot terlampaui: {info_kuant['ukuran_bobot_byte']} > {anggaran['max_bobot_byte']}"
    )
    assert info_kuant["penyangga_kerja_byte"] <= int(anggaran["max_penyangga_byte"]), (
        f"Anggaran penyangga terlampaui: {info_kuant['penyangga_kerja_byte']} > {anggaran['max_penyangga_byte']}"
    )

    Path("hasil").mkdir(parents=True, exist_ok=True)
    jalur_model = Path(f"hasil/model_P3_{nama}.npz")
    np.savez(
        jalur_model,
        rerata=sk_final.rerata_,
        skala=sk_final.skala_,
        w0=mlp_final.weights[0],
        b0=mlp_final.biases[0],
        w1=mlp_final.weights[1],
        b1=mlp_final.biases[1],
        w2=mlp_final.weights[2],
        b2=mlp_final.biases[2],
        ridge_w=W_rf,
        ridge_b=b_rf,
        idx_uji_beku=idx_uji_beku,
    )

    return {
        "kampanye": nama,
        "gas_pendamping": gas_pendamping,
        "jalur_model": str(jalur_model),
        "sha256_model": hitung_sha256(jalur_model),
        "lipatan_cv": hasil_lipatan,
        "uji_beku": {
            "n_latih_cv": int(idx_cv_all.size),
            "n_uji_beku": int(idx_uji_beku.size),
            "jendela_dibuang_jeda": int(split_akhir["jumlah_dibuang_jeda"]),
            "ridge_alpha_final": alpha_final,
            "mlp_cfg_final": cfg_terbaik,
            "ridge_f32": metrik_ridge_beku,
            "mlp_f32": metrik_mlp_beku_f32,
            "mlp_simulasi_int8": metrik_mlp_beku_int8,
            "kuantisasi_info": {
                "ukuran_bobot_byte": info_kuant["ukuran_bobot_byte"],
                "penyangga_kerja_byte": info_kuant["penyangga_kerja_byte"],
                "selisih_sim_maks_pendamping_ppm": selisih_sim_maks_p,
                "selisih_sim_maks_etilena_ppm": selisih_sim_maks_e,
            },
        },
        "prediksi_beku": {
            "y_true": y_all[idx_uji_beku],
            "y_pred_f32": pred_mlp_beku_f32,
            "y_pred_int8": pred_mlp_beku_int8,
            "y_pred_ridge": pred_ridge_beku,
        },
    }


def simpan_lingkungan(jalur: Path) -> None:
    hasil_pip = subprocess.run(
        [sys.executable, "-m", "pip", "freeze"],
        capture_output=True,
        text=True,
        check=False,
    )
    teks = (
        f"Python: {sys.version}\n"
        f"Platform: {platform.platform()}\n"
        f"Waktu: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n\n"
        f"--- pip freeze ---\n{hasil_pip.stdout}"
    )
    jalur.write_text(teks, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pelatihan dan validasi silang bersarang D3/P3")
    parser.add_argument("--config", default="src/konfigurasi.yaml")
    parser.add_argument("--bekukan-manifes", action="store_true")
    parser.add_argument("--jalankan-pelatihan", action="store_true")
    parser.add_argument("--tag-keluaran", default="utama")
    args = parser.parse_args()

    konfig = muat_konfigurasi(Path(args.config))

    if args.bekukan_manifes:
        bekukan_manifes_uji(konfig)

    if args.jalankan_pelatihan:
        jalur_manifes = Path("hasil/manifes_uji.json")
        if not jalur_manifes.exists():
            raise FileNotFoundError(
                "hasil/manifes_uji.json belum ada. Jalankan --bekukan-manifes dan commit dulu sebelum pelatihan!"
            )
        manifes = json.loads(jalur_manifes.read_text(encoding="utf-8"))
        semua_hasil = {}
        baris_csv = [
            "kampanye,lipatan,blok_val,n_latih,n_uji,"
            "ridge_mae_pendamping,ridge_rmse_pendamping,ridge_r2_pendamping,"
            "ridge_mae_etilena,ridge_rmse_etilena,ridge_r2_etilena,"
            "mlp_mae_pendamping,mlp_rmse_pendamping,mlp_r2_pendamping,"
            "mlp_mae_etilena,mlp_rmse_etilena,mlp_r2_etilena"
        ]
        baris_residu = [
            "kampanye,indeks_sampel,pendamping_acuan_ppm,pendamping_pred_ppm,pendamping_residu_ppm,"
            "etilena_acuan_ppm,etilena_pred_ppm,etilena_residu_ppm"
        ]

        for kamp in konfig["dataset"]["kampanye"]:
            nama = kamp["nama"]
            res = jalankan_nested_cv_kampanye(kamp, konfig, manifes["kampanye"][nama])
            gp = res["gas_pendamping"]

            for f in res["lipatan_cv"]:
                r_p, r_e = f["ridge"][gp], f["ridge"]["etilena"]
                m_p, m_e = f["mlp"][gp], f["mlp"]["etilena"]
                baris_csv.append(
                    f"{nama},{f['lipatan']},{f['blok_validasi_luar']},{f['n_latih']},{f['n_uji']},"
                    f"{r_p['mae']:.6f},{r_p['rmse']:.6f},{r_p['r2']:.6f},"
                    f"{r_e['mae']:.6f},{r_e['rmse']:.6f},{r_e['r2']:.6f},"
                    f"{m_p['mae']:.6f},{m_p['rmse']:.6f},{m_p['r2']:.6f},"
                    f"{m_e['mae']:.6f},{m_e['rmse']:.6f},{m_e['r2']:.6f}"
                )

            pb_res = res.pop("prediksi_beku")
            yt = pb_res["y_true"]
            yp = pb_res["y_pred_f32"]
            for i in range(yt.shape[0]):
                baris_residu.append(
                    f"{nama},{i},{yt[i,0]:.4f},{yp[i,0]:.4f},{(yp[i,0]-yt[i,0]):.4f},"
                    f"{yt[i,1]:.4f},{yp[i,1]:.4f},{(yp[i,1]-yt[i,1]):.4f}"
                )

            semua_hasil[nama] = res

        Path("hasil/skor_per_lipatan.csv").write_text("\n".join(baris_csv) + "\n", encoding="utf-8")
        Path("hasil/residu_P3.csv").write_text("\n".join(baris_residu) + "\n", encoding="utf-8")
        jalur_metrik = Path(f"hasil/metrik_P3_{args.tag_keluaran}.json")
        jalur_metrik.write_text(
            json.dumps(
                {
                    "seed": int(konfig["seed"]),
                    "sha256_manifes_uji": hitung_sha256(jalur_manifes),
                    "dibangkitkan_pada": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "hasil": semua_hasil,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        simpan_lingkungan(Path("hasil/lingkungan.txt"))
        print(f"[latih] Selesai -> {jalur_metrik}, hasil/skor_per_lipatan.csv, hasil/residu_P3.csv")


if __name__ == "__main__":
    main()
