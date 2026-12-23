//! Modul telemetri MQTT: menyusun seluruh muatan JSON Kelas 5A sesuai kontrak v1.0
//! dan menegakkan pembatasan laju terbit di sisi perangkat (Aturan M6).

use crate::akuisisi::ModeOperasi;
use crate::model::{MODEL_ID, MODEL_SHA256};
use crate::ota::OtaStatusPayload;

pub const SCHEMA_VERSION: &str = "1.0";
pub const FW_VERSION: &str = match option_env!("IOT5_FW_VERSION") {
    Some(v) => v,
    None => env!("CARGO_PKG_VERSION"),
};

pub fn fw_version_code() -> u32 {
    option_env!("IOT5_FW_VERSION_CODE")
        .and_then(|s| s.parse::<u32>().ok())
        .unwrap_or(1)
}

/// Pembatas laju sederhana berbasis waktu monoton (milidetik).
pub struct PembatasLaju {
    interval_min_ms: u64,
    terakhir_terbit_ms: Option<u64>,
}

impl PembatasLaju {
    pub fn baru(interval_min_ms: u64) -> Self {
        Self {
            interval_min_ms,
            terakhir_terbit_ms: None,
        }
    }

    pub fn boleh_terbit(&mut self, sekarang_ms: u64) -> bool {
        match self.terakhir_terbit_ms {
            None => {
                self.terakhir_terbit_ms = Some(sekarang_ms);
                true
            }
            Some(prev) if sekarang_ms.saturating_sub(prev) >= self.interval_min_ms => {
                self.terakhir_terbit_ms = Some(sekarang_ms);
                true
            }
            _ => false,
        }
    }
}

pub struct PenghitungPesan {
    pub device_id: String,
    sesi: Option<String>,
    urut: u64,
}

impl PenghitungPesan {
    pub fn baru(device_id: &str) -> Self {
        Self {
            device_id: device_id.to_string(),
            sesi: None,
            urut: 0,
        }
    }

    pub fn dengan_sesi(device_id: &str, sesi: &str) -> Self {
        Self {
            device_id: device_id.to_string(),
            sesi: Some(sesi.to_string()),
            urut: 0,
        }
    }

    pub fn berikutnya(&mut self) -> String {
        self.urut += 1;
        match &self.sesi {
            Some(s) => format!("{}-{}-{:06}", self.device_id, s, self.urut),
            None => format!("{}-{:09}", self.device_id, self.urut),
        }
    }
}

pub fn susun_muatan_inferensi_p3(
    penghitung: &mut PenghitungPesan,
    ts_utc: &str,
    ts_sync: bool,
    uptime_ms: u64,
    mode: ModeOperasi,
    gas_pendamping: &str,
    nilai_pendamping_ppm: f32,
    nilai_etilena_ppm: f32,
    latensi_us: u64,
    sumber_cuplikan: &str,
) -> String {
    let msg_id = penghitung.berikutnya();
    format!(
        concat!(
            "{{\"schema_version\":\"{}\",\"device_id\":\"{}\",\"msg_id\":\"{}\",",
            "\"ts\":\"{}\",\"ts_sync\":{},\"uptime_ms\":{},\"fw_version\":\"{}\",",
            "\"mode\":\"{}\",\"synthetic\":false,",
            "\"model_id\":\"{}\",\"model_sha256\":\"{}\",\"tugas\":\"regresi\",",
            "\"label\":null,\"label_idx\":null,\"skor\":null,",
            "\"nilai\":{{\"gas_companion_ppm\":{:.3},\"ethylene_ppm\":{:.3},\"{}\":{:.3},\"etilena\":{:.3}}},\"nilai_satuan\":\"ppm\",",
            "\"latensi_inferensi_us\":{},\"sumber_cuplikan\":\"{}\"}}"
        ),
        SCHEMA_VERSION,
        penghitung.device_id,
        msg_id,
        ts_utc,
        ts_sync,
        uptime_ms,
        FW_VERSION,
        mode.as_str(),
        MODEL_ID,
        MODEL_SHA256,
        nilai_pendamping_ppm,
        nilai_etilena_ppm,
        gas_pendamping,
        nilai_pendamping_ppm,
        nilai_etilena_ppm,
        latensi_us,
        sumber_cuplikan,
    )
}

pub fn susun_muatan_raw(
    penghitung: &mut PenghitungPesan,
    ts_utc: &str,
    ts_sync: bool,
    uptime_ms: u64,
    mode: ModeOperasi,
    adc: &[i32; 16],
    kohm: &[f32; 16],
) -> String {
    let msg_id = penghitung.berikutnya();
    let kanal = "[\"s00\",\"s01\",\"s02\",\"s03\",\"s04\",\"s05\",\"s06\",\"s07\",\"s08\",\"s09\",\"s10\",\"s11\",\"s12\",\"s13\",\"s14\",\"s15\"]";
    let adc_str = adc.iter().map(|v| v.to_string()).collect::<Vec<_>>().join(",");
    let kohm_str = kohm
        .iter()
        .map(|v| format!("{:.3}", v))
        .collect::<Vec<_>>()
        .join(",");

    format!(
        concat!(
            "{{\"schema_version\":\"{}\",\"device_id\":\"{}\",\"msg_id\":\"{}\",",
            "\"ts\":\"{}\",\"ts_sync\":{},\"uptime_ms\":{},\"fw_version\":\"{}\",",
            "\"mode\":\"{}\",\"synthetic\":false,",
            "\"kanal\":{},\"nilai_adc\":[{}],\"nilai_satuan\":\"LSB\",",
            "\"resistansi_kohm\":[{}],\"suhu_c\":null,\"kelembapan_rh\":null,",
            "\"catatan\":\"Daftar kanal tetap selama satu sesi.\"}}"
        ),
        SCHEMA_VERSION,
        penghitung.device_id,
        msg_id,
        ts_utc,
        ts_sync,
        uptime_ms,
        FW_VERSION,
        mode.as_str(),
        kanal,
        adc_str,
        kohm_str,
    )
}

pub fn susun_muatan_health(
    penghitung: &mut PenghitungPesan,
    ts_utc: &str,
    ts_sync: bool,
    uptime_ms: u64,
    mode: ModeOperasi,
    heap_bebas_byte: u32,
    rssi_dbm: i32,
    reconnect_count: u32,
    publish_gagal_count: u32,
    reset_reason: &str,
    slot_aktif: &str,
) -> String {
    let msg_id = penghitung.berikutnya();
    format!(
        concat!(
            "{{\"schema_version\":\"{}\",\"device_id\":\"{}\",\"msg_id\":\"{}\",",
            "\"ts\":\"{}\",\"ts_sync\":{},\"uptime_ms\":{},\"fw_version\":\"{}\",",
            "\"mode\":\"{}\",\"synthetic\":false,",
            "\"heap_bebas_byte\":{},\"rssi_dbm\":{},\"reconnect_count\":{},",
            "\"publish_gagal_count\":{},\"reset_reason\":\"{}\",\"slot_aktif\":\"{}\"}}"
        ),
        SCHEMA_VERSION,
        penghitung.device_id,
        msg_id,
        ts_utc,
        ts_sync,
        uptime_ms,
        FW_VERSION,
        mode.as_str(),
        heap_bebas_byte,
        rssi_dbm,
        reconnect_count,
        publish_gagal_count,
        reset_reason,
        slot_aktif,
    )
}

pub fn susun_muatan_alarm(
    penghitung: &mut PenghitungPesan,
    ts_utc: &str,
    ts_sync: bool,
    uptime_ms: u64,
    mode: ModeOperasi,
    jenis: &str,
    tingkat: &str,
    nilai_pemicu: f32,
    ambang: f32,
    pesan: &str,
) -> String {
    let msg_id = penghitung.berikutnya();
    format!(
        concat!(
            "{{\"schema_version\":\"{}\",\"device_id\":\"{}\",\"msg_id\":\"{}\",",
            "\"ts\":\"{}\",\"ts_sync\":{},\"uptime_ms\":{},\"fw_version\":\"{}\",",
            "\"mode\":\"{}\",\"synthetic\":false,",
            "\"jenis\":\"{}\",\"tingkat\":\"{}\",\"nilai_pemicu\":{:.3},",
            "\"ambang\":{:.3},\"pesan\":\"{}\"}}"
        ),
        SCHEMA_VERSION,
        penghitung.device_id,
        msg_id,
        ts_utc,
        ts_sync,
        uptime_ms,
        FW_VERSION,
        mode.as_str(),
        jenis,
        tingkat,
        nilai_pemicu,
        ambang,
        pesan,
    )
}

pub fn susun_muatan_state_online(
    penghitung: &mut PenghitungPesan,
    ts_utc: &str,
    ts_sync: bool,
    uptime_ms: u64,
    mode: ModeOperasi,
    status: &str,
    alasan: &str,
    slot_aktif: &str,
) -> String {
    let msg_id = penghitung.berikutnya();
    format!(
        concat!(
            "{{\"schema_version\":\"{}\",\"device_id\":\"{}\",\"msg_id\":\"{}\",",
            "\"ts\":\"{}\",\"ts_sync\":{},\"uptime_ms\":{},\"fw_version\":\"{}\",",
            "\"mode\":\"{}\",\"synthetic\":false,",
            "\"status\":\"{}\",\"alasan\":\"{}\",\"slot_aktif\":\"{}\"}}"
        ),
        SCHEMA_VERSION,
        penghitung.device_id,
        msg_id,
        ts_utc,
        ts_sync,
        uptime_ms,
        FW_VERSION,
        mode.as_str(),
        status,
        alasan,
        slot_aktif,
    )
}

pub fn susun_muatan_ota_status(
    penghitung: &mut PenghitungPesan,
    ts_utc: &str,
    ts_sync: bool,
    uptime_ms: u64,
    mode: ModeOperasi,
    s: &OtaStatusPayload,
) -> String {
    let msg_id = penghitung.berikutnya();
    let alasan_json = match &s.alasan {
        Some(a) => format!("\"{}\"", a),
        None => "null".to_string(),
    };
    format!(
        concat!(
            "{{\"schema_version\":\"{}\",\"device_id\":\"{}\",\"msg_id\":\"{}\",",
            "\"ts\":\"{}\",\"ts_sync\":{},\"uptime_ms\":{},\"fw_version\":\"{}\",",
            "\"mode\":\"{}\",\"synthetic\":false,\"campaign_id\":\"{}\",",
            "\"state\":\"{}\",\"state_sebelumnya\":\"{}\",\"alasan\":{},",
            "\"chunk_diterima\":{},\"chunk_total\":{},",
            "\"fw_version_berjalan\":\"{}\",\"fw_version_sasaran\":\"{}\",",
            "\"slot_aktif\":\"{}\",\"slot_sasaran\":\"{}\"}}"
        ),
        SCHEMA_VERSION,
        penghitung.device_id,
        msg_id,
        ts_utc,
        ts_sync,
        uptime_ms,
        FW_VERSION,
        mode.as_str(),
        s.campaign_id,
        s.state.as_str(),
        s.state_sebelumnya.as_str(),
        alasan_json,
        s.chunk_diterima,
        s.chunk_total,
        s.fw_version_berjalan,
        s.fw_version_sasaran,
        s.slot_aktif,
        s.slot_sasaran,
    )
}

pub fn susun_muatan_ota_ack(
    penghitung: &mut PenghitungPesan,
    ts_utc: &str,
    ts_sync: bool,
    uptime_ms: u64,
    mode: ModeOperasi,
    campaign_id: &str,
    seq: usize,
    diterima: bool,
    chunk_hash_cocok: bool,
) -> String {
    let msg_id = penghitung.berikutnya();
    format!(
        concat!(
            "{{\"schema_version\":\"{}\",\"device_id\":\"{}\",\"msg_id\":\"{}\",",
            "\"ts\":\"{}\",\"ts_sync\":{},\"uptime_ms\":{},\"fw_version\":\"{}\",",
            "\"mode\":\"{}\",\"synthetic\":false,\"campaign_id\":\"{}\",",
            "\"seq\":{},\"diterima\":{},\"chunk_hash_cocok\":{}}}"
        ),
        SCHEMA_VERSION,
        penghitung.device_id,
        msg_id,
        ts_utc,
        ts_sync,
        uptime_ms,
        FW_VERSION,
        mode.as_str(),
        campaign_id,
        seq,
        diterima,
        chunk_hash_cocok,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uji_pembatas_laju_dan_semua_muatan_p3() {
        let mut pl = PembatasLaju::baru(100);
        assert!(pl.boleh_terbit(0));
        assert!(!pl.boleh_terbit(50));
        assert!(pl.boleh_terbit(100));

        let mut p = PenghitungPesan::baru("d3-5a-b01");
        let j = susun_muatan_inferensi_p3(
            &mut p, "2026-12-22T10:30:00Z", true, 1500, ModeOperasi::Replay,
            "CO", 125.5, 3.25, 420, "D3:ethylene_CO:j0001",
        );
        assert!(j.contains("\"tugas\":\"regresi\""));
        assert!(j.contains("\"synthetic\":false"));
        assert!(j.contains("\"gas_companion_ppm\":125.500"));
        assert!(j.contains("\"ethylene_ppm\":3.250"));
        assert!(j.contains("\"CO\":125.500"));
        assert!(j.contains("\"etilena\":3.250"));
        assert!(j.contains("\"latensi_inferensi_us\":420"));

        let h = susun_muatan_health(
            &mut p, "2026-12-22T10:30:01Z", true, 1600, ModeOperasi::Live,
            180000, -58, 0, 0, "power_on", "A",
        );
        assert!(h.contains("\"heap_bebas_byte\":180000"));

        let a = susun_muatan_alarm(
            &mut p, "2026-12-22T10:30:02Z", false, 1700, ModeOperasi::Live,
            "konsentrasi_tinggi", "peringatan", 320.0, 300.0, "CO melebihi ambang",
        );
        assert!(a.contains("\"ts_sync\":false"));
        assert!(a.contains("\"tingkat\":\"peringatan\""));

        let mut ps = PenghitungPesan::dengan_sesi("g00-b01", "a1b2c3d4");
        assert_eq!(ps.berikutnya(), "g00-b01-a1b2c3d4-000001");

        let ack = susun_muatan_ota_ack(
            &mut p, "2026-12-22T10:30:03Z", true, 1800, ModeOperasi::Live,
            "ota-01", 3, true, true,
        );
        assert!(ack.contains("\"chunk_hash_cocok\":true"));
    }
}
