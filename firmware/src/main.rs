//! Titik masuk utama firmware Kelas 5A (ESP32-S3 16 MB, Jalur B: std di atas ESP-IDF).
//! Memisahkan modul akuisisi, inferensi, telemetri, ota, dan jaringan sesuai Gambar 7.1.

#![allow(dead_code)]

mod akuisisi;
mod inferensi;
mod jaringan;
mod model;
mod ota;
mod telemetri;
mod vektor_acuan;

use akuisisi::ModeOperasi;
#[cfg(not(feature = "espidf"))]
use inferensi::jalankan_uji_acuan;
use inferensi::ukur_latensi_inferensi;
use jaringan::KonfigJaringan;
use model::{MODEL_ID, PENYANGGA_KERJA_BYTE, UKURAN_BOBOT_BYTE};
#[cfg(not(feature = "espidf"))]
use telemetri::PembatasLaju;
use telemetri::{susun_muatan_inferensi_p3, PenghitungPesan};

#[cfg(feature = "espidf")]
fn jalankan_mode_papan_esp32s3(cfg_net: &KonfigJaringan) {
    use esp_idf_svc::hal::delay::FreeRtos;
    use std::io::Write;
    use vektor_acuan::{KELUARAN_ACUAN_F32, KELUARAN_ACUAN_INT8, TARGET_ACUAN_PPM, VEKTOR_UJI};

    // Beri jeda singkat agar monitor serial PC siap menangkap seluruh baris
    FreeRtos::delay_ms(1200);

    let cpu_mhz = 240u32; // Ditetapkan via sdkconfig.defaults (CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y)
    println!("===MULAI_UJI_PAPAN_ESP32S3===");
    println!(
        "[papan] chip=ESP32-S3-rev0.2 | flash=16MB | cpu_mhz={} | cache=warm | device={} | model={} | bobot={} B | penyangga={} B",
        cpu_mhz, cfg_net.device_id, MODEL_ID, UKURAN_BOBOT_BYTE, PENYANGGA_KERJA_BYTE
    );

    // 1. Uji 100 vektor acuan secara streaming (hemat RAM & stack, tanpa Wi-Fi — Bagian 7.4)
    println!("===BEGIN_UJI_ACUAN===");
    println!("indeks,rust_p,rust_e,py_int8_p,py_int8_e,py_f32_p,py_f32_e,selisih_f32_p,selisih_f32_e");
    let mut maks_int8_p = 0.0_f32;
    let mut maks_int8_e = 0.0_f32;
    let mut maks_f32_p = 0.0_f32;
    let mut maks_f32_e = 0.0_f32;
    let mut sum_f32_p = 0.0_f64;
    let mut sum_f32_e = 0.0_f64;

    for (i, masukan) in VEKTOR_UJI.iter().enumerate() {
        let keluaran = inferensi::inferensi(masukan);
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

        println!(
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
        );
        if i % 10 == 9 {
            let _ = std::io::stdout().flush();
            FreeRtos::delay_ms(5);
        }
    }
    println!("===END_UJI_ACUAN===");
    let n = VEKTOR_UJI.len().max(1) as f64;
    let lulus = maks_f32_p <= 5.0 && maks_f32_e <= 0.5;
    println!(
        "[papan_acuan] n={} | maks_vs_f32=({:.4}, {:.4}) ppm | maks_vs_int8=({:.6}, {:.6}) ppm | rata_vs_f32=({:.4}, {:.4}) ppm | lulus={}",
        VEKTOR_UJI.len(),
        maks_f32_p,
        maks_f32_e,
        maks_int8_p,
        maks_int8_e,
        sum_f32_p / n,
        sum_f32_e / n,
        lulus
    );

    // 2. Pengukuran waktu inferensi >= 1000 pengulangan (Bagian 7.5 — 160 MHz, warm cache)
    let (med_us, p95_us, maks_us, latensi) = ukur_latensi_inferensi(1000);
    println!(
        "[papan_latensi] n=1000 | cpu_mhz={} | cache=warm | median={} us | p95={} us | maks={} us",
        cpu_mhz, med_us, p95_us, maks_us
    );
    println!("===BEGIN_WAKTU_INFERENSI===");
    println!("pengulangan,waktu_us");
    for (i, us) in latensi.iter().enumerate() {
        println!("{},{}", i, us);
        if i % 40 == 39 {
            let _ = std::io::stdout().flush();
            FreeRtos::delay_ms(5);
        }
    }
    println!("===END_WAKTU_INFERENSI===");

    // 3. Mode replay atas 100 cuplikan berlabel D3 (Bagian 8.2)
    println!("===BEGIN_REPLAY_HASIL===");
    println!("indeks,acuan_co_ppm,pred_co_ppm,acuan_etilena_ppm,pred_etilena_ppm,waktu_us,mode,synthetic");
    let mut penghitung = PenghitungPesan::baru(cfg_net.device_id);
    for (i, masukan) in VEKTOR_UJI.iter().enumerate() {
        let t0 = unsafe { esp_idf_svc::sys::esp_timer_get_time() as u64 };
        let y = inferensi::inferensi(masukan);
        let dt = (unsafe { esp_idf_svc::sys::esp_timer_get_time() as u64 }).saturating_sub(t0);
        let acuan = TARGET_ACUAN_PPM[i];
        println!(
            "{},{:.4},{:.4},{:.4},{:.4},{},replay,false",
            i, acuan[0], y[0], acuan[1], y[1], dt
        );
        if i == 0 {
            let msg = susun_muatan_inferensi_p3(
                &mut penghitung,
                "1970-01-01T00:00:00Z",
                false,
                2000,
                ModeOperasi::Replay,
                "CO",
                y[0],
                y[1],
                dt,
                "D3:ethylene_CO:vektor0",
            );
            println!("[papan_mqtt_contoh] {}", msg);
        }
        if i % 10 == 9 {
            let _ = std::io::stdout().flush();
            FreeRtos::delay_ms(5);
        }
    }
    println!("===END_REPLAY_HASIL===");
    println!("===SELESAI_UJI_PAPAN_ESP32S3===");
    let _ = std::io::stdout().flush();

    let _ = ota::esp_ota_slot::tandai_app_valid();

    let mut detik: u64 = 0;
    loop {
        FreeRtos::delay_ms(5000);
        detik += 5;
        println!("[papan_heartbeat] uptime_s={} | status=IDLE | model={}", detik, MODEL_ID);
    }
}

fn main() {
    #[cfg(feature = "espidf")]
    {
        esp_idf_svc::sys::link_patches();
        println!("[papan] app_main aktif, memulai thread uji 16KB stack...");
        let handle = std::thread::Builder::new()
            .name("uji_papan".into())
            .stack_size(16 * 1024)
            .spawn(|| {
                let cfg_net = KonfigJaringan::dari_env_kompilasi();
                jalankan_mode_papan_esp32s3(&cfg_net);
            })
            .expect("gagal membuat thread uji_papan");
        let _ = handle.join();
        return;
    }

    #[cfg(not(feature = "espidf"))]
    {
        use std::env;
        use std::fs;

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
}
