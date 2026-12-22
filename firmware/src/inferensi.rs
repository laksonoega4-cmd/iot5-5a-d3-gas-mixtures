//! Modul inferensi TinyMLP terkuantisasi int8 simetris.
//! Terisolasi penuh dari modul jaringan agar kesetaraan keluaran terhadap Python
//! dapat diverifikasi secara luring tanpa menyalakan Wi-Fi (Gambar 7.1).

#[cfg(not(feature = "espidf"))]
use std::time::Instant;

use crate::model::{
    B0, B1, B2, FITUR_RERATA, FITUR_SKALA, JUMLAH_FITUR, JUMLAH_H1, JUMLAH_H2, JUMLAH_TARGET,
    W0_Q, W0_SKALA, W1_Q, W1_SKALA, W2_Q, W2_SKALA,
};
use crate::vektor_acuan::{KELUARAN_ACUAN_F32, KELUARAN_ACUAN_INT8, VEKTOR_UJI};

/// Menjalankan inferensi TinyMLP int8 atas satu vektor 96 fitur.
/// Seluruh penyangga kerja berada di stack (tanpa alokasi heap).
pub fn inferensi(masukan: &[f32; JUMLAH_FITUR]) -> [f32; JUMLAH_TARGET] {
    let mut xs = [0.0_f32; JUMLAH_FITUR];
    for i in 0..JUMLAH_FITUR {
        xs[i] = (masukan[i] - FITUR_RERATA[i]) / FITUR_SKALA[i];
    }

    // Lapis 0 + ReLU (skala int8 per kanal keluaran)
    let mut a1 = [0.0_f32; JUMLAH_H1];
    for j in 0..JUMLAH_H1 {
        let mut acc = 0.0_f32;
        let sc = W0_SKALA[j];
        for i in 0..JUMLAH_FITUR {
            acc += xs[i] * ((W0_Q[j][i] as f32) * sc);
        }
        let z = acc + B0[j];
        a1[j] = if z > 0.0 { z } else { 0.0 };
    }

    // Lapis 1 + ReLU
    let mut a2 = [0.0_f32; JUMLAH_H2];
    for j in 0..JUMLAH_H2 {
        let mut acc = 0.0_f32;
        let sc = W1_SKALA[j];
        for i in 0..JUMLAH_H1 {
            acc += a1[i] * ((W1_Q[j][i] as f32) * sc);
        }
        let z = acc + B1[j];
        a2[j] = if z > 0.0 { z } else { 0.0 };
    }

    // Lapis 2 (Linear, langsung dalam satuan ppm)
    let mut out = [0.0_f32; JUMLAH_TARGET];
    for j in 0..JUMLAH_TARGET {
        let mut acc = 0.0_f32;
        let sc = W2_SKALA[j];
        for i in 0..JUMLAH_H2 {
            acc += a2[i] * ((W2_Q[j][i] as f32) * sc);
        }
        out[j] = acc + B2[j];
    }
    out
}

#[derive(Debug, Clone)]
pub struct RingkasanUjiAcuan {
    pub jumlah_vektor: usize,
    pub maks_selisih_vs_int8_p: f32,
    pub maks_selisih_vs_int8_e: f32,
    pub maks_selisih_vs_f32_p: f32,
    pub maks_selisih_vs_f32_e: f32,
    pub rata_selisih_vs_f32_p: f32,
    pub rata_selisih_vs_f32_e: f32,
    pub lulus_ambang: bool,
}

/// Menjalankan seluruh vektor acuan dan mengembalikan ringkasan + baris CSV untuk analisis/gnuplot.
pub fn jalankan_uji_acuan(ambang_p_ppm: f32, ambang_e_ppm: f32) -> (RingkasanUjiAcuan, Vec<String>) {
    let mut maks_int8_p = 0.0_f32;
    let mut maks_int8_e = 0.0_f32;
    let mut maks_f32_p = 0.0_f32;
    let mut maks_f32_e = 0.0_f32;
    let mut sum_f32_p = 0.0_f64;
    let mut sum_f32_e = 0.0_f64;

    let mut baris_csv = Vec::with_capacity(VEKTOR_UJI.len() + 1);
    baris_csv.push(
        "indeks,rust_p,rust_e,py_int8_p,py_int8_e,py_f32_p,py_f32_e,selisih_f32_p,selisih_f32_e"
            .to_string(),
    );

    for (i, masukan) in VEKTOR_UJI.iter().enumerate() {
        let keluaran = inferensi(masukan);
        let acuan_int8 = KELUARAN_ACUAN_INT8[i];
        let acuan_f32 = KELUARAN_ACUAN_F32[i];

        let d_int8_p = (keluaran[0] - acuan_int8[0]).abs();
        let d_int8_e = (keluaran[1] - acuan_int8[1]).abs();
        let d_f32_p = (keluaran[0] - acuan_f32[0]).abs();
        let d_f32_e = (keluaran[1] - acuan_f32[1]).abs();

        maks_int8_p = maks_int8_p.max(d_int8_p);
        maks_int8_e = maks_int8_e.max(d_int8_e);
        maks_f32_p = maks_f32_p.max(d_f32_p);
        maks_f32_e = maks_f32_e.max(d_f32_e);
        sum_f32_p += d_f32_p as f64;
        sum_f32_e += d_f32_e as f64;

        baris_csv.push(format!(
            "{},{:.6},{:.6},{:.6},{:.6},{:.6},{:.6},{:.6},{:.6}",
            i,
            keluaran[0],
            keluaran[1],
            acuan_int8[0],
            acuan_int8[1],
            acuan_f32[0],
            acuan_f32[1],
            d_f32_p,
            d_f32_e
        ));
    }

    let n = VEKTOR_UJI.len().max(1) as f64;
    let lulus = maks_f32_p <= ambang_p_ppm && maks_f32_e <= ambang_e_ppm;
    (
        RingkasanUjiAcuan {
            jumlah_vektor: VEKTOR_UJI.len(),
            maks_selisih_vs_int8_p: maks_int8_p,
            maks_selisih_vs_int8_e: maks_int8_e,
            maks_selisih_vs_f32_p: maks_f32_p,
            maks_selisih_vs_f32_e: maks_f32_e,
            rata_selisih_vs_f32_p: (sum_f32_p / n) as f32,
            rata_selisih_vs_f32_e: (sum_f32_e / n) as f32,
            lulus_ambang: lulus,
        },
        baris_csv,
    )
}

/// Pembaca waktu presisi mikrodetik: `esp_timer_get_time()` pada ESP32-S3, `Instant` pada host.
#[cfg(feature = "espidf")]
#[inline]
fn sekarang_us() -> u64 {
    unsafe { esp_idf_svc::sys::esp_timer_get_time() as u64 }
}

/// Mengukur sebaran waktu inferensi selama >= 1000 pengulangan (median, p95, maksimum dalam mikrodetik).
/// Melakukan pemanasan cache (warm cache) 10 kali sebelum pengukuran utama.
pub fn ukur_latensi_inferensi(pengulangan: usize) -> (u64, u64, u64, Vec<u64>) {
    let n = pengulangan.max(1000);
    let mut durasi_us = Vec::with_capacity(n);
    let masukan = &VEKTOR_UJI[0];
    let mut sink = 0.0_f32;

    // Pemanasan cache instruksi (warm cache)
    for _ in 0..10 {
        let y = std::hint::black_box(inferensi(std::hint::black_box(masukan)));
        sink += y[0];
    }

    for _ in 0..n {
        #[cfg(feature = "espidf")]
        let dt = {
            let t0 = sekarang_us();
            let y = std::hint::black_box(inferensi(std::hint::black_box(masukan)));
            let t1 = sekarang_us();
            sink += y[0];
            t1.saturating_sub(t0)
        };
        #[cfg(not(feature = "espidf"))]
        let dt = {
            let t0 = Instant::now();
            let y = std::hint::black_box(inferensi(std::hint::black_box(masukan)));
            let elapsed = t0.elapsed().as_micros() as u64;
            sink += y[0];
            elapsed
        };
        durasi_us.push(dt);
    }
    let _ = sink;
    let mut terurut = durasi_us.clone();
    terurut.sort_unstable();
    let median = terurut[n / 2];
    let idx_p95 = ((n as f64) * 0.95).ceil() as usize - 1;
    let p95 = terurut[idx_p95.min(n - 1)];
    let maks = terurut[n - 1];
    (median, p95, maks, durasi_us)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uji_acuan_dan_latensi() {
        let (ringkasan, _) = jalankan_uji_acuan(5.0, 0.5);
        assert!(
            ringkasan.maks_selisih_vs_int8_p <= 1e-3,
            "selisih int8 CO = {}",
            ringkasan.maks_selisih_vs_int8_p
        );
        assert!(
            ringkasan.maks_selisih_vs_int8_e <= 1e-3,
            "selisih int8 etilena = {}",
            ringkasan.maks_selisih_vs_int8_e
        );
        assert!(ringkasan.lulus_ambang);
        let (med, p95, maks, data) = ukur_latensi_inferensi(1000);
        assert_eq!(data.len(), 1000);
        assert!(med <= p95 && p95 <= maks);
    }
}
