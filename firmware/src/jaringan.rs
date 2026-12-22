//! Modul jaringan (Wi-Fi 2,4 GHz, SNTP, MQTT, LWT, TLS) untuk Jalur B (ESP-IDF).
//! Kredensial disuntikkan saat build dari variabel lingkungan (`firmware/.env`);
//! TIDAK ADA kata sandi/token di dalam sumber kode maupun riwayat commit.

pub struct KonfigJaringan {
    pub wifi_ssid: &'static str,
    pub wifi_pass: &'static str,
    pub mqtt_uri: &'static str,
    pub mqtt_user: &'static str,
    pub mqtt_pass: &'static str,
    pub tenant: &'static str,
    pub device_id: &'static str,
}

impl KonfigJaringan {
    pub fn dari_env_kompilasi() -> Self {
        Self {
            wifi_ssid: option_env!("WIFI_SSID").unwrap_or("UNCONFIGURED_SSID"),
            wifi_pass: option_env!("WIFI_PASSWORD").unwrap_or(""),
            mqtt_uri: option_env!("MQTT_BROKER_URI").unwrap_or("mqtt://localhost:1883"),
            mqtt_user: option_env!("MQTT_USERNAME").unwrap_or(""),
            mqtt_pass: option_env!("MQTT_PASSWORD").unwrap_or(""),
            tenant: option_env!("IOT5_TENANT").unwrap_or("d3-5a5c"),
            device_id: option_env!("IOT5_DEVICE_ID").unwrap_or("d3-5a-b01"),
        }
    }

    pub fn wifi_terkonfigurasi(&self) -> bool {
        !self.wifi_ssid.is_empty() && self.wifi_ssid != "UNCONFIGURED_SSID"
    }

    pub fn awalan_topik(&self) -> String {
        format!("iot5/{}/{}", self.tenant, self.device_id)
    }

    pub fn topik_lwt(&self) -> String {
        format!("{}/state/online", self.awalan_topik())
    }
}

/// Penghitung jeda backoff eksponensial (1s .. 60s) saat broker MQTT terputus (Pertanyaan A20).
pub struct BackoffSambung {
    pub percobaan: u32,
    pub dasar_ms: u64,
    pub maks_ms: u64,
}

impl BackoffSambung {
    pub fn baru(dasar_ms: u64, maks_ms: u64) -> Self {
        Self {
            percobaan: 0,
            dasar_ms,
            maks_ms,
        }
    }

    pub fn jeda_berikutnya_ms(&mut self) -> u64 {
        let shift = self.percobaan.min(10);
        let jeda = self.dasar_ms.saturating_mul(1u64 << shift).min(self.maks_ms);
        self.percobaan = self.percobaan.saturating_add(1);
        jeda
    }

    pub fn reset(&mut self) {
        self.percobaan = 0;
    }
}

/// Mengubah timestamp UNIX detik menjadi string UTC ISO 8601 (`YYYY-MM-DDTHH:MM:SSZ`).
/// Algoritma kalender sipil Howard Hinnant — deterministik, tanpa dependensi eksternal.
pub fn format_unix_ke_iso8601(secs: u64) -> String {
    let hari_total = (secs / 86400) as i64;
    let sisa = secs % 86400;
    let jam = sisa / 3600;
    let menit = (sisa % 3600) / 60;
    let detik = sisa % 60;

    let z = hari_total + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let y = (yoe as i64) + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let tahun = if m <= 2 { y + 1 } else { y };
    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z",
        tahun, m, d, jam, menit, detik
    )
}

#[cfg(feature = "espidf")]
pub mod esp_transport {
    //! Lapisan transport nyata ESP-IDF: Wi-Fi 2,4 GHz, SNTP (`ts_sync`), dan MQTT + LWT + TLS.
    use std::time::{Duration, SystemTime, UNIX_EPOCH};

    use esp_idf_svc::eventloop::EspSystemEventLoop;
    use esp_idf_svc::hal::modem::Modem;
    use esp_idf_svc::mqtt::client::{LwtConfiguration, MqttClientConfiguration, QoS};
    use esp_idf_svc::nvs::EspDefaultNvsPartition;
    use esp_idf_svc::sys::{self, EspError};
    use esp_idf_svc::wifi::{AuthMethod, BlockingWifi, ClientConfiguration, Configuration, EspWifi};

    use crate::jaringan::{format_unix_ke_iso8601, BackoffSambung, KonfigJaringan};

    /// Mengembalikan `(ts_iso8601_utc, ts_sync)` berdasarkan jam sistem ESP-IDF (SNTP).
    /// Jika belum tersinkronisasi (< 2025-01-01), `ts_sync = false` sesuai aturan T-MQTT-05.
    pub fn waktu_utc_sekarang() -> (String, bool) {
        const EPOCH_2025: u64 = 1_735_689_600;
        match SystemTime::now().duration_since(UNIX_EPOCH) {
            Ok(dur) if dur.as_secs() >= EPOCH_2025 => (format_unix_ke_iso8601(dur.as_secs()), true),
            _ => ("1970-01-01T00:00:00Z".to_string(), false),
        }
    }

    pub fn sambung_wifi(
        modem: Modem,
        sys_loop: EspSystemEventLoop,
        nvs: EspDefaultNvsPartition,
        cfg: &KonfigJaringan,
    ) -> Result<BlockingWifi<EspWifi<'static>>, EspError> {
        let esp_wifi = EspWifi::new(modem, sys_loop.clone(), Some(nvs))?;
        let mut wifi = BlockingWifi::wrap(esp_wifi, sys_loop)?;

        let auth = if cfg.wifi_pass.is_empty() {
            AuthMethod::None
        } else {
            AuthMethod::WPA2WPA3Personal
        };

        wifi.set_configuration(&Configuration::Client(ClientConfiguration {
            ssid: cfg.wifi_ssid.try_into().unwrap_or_default(),
            password: cfg.wifi_pass.try_into().unwrap_or_default(),
            auth_method: auth,
            ..Default::default()
        }))?;

        wifi.start()?;
        // Nonaktifkan power-save Wi-Fi agar penerimaan chunk OTA & MQTT responsif
        let _ = unsafe { sys::esp_wifi_set_ps(sys::wifi_ps_type_t_WIFI_PS_NONE) };
        let mut backoff = BackoffSambung::baru(1_000, 10_000);
        for percobaan in 1..=8u32 {
            println!(
                "[wifi] Percobaan {}/8 menyambung ke SSID '{}' (2,4 GHz)...",
                percobaan, cfg.wifi_ssid
            );
            match wifi.connect().and_then(|_| wifi.wait_netif_up()) {
                Ok(_) => {
                    println!("[wifi] Tersambung! IP: {:?}", wifi.wifi().sta_netif().get_ip_info());
                    return Ok(wifi);
                }
                Err(e) => {
                    println!("[wifi] Percobaan {} gagal ({:?}), mencoba ulang...", percobaan, e);
                    let _ = wifi.disconnect();
                    let jeda = backoff.jeda_berikutnya_ms();
                    std::thread::sleep(Duration::from_millis(jeda));
                }
            }
        }
        // Percobaan terakhir agar mengembalikan galat asli bila tetap gagal
        wifi.connect()?;
        wifi.wait_netif_up()?;
        Ok(wifi)
    }

    pub fn buat_client_id_unik(device_id: &str) -> String {
        let mut mac = [0u8; 6];
        let err = unsafe { sys::esp_read_mac(mac.as_mut_ptr(), sys::esp_mac_type_t_ESP_MAC_WIFI_STA) };
        if err == sys::ESP_OK {
            format!("{}-{:02x}{:02x}{:02x}", device_id, mac[3], mac[4], mac[5])
        } else {
            format!("{}-s3", device_id)
        }
    }

    pub fn bangun_konfig_mqtt<'a>(
        cfg: &'a KonfigJaringan,
        client_id_unik: &'a str,
        lwt_topik: &'a str,
        lwt_muatan: &'a [u8],
    ) -> MqttClientConfiguration<'a> {
        let mut mqtt_cfg = MqttClientConfiguration {
            client_id: Some(client_id_unik),
            keep_alive_interval: Some(Duration::from_secs(30)),
            reconnect_timeout: Some(Duration::from_secs(5)),
            buffer_size: 4096,
            out_buffer_size: 4096,
            lwt: Some(LwtConfiguration {
                topic: lwt_topik,
                payload: lwt_muatan,
                qos: QoS::AtLeastOnce,
                retain: true,
            }),
            ..Default::default()
        };
        if !cfg.mqtt_user.is_empty() {
            mqtt_cfg.username = Some(cfg.mqtt_user);
            mqtt_cfg.password = Some(cfg.mqtt_pass);
        }
        if cfg.mqtt_uri.starts_with("mqtts://") {
            mqtt_cfg.crt_bundle_attach = Some(sys::esp_crt_bundle_attach);
        }
        mqtt_cfg
    }

    pub fn heap_bebas_byte() -> u32 {
        unsafe { sys::esp_get_free_heap_size() }
    }

    pub fn rssi_wifi_dbm() -> i32 {
        let mut ap: sys::wifi_ap_record_t = unsafe { core::mem::zeroed() };
        let err = unsafe { sys::esp_wifi_sta_get_ap_info(&mut ap) };
        if err == sys::ESP_OK {
            ap.rssi as i32
        } else {
            -99
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uji_backoff_topik_dan_iso8601() {
        let cfg = KonfigJaringan::dari_env_kompilasi();
        assert_eq!(cfg.topik_lwt(), "iot5/d3-5a5c/d3-5a-b01/state/online");
        assert!(!cfg.wifi_terkonfigurasi());
        assert_eq!(format_unix_ke_iso8601(1_735_689_600), "2025-01-01T00:00:00Z");
        let mut bo = BackoffSambung::baru(1000, 60_000);
        assert_eq!(bo.jeda_berikutnya_ms(), 1000);
        assert_eq!(bo.jeda_berikutnya_ms(), 2000);
        assert_eq!(bo.jeda_berikutnya_ms(), 4000);
        bo.reset();
        assert_eq!(bo.jeda_berikutnya_ms(), 1000);
    }
}
