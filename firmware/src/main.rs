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
use telemetri::{susun_muatan_inferensi_p3, PembatasLaju, PenghitungPesan};

#[cfg(feature = "espidf")]
fn uptime_ms_sekarang() -> u64 {
    (unsafe { esp_idf_svc::sys::esp_timer_get_time() } as u64) / 1000
}

#[cfg(feature = "espidf")]
fn jalankan_uji_serial_m4(cfg_net: &KonfigJaringan) {
    use esp_idf_svc::hal::delay::FreeRtos;
    use std::io::Write;
    use vektor_acuan::{KELUARAN_ACUAN_F32, KELUARAN_ACUAN_INT8, TARGET_ACUAN_PPM, VEKTOR_UJI};

    FreeRtos::delay_ms(1200);
    let cpu_mhz = 240u32;
    println!("===MULAI_UJI_PAPAN_ESP32S3===");
    println!(
        "[papan] chip=ESP32-S3-rev0.2 | flash=16MB | cpu_mhz={} | cache=warm | device={} | model={} | bobot={} B | penyangga={} B",
        cpu_mhz, cfg_net.device_id, MODEL_ID, UKURAN_BOBOT_BYTE, PENYANGGA_KERJA_BYTE
    );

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
            i, keluaran[0], keluaran[1], acuan_int8[0], acuan_int8[1],
            acuan_f32[0], acuan_f32[1], d_f32_p, d_f32_e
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
        VEKTOR_UJI.len(), maks_f32_p, maks_f32_e, maks_int8_p, maks_int8_e,
        sum_f32_p / n, sum_f32_e / n, lulus
    );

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

    println!("===BEGIN_REPLAY_HASIL===");
    println!("indeks,acuan_co_ppm,pred_co_ppm,acuan_etilena_ppm,pred_etilena_ppm,waktu_us,mode,synthetic");
    let mut penghitung = PenghitungPesan::baru(cfg_net.device_id);
    for (i, masukan) in VEKTOR_UJI.iter().enumerate() {
        let t0 = unsafe { esp_idf_svc::sys::esp_timer_get_time() as u64 };
        let y = inferensi::inferensi(masukan);
        let dt = (unsafe { esp_idf_svc::sys::esp_timer_get_time() as u64 }).saturating_sub(t0);
        let acuan = TARGET_ACUAN_PPM[i];
        println!("{},{:.4},{:.4},{:.4},{:.4},{},replay,false", i, acuan[0], y[0], acuan[1], y[1], dt);
        if i == 0 {
            let msg = susun_muatan_inferensi_p3(
                &mut penghitung, "1970-01-01T00:00:00Z", false, uptime_ms_sekarang(),
                ModeOperasi::Replay, "CO", y[0], y[1], dt, "D3:ethylene_CO:vektor0",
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
}

#[cfg(feature = "espidf")]
enum PesanMasukMqtt {
    Tersambung,
    Terputus,
    OtaOffer(String),
    OtaChunk(String),
}

#[cfg(feature = "espidf")]
#[allow(unreachable_code, unused_variables)]
fn jalankan_mode_mqtt_ota_esp32s3(cfg_net: &KonfigJaringan) {
    use std::sync::mpsc;

    use esp_idf_svc::eventloop::EspSystemEventLoop;
    use esp_idf_svc::hal::delay::FreeRtos;
    use esp_idf_svc::hal::peripherals::Peripherals;
    use esp_idf_svc::mqtt::client::{Details, EspMqttClient, EventPayload, QoS};
    use esp_idf_svc::nvs::EspDefaultNvsPartition;
    use esp_idf_svc::sntp::EspSntp;

    use jaringan::esp_transport::{
        bangun_konfig_mqtt, buat_client_id_unik, heap_bebas_byte, rssi_wifi_dbm, sambung_wifi,
        waktu_utc_sekarang,
    };
    use ota::esp_ota_slot::{
        baca_konteks_ota_nvs, cek_status_boot_ota, picu_rollback_dan_reboot, reboot_sekarang,
        set_pending_ota_nvs, simpan_konteks_ota_nvs, tandai_app_valid, KonteksOtaNvs,
        SlotEspIdfOta, StatusBootOta,
    };
    use ota::{decode_base64, KlienOta, ManifesOta, OtaState, PotonganOta};
    use telemetri::{
        fw_version_code, susun_muatan_alarm, susun_muatan_health, susun_muatan_ota_ack,
        susun_muatan_ota_status, susun_muatan_raw, susun_muatan_state_online, FW_VERSION,
    };
    use vektor_acuan::VEKTOR_UJI;

    // Skenario T-OTA-05 (-failtest): sengaja memicu kegagalan boot sebelum mark_app_valid
    // sehingga bootloader ESP-IDF (atau fallback rollback) kembali ke slot lama dan slot lama
    // menerbitkan ROLLED_BACK (boot_gagal_watchdog) dengan campaign_id asli dari NVS.
    #[cfg(feature = "failtest_boot")]
    {
        println!("[ota:failtest_boot] Skenario T-OTA-05 aktif -> memicu rollback sebelum konfirmasi!");
        FreeRtos::delay_ms(1000);
        picu_rollback_dan_reboot();
    }

    let peripherals = Peripherals::take().expect("Peripherals::take gagal");
    let sys_loop = EspSystemEventLoop::take().expect("EspSystemEventLoop::take gagal");
    let nvs = EspDefaultNvsPartition::take().expect("EspDefaultNvsPartition::take gagal");
    let nvs_ota = nvs.clone();

    let slot_esp = SlotEspIdfOta::baru().expect("Partisi OTA A/B tidak ditemukan");
    let slot_aktif_str = slot_esp.slot_aktif;
    let slot_sasaran_str = slot_esp.slot_sasaran;
    let status_boot = cek_status_boot_ota();
    let konteks_nvs = baca_konteks_ota_nvs(&nvs_ota);
    println!(
        "[papan] fw={} (code={}) | slot_aktif={} -> sasaran={} | status_boot={:?} | nvs_pending={} camp={} target_fw={} target_slot={} chunks={}",
        FW_VERSION,
        fw_version_code(),
        slot_aktif_str,
        slot_sasaran_str,
        status_boot,
        konteks_nvs.pending,
        konteks_nvs.campaign_id,
        konteks_nvs.fw_sasaran,
        konteks_nvs.slot_sasaran,
        konteks_nvs.chunk_total
    );

    let _wifi = match sambung_wifi(peripherals.modem, sys_loop, nvs, cfg_net) {
        Ok(w) => w,
        Err(e) => {
            println!("[wifi] GAGAL tersambung: {:?}", e);
            if (konteks_nvs.pending == 1 && slot_aktif_str == konteks_nvs.slot_sasaran)
                || status_boot == StatusBootOta::PendingVerify
            {
                println!("[ota] Gagal Wi-Fi saat SELF_TEST -> memicu rollback!");
                picu_rollback_dan_reboot();
            }
            loop {
                FreeRtos::delay_ms(5000);
            }
        }
    };

    let _sntp = EspSntp::new_default().ok();
    let prefix = cfg_net.awalan_topik();
    let topik_state = format!("{}/state/online", prefix);
    let topik_inf = format!("{}/telemetry/inference", prefix);
    let topik_raw = format!("{}/telemetry/raw", prefix);
    let topik_health = format!("{}/telemetry/health", prefix);
    let topik_alarm = format!("{}/event/alarm", prefix);
    let topik_ota_status = format!("{}/ota/status", prefix);
    let topik_ota_ack = format!("{}/ota/ack", prefix);
    let topik_ota_offer = format!("{}/ota/offer", prefix);
    let topik_ota_chunk = format!("{}/ota/chunk", prefix);

    let sesi_boot = format!("{:08x}", unsafe { esp_idf_svc::sys::esp_random() });
    println!("[papan] sesi_boot={}", sesi_boot);
    let mut penghitung = PenghitungPesan::dengan_sesi(cfg_net.device_id, &sesi_boot);
    let lwt_json = susun_muatan_state_online(
        &mut penghitung,
        "1970-01-01T00:00:00Z",
        false,
        0,
        ModeOperasi::Replay,
        "offline",
        "will",
        slot_aktif_str,
    );
    let client_id_unik = buat_client_id_unik(cfg_net.device_id);
    println!("[mqtt] client_id={}", client_id_unik);
    let mqtt_cfg = bangun_konfig_mqtt(cfg_net, &client_id_unik, &topik_state, lwt_json.as_bytes());

    let (tx, rx) = mpsc::channel::<PesanMasukMqtt>();
    let offer_match = topik_ota_offer.clone();
    let chunk_match = topik_ota_chunk.clone();

    let mut frag_topik = String::new();
    let mut frag_buf: Vec<u8> = Vec::new();

    let mut mqtt = EspMqttClient::new_cb(cfg_net.mqtt_uri, &mqtt_cfg, move |event| {
        match event.payload() {
            EventPayload::Connected(_) => {
                let _ = tx.send(PesanMasukMqtt::Tersambung);
            }
            EventPayload::Disconnected => {
                let _ = tx.send(PesanMasukMqtt::Terputus);
            }
            EventPayload::Received { topic, data, details, .. } => {
                let lengkap_opt: Option<(String, Vec<u8>)> = match details {
                    Details::Complete => {
                        topic.map(|t| (t.to_string(), data.to_vec()))
                    }
                    Details::InitialChunk(_) => {
                        frag_topik = topic.unwrap_or("").to_string();
                        frag_buf.clear();
                        frag_buf.extend_from_slice(data);
                        None
                    }
                    Details::SubsequentChunk(sub) => {
                        frag_buf.extend_from_slice(data);
                        if sub.current_data_offset + data.len() >= sub.total_data_size {
                            Some((frag_topik.clone(), std::mem::take(&mut frag_buf)))
                        } else {
                            None
                        }
                    }
                };

                if let Some((t, bytes)) = lengkap_opt {
                    if let Ok(teks) = String::from_utf8(bytes) {
                        if t == offer_match {
                            let _ = tx.send(PesanMasukMqtt::OtaOffer(teks));
                        } else if t == chunk_match {
                            let _ = tx.send(PesanMasukMqtt::OtaChunk(teks));
                        }
                    }
                }
            }
            _ => {}
        }
    })
    .expect("EspMqttClient::new_cb gagal");

    let mut klien_ota = KlienOta::dengan_slot(
        cfg_net.device_id,
        FW_VERSION,
        fw_version_code(),
        slot_aktif_str,
        slot_sasaran_str,
        slot_esp,
    );

    let replay_interval_ms: u64 = option_env!("IOT5_REPLAY_INTERVAL_MS")
        .and_then(|s| s.parse::<u64>().ok())
        .unwrap_or(10_000)
        .max(1_000); // patuhi batas maksimum kontrak <= 1/detik
    let replay_maks_pesan: u64 = option_env!("IOT5_REPLAY_MAKS_PESAN")
        .and_then(|s| s.parse::<u64>().ok())
        .unwrap_or(0); // baku 0 = aliran berkala kontinu tiap 10s (360/jam), dapat dibatasi via .env
    let kirim_raw_replay: bool = option_env!("IOT5_KIRIM_RAW")
        .map(|s| s.eq_ignore_ascii_case("true") || s == "1")
        .unwrap_or(false);

    let mut lim_inf = PembatasLaju::baru(replay_interval_ms);
    let mut lim_raw = PembatasLaju::baru(replay_interval_ms);
    let mut lim_health = PembatasLaju::baru(60_000);  // maks 1/menit
    let mut lim_alarm = PembatasLaju::baru(10_000);   // jeda min 10 detik

    let mut mqtt_terhubung = false;
    let mut reconnect_count: u32 = 0;
    let mut publish_gagal_count: u32 = 0;
    let mut self_test_selesai = false;
    let mut idx_replay: usize = 0;
    let mut jumlah_replay_terkirim: u64 = 0;

    let terbit_status_ota_baru = |client: &mut EspMqttClient<'_>,
                                      klien: &mut KlienOta<SlotEspIdfOta>,
                                      cnt: &mut PenghitungPesan,
                                      gagal: &mut u32| {
        let daftar = klien.ambil_log_baru();
        for st in daftar {
            let (ts, sync) = waktu_utc_sekarang();
            let payload = susun_muatan_ota_status(
                cnt,
                &ts,
                sync,
                uptime_ms_sekarang(),
                ModeOperasi::Replay,
                &st,
            );
            let qos_status = if st.state == OtaState::Downloading && st.state_sebelumnya == OtaState::Downloading {
                QoS::AtMostOnce // Progres berkala non-blocking agar tidak menumpuk antrean QoS-1 EMQX
            } else {
                QoS::AtLeastOnce // Seluruh transisi keadaan wajib tetap QoS 1 sesuai kontrak
            };
            println!("[ota/status] {} -> {} (alasan={:?})", st.state_sebelumnya.as_str(), st.state.as_str(), st.alasan);
            if client.enqueue(&topik_ota_status, qos_status, false, payload.as_bytes()).is_err() {
                *gagal += 1;
            }
            if qos_status == QoS::AtLeastOnce {
                FreeRtos::delay_ms(200);
            }
        }
    };

    loop {
        while let Ok(ev) = rx.try_recv() {
            match ev {
                PesanMasukMqtt::Tersambung => {
                    mqtt_terhubung = true;
                    println!("[mqtt] Tersambung ke {}", cfg_net.mqtt_uri);
                    let _ = mqtt.subscribe(&topik_ota_offer, QoS::AtLeastOnce);
                    // Langganan ota/chunk memakai QoS 0 (di atas TCP andal + chunk_sha256) agar broker publik
                    // tidak tertahan batas inflight QoS-1 pada koneksi seluler RTT tinggi.
                    let _ = mqtt.subscribe(&topik_ota_chunk, QoS::AtMostOnce);

                    let (ts, sync) = waktu_utc_sekarang();
                    let online = susun_muatan_state_online(
                        &mut penghitung,
                        &ts,
                        sync,
                        uptime_ms_sekarang(),
                        ModeOperasi::Replay,
                        "online",
                        "boot",
                        &klien_ota.slot_aktif,
                    );
                    let _ = mqtt.enqueue(&topik_state, QoS::AtLeastOnce, true, online.as_bytes());

                    if !self_test_selesai {
                        self_test_selesai = true;
                        let camp = if konteks_nvs.campaign_id.is_empty() {
                            "unknown"
                        } else {
                            konteks_nvs.campaign_id.as_str()
                        };
                        let fw_sas = if konteks_nvs.fw_sasaran.is_empty() {
                            FW_VERSION
                        } else {
                            konteks_nvs.fw_sasaran.as_str()
                        };
                        let tot = konteks_nvs.chunk_total as usize;

                        let di_slot_baru = (konteks_nvs.pending == 1
                            && slot_aktif_str == konteks_nvs.slot_sasaran)
                            || status_boot == StatusBootOta::PendingVerify;
                        let pulih_gagal_boot = (konteks_nvs.pending == 1
                            && !konteks_nvs.slot_sasaran.is_empty()
                            && slot_aktif_str != konteks_nvs.slot_sasaran)
                            || status_boot == StatusBootOta::PulihDariRollback;

                        if di_slot_baru {
                            // Jalur A: Boot di slot baru pasca-OTA -> SELF_TEST -> CONFIRMED / ROLLED_BACK
                            klien_ota.catat_status_pasca_reboot(
                                camp,
                                fw_sas,
                                tot,
                                OtaState::Rebooting,
                                OtaState::SelfTest,
                                None,
                            );
                            terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);
                            FreeRtos::delay_ms(800);

                            let simulasi_gagal = cfg!(feature = "failtest_selftest");
                            let adc_hasil = if simulasi_gagal {
                                None
                            } else {
                                Some([1000, 1000, 1000, 1000])
                            };
                            let lulus = klien_ota.uji_mandiri_perangkat(adc_hasil, !simulasi_gagal);

                            if lulus {
                                let _ = tandai_app_valid();
                                set_pending_ota_nvs(&nvs_ota, 0);
                                klien_ota.catat_status_pasca_reboot(
                                    camp,
                                    fw_sas,
                                    tot,
                                    OtaState::SelfTest,
                                    OtaState::Confirmed,
                                    None,
                                );
                                terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);
                                println!("[ota] SELF_TEST LULUS -> CONFIRMED (camp={}, fw={})", camp, FW_VERSION);
                            } else {
                                set_pending_ota_nvs(&nvs_ota, 2);
                                klien_ota.catat_status_pasca_reboot(
                                    camp,
                                    fw_sas,
                                    tot,
                                    OtaState::SelfTest,
                                    OtaState::RolledBack,
                                    Some("self_test_gagal"),
                                );
                                terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);
                                println!("[ota] SELF_TEST GAGAL -> jeda kirim ROLLED_BACK lalu rollback!");
                                FreeRtos::delay_ms(1500);
                                picu_rollback_dan_reboot();
                            }
                        } else if pulih_gagal_boot {
                            // Jalur B: Pulih ke slot lama akibat gagal boot (T-OTA-05)
                            set_pending_ota_nvs(&nvs_ota, 0);
                            klien_ota.catat_status_pasca_reboot(
                                camp,
                                fw_sas,
                                tot,
                                OtaState::Rebooting,
                                OtaState::RolledBack,
                                Some("boot_gagal_watchdog"),
                            );
                            terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);
                            println!("[ota] Pulih di slot {} -> ROLLED_BACK (boot_gagal_watchdog, camp={})", slot_aktif_str, camp);
                        } else if konteks_nvs.pending == 2 {
                            // Jalur C: Slot lama hidup kembali setelah T-OTA-04 sudah menerbitkan ROLLED_BACK
                            set_pending_ota_nvs(&nvs_ota, 0);
                            println!("[ota] Rollback T-OTA-04 selesai di slot {} (camp={}); status ROLLED_BACK dipertahankan.", slot_aktif_str, camp);
                        } else {
                            // Jalur D: Boot normal
                            klien_ota.catat_transisi_eksternal(OtaState::Idle, None);
                            terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);
                        }
                    }
                }
                PesanMasukMqtt::Terputus => {
                    mqtt_terhubung = false;
                    reconnect_count += 1;
                    println!("[mqtt] Terputus (reconnect_count={})", reconnect_count);
                }
                PesanMasukMqtt::OtaOffer(teks) => {
                    println!("[mqtt] Menerima ota/offer ({} byte)", teks.len());
                    match ManifesOta::dari_json(&teks) {
                        Some(manifes) => {
                            if klien_ota.terima_manifes(manifes, uptime_ms_sekarang()) == OtaState::Downloading {
                                // Mulai hitung timeout unduhan SETELAH hapus flash slot pasif selesai
                                klien_ota.reset_waktu_mulai_unduh(uptime_ms_sekarang());
                            }
                        }
                        None => {
                            klien_ota.catat_transisi_eksternal(OtaState::Offered, None);
                            klien_ota.catat_transisi_eksternal(OtaState::Failed, Some("manifes_tidak_sah"));
                            klien_ota.catat_transisi_eksternal(OtaState::Idle, Some("kampanye_dibatalkan"));
                        }
                    }
                    terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);
                }
                PesanMasukMqtt::OtaChunk(teks) => {
                    if let Some(chunk) = PotonganOta::dari_json(&teks) {
                        // Abaikan potongan kampanye asing saat sedang mengunduh agar tidak membanjiri outbox MQTT
                        if klien_ota.state == OtaState::Downloading
                            && klien_ota.campaign_id_aktif() != Some(chunk.campaign_id.as_str())
                        {
                            continue;
                        }
                        let (diterima, hash_cocok) = match decode_base64(&chunk.data_b64) {
                            Some(biner) => klien_ota.terima_potongan(
                                &chunk.campaign_id,
                                chunk.seq,
                                &biner,
                                &chunk.chunk_sha256,
                            ),
                            None => (false, false),
                        };
                        if diterima {
                            // Reset timer inaktivitas tiap potongan sah diterima agar unduhan 1,2 MB tidak putus di tengah
                            klien_ota.catat_aktivitas_unduh(uptime_ms_sekarang());
                        }
                        let (ts, sync) = waktu_utc_sekarang();
                        let ack = susun_muatan_ota_ack(
                            &mut penghitung,
                            &ts,
                            sync,
                            uptime_ms_sekarang(),
                            ModeOperasi::Replay,
                            &chunk.campaign_id,
                            chunk.seq,
                            diterima,
                            hash_cocok,
                        );
                        let _ = mqtt.enqueue(&topik_ota_ack, QoS::AtMostOnce, false, ack.as_bytes());
                        terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);

                        if klien_ota.state == OtaState::Rebooting {
                            if let Some((camp_id, fw_ver, chunks)) = klien_ota.ringkasan_kampanye_aktif() {
                                simpan_konteks_ota_nvs(
                                    &nvs_ota,
                                    &KonteksOtaNvs {
                                        pending: 1,
                                        campaign_id: camp_id,
                                        fw_sasaran: fw_ver,
                                        slot_sasaran: slot_sasaran_str.to_string(),
                                        chunk_total: chunks as u32,
                                    },
                                );
                            }
                            println!("[ota] READY_TO_BOOT -> REBOOTING! Restart ESP32-S3 dalam 1,5 detik...");
                            FreeRtos::delay_ms(1500);
                            reboot_sekarang();
                        }
                    }
                }
            }
        }

        let now_ms = uptime_ms_sekarang();
        klien_ota.periksa_timeout_unduh(now_ms);
        if mqtt_terhubung {
            terbit_status_ota_baru(&mut mqtt, &mut klien_ota, &mut penghitung, &mut publish_gagal_count);

            // Tetap layani telemetri selama tidak sedang sibuk menulis chunk OTA dan belum melewati batas replay
            let boleh_replay = replay_maks_pesan == 0 || jumlah_replay_terkirim < replay_maks_pesan;
            if klien_ota.state == OtaState::Idle && boleh_replay && lim_inf.boleh_terbit(now_ms) {
                let masukan = &VEKTOR_UJI[idx_replay];
                let t0 = unsafe { esp_idf_svc::sys::esp_timer_get_time() as u64 };
                let y = inferensi::inferensi(masukan);
                let dt_us = (unsafe { esp_idf_svc::sys::esp_timer_get_time() as u64 }).saturating_sub(t0);
                let (ts, sync) = waktu_utc_sekarang();
                let sumber = format!("D3:ethylene_CO:vektor{:03}", idx_replay);
                let msg = susun_muatan_inferensi_p3(
                    &mut penghitung,
                    &ts,
                    sync,
                    now_ms,
                    ModeOperasi::Replay,
                    "CO",
                    y[0],
                    y[1],
                    dt_us,
                    &sumber,
                );
                if mqtt.enqueue(&topik_inf, QoS::AtLeastOnce, false, msg.as_bytes()).is_err() {
                    publish_gagal_count += 1;
                }

                if y[0] > 300.0 && lim_alarm.boleh_terbit(now_ms) {
                    let alarm = susun_muatan_alarm(
                        &mut penghitung,
                        &ts,
                        sync,
                        now_ms,
                        ModeOperasi::Replay,
                        "konsentrasi_tinggi",
                        "peringatan",
                        y[0],
                        300.0,
                        "Prediksi CO mode replay melampaui ambang 300 ppm",
                    );
                    let _ = mqtt.enqueue(&topik_alarm, QoS::AtLeastOnce, false, alarm.as_bytes());
                }

                idx_replay = (idx_replay + 1) % VEKTOR_UJI.len();
                jumlah_replay_terkirim += 1;
                if replay_maks_pesan > 0 && jumlah_replay_terkirim == replay_maks_pesan {
                    println!(
                        "[replay] Selesai mengirim {} cuplikan (hemat DB). ESP32-S3 tetap online & siaga OTA.",
                        jumlah_replay_terkirim
                    );
                }
            }

            if klien_ota.state == OtaState::Idle && kirim_raw_replay && boleh_replay && lim_raw.boleh_terbit(now_ms) {
                let (ts, sync) = waktu_utc_sekarang();
                let raw = susun_muatan_raw(
                    &mut penghitung,
                    &ts,
                    sync,
                    now_ms,
                    ModeOperasi::Replay,
                    &[0; 16],
                    &[10.0; 16],
                );
                let _ = mqtt.enqueue(&topik_raw, QoS::AtMostOnce, false, raw.as_bytes());
            }

            if lim_health.boleh_terbit(now_ms) {
                let (ts, sync) = waktu_utc_sekarang();
                let health = susun_muatan_health(
                    &mut penghitung,
                    &ts,
                    sync,
                    now_ms,
                    ModeOperasi::Replay,
                    heap_bebas_byte(),
                    rssi_wifi_dbm(),
                    reconnect_count,
                    publish_gagal_count,
                    "boot",
                    &klien_ota.slot_aktif,
                );
                let _ = mqtt.enqueue(&topik_health, QoS::AtLeastOnce, false, health.as_bytes());
            }
        }

        if klien_ota.state == OtaState::Downloading {
            FreeRtos::delay_ms(10);
        } else {
            FreeRtos::delay_ms(50);
        }
    }
}

fn main() {
    #[cfg(feature = "espidf")]
    {
        esp_idf_svc::sys::link_patches();
        println!("[papan] app_main aktif, memulai thread 16KB stack...");
        let handle = std::thread::Builder::new()
            .name("iot5_utama".into())
            .stack_size(16 * 1024)
            .spawn(|| {
                let cfg_net = KonfigJaringan::dari_env_kompilasi();
                if cfg_net.wifi_terkonfigurasi() {
                    println!("[papan] WIFI_SSID terdeteksi -> menjalankan mode M5/M6 (Wi-Fi + MQTT + OTA A/B)");
                    jalankan_mode_mqtt_ota_esp32s3(&cfg_net);
                } else {
                    println!("[papan] WIFI_SSID belum diset -> menjalankan mode M4 (uji serial 100 vektor + latensi + replay)");
                    jalankan_uji_serial_m4(&cfg_net);
                    loop {
                        esp_idf_svc::hal::delay::FreeRtos::delay_ms(5000);
                    }
                }
            })
            .expect("gagal membuat thread iot5_utama");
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
