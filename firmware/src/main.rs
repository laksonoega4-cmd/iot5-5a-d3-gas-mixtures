//! Titik masuk utama firmware Kelas 5A (ESP32-S3, Jalur B: std di atas ESP-IDF).
//! Memisahkan modul akuisisi, inferensi, telemetri, ota, dan jaringan sesuai Gambar 7.1.

#![allow(dead_code)]

mod akuisisi;
mod inferensi;
mod jaringan;
mod model;
mod ota;
mod telemetri;
mod vektor_acuan;

use std::env;
use std::fs;

use akuisisi::ModeOperasi;
use inferensi::{jalankan_uji_acuan, ukur_latensi_inferensi};
use jaringan::KonfigJaringan;
use model::{MODEL_ID, PENYANGGA_KERJA_BYTE, UKURAN_BOBOT_BYTE};
use telemetri::{susun_muatan_inferensi_p3, PembatasLaju, PenghitungPesan};

fn main() {
    #[cfg(feature = "espidf")]
    esp_idf_svc::sys::link_patches();

    let args: Vec<String> = env::args().collect();
    let mode_arg = args.get(1).map(|s| s.as_str()).unwrap_or("uji_acuan");

    let cfg_net = KonfigJaringan::dari_env_kompilasi();
    println!(
        "[firmware] {} | model={} | bobot={} B | penyangga={} B | topik={}",
        cfg_net.device_id,
        MODEL_ID,
        UKURAN_BOBOT_BYTE,
        PENYANGGA_KERJA_BYTE,
        cfg_net.awalan_topik()
    );

    match mode_arg {
        "uji_acuan" => {
            let (ringkasan, baris_csv) = jalankan_uji_acuan(5.0, 0.5);
            println!(
                "[uji_acuan] n={} | maks_selisih_vs_f32=({:.4}, {:.4}) ppm | maks_vs_int8=({:.6}, {:.6}) ppm | lulus={}",
                ringkasan.jumlah_vektor,
                ringkasan.maks_selisih_vs_f32_p,
                ringkasan.maks_selisih_vs_f32_e,
                ringkasan.maks_selisih_vs_int8_p,
                ringkasan.maks_selisih_vs_int8_e,
                ringkasan.lulus_ambang
            );
            for baris in &baris_csv {
                println!("{}", baris);
            }

            let (med_us, p95_us, maks_us, _) = ukur_latensi_inferensi(1000);
            println!(
                "[latensi] n=1000 (warm cache) | median={} us | p95={} us | maks={} us",
                med_us, p95_us, maks_us
            );
        }
        "replay_contoh" => {
            let mut penghitung = PenghitungPesan::baru(cfg_net.device_id);
            let mut limiter = PembatasLaju::baru(1000);
            if limiter.boleh_terbit(1000) {
                let y = inferensi::inferensi(&vektor_acuan::VEKTOR_UJI[0]);
                let msg = susun_muatan_inferensi_p3(
                    &mut penghitung,
                    "2026-12-22T00:00:00Z",
                    false,
                    1000,
                    ModeOperasi::Replay,
                    "CO",
                    y[0],
                    y[1],
                    0,
                    "D3:ethylene_CO:vektor0",
                );
                println!("{}", msg);
            }
        }
        "simulasi_host_csv" => {
            // Keluaran simulasi host PC (BUKAN klaim pengukuran papan fisik ESP32-S3)
            let (ringkasan, baris_csv) = jalankan_uji_acuan(5.0, 0.5);
            let _ = fs::write("../hasil/uji_acuan_rust_host.csv", baris_csv.join("\n") + "\n");
            let (med, p95, maks, latensi) = ukur_latensi_inferensi(1000);
            let mut lat_baris = vec!["pengulangan,waktu_us".to_string()];
            for (i, us) in latensi.iter().enumerate() {
                lat_baris.push(format!("{},{}", i, us));
            }
            let _ = fs::write("../hasil/waktu_inferensi_host.csv", lat_baris.join("\n") + "\n");
            println!(
                "[simulasi_host_csv] n={} lulus={} | maks_vs_f32=({:.4}, {:.4}) ppm | latensi_host(us): med={} p95={} maks={}",
                ringkasan.jumlah_vektor,
                ringkasan.lulus_ambang,
                ringkasan.maks_selisih_vs_f32_p,
                ringkasan.maks_selisih_vs_f32_e,
                med,
                p95,
                maks
            );
        }
        _ => {
            println!("[firmware] Mode '{}' siap dijalankan pada target ESP32-S3.", mode_arg);
        }
    }
}
