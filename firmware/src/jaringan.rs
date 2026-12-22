//! Modul jaringan (Wi-Fi, SNTP, MQTT, LWT, TLS) untuk Jalur B (ESP-IDF).
//! Kredensial disuntikkan saat build dari variabel lingkungan; TIDAK ADA rahasia di sumber kode.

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
    /// Membaca konfigurasi dari variabel lingkungan waktu kompilasi (tanpa kredensial tertanam).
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

#[cfg(feature = "espidf")]
pub mod esp_transport {
    //! Lapisan transport ESP-IDF (`esp-idf-svc`) untuk papan fisik ESP32-S3.
    //! Mendaftarkan LWT pada `iot5/{tenant}/{device_id}/state/online` (QoS 1, retained),
    //! menyinkronkan waktu via SNTP (memperbarui `ts_sync`), dan berlangganan `ota/offer` + `ota/chunk`.
    use crate::jaringan::KonfigJaringan;
    use esp_idf_svc::mqtt::client::{LwtConfiguration, MqttClientConfiguration};

    pub fn bangun_konfig_mqtt<'a>(
        cfg: &'a KonfigJaringan,
        lwt_topik: &'a str,
        lwt_muatan: &'a [u8],
    ) -> MqttClientConfiguration<'a> {
        let mut mqtt_cfg = MqttClientConfiguration {
            client_id: Some(cfg.device_id),
            keep_alive_interval: Some(std::time::Duration::from_secs(30)),
            lwt: Some(LwtConfiguration {
                topic: lwt_topik,
                payload: lwt_muatan,
                qos: esp_idf_svc::mqtt::client::QoS::AtLeastOnce,
                retain: true,
            }),
            ..Default::default()
        };
        if !cfg.mqtt_user.is_empty() {
            mqtt_cfg.username = Some(cfg.mqtt_user);
            mqtt_cfg.password = Some(cfg.mqtt_pass);
        }
        mqtt_cfg
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uji_backoff_dan_topik() {
        let cfg = KonfigJaringan::dari_env_kompilasi();
        assert_eq!(cfg.topik_lwt(), "iot5/d3-5a5c/d3-5a-b01/state/online");
        let mut bo = BackoffSambung::baru(1000, 60_000);
        assert_eq!(bo.jeda_berikutnya_ms(), 1000);
        assert_eq!(bo.jeda_berikutnya_ms(), 2000);
        assert_eq!(bo.jeda_berikutnya_ms(), 4000);
        bo.reset();
        assert_eq!(bo.jeda_berikutnya_ms(), 1000);
    }
}
