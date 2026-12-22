//! Modul klien OTA: mesin keadaan 10 status (Gambar 10.1), pemeriksaan manifes (Tabel B.1),
//! parser JSON & Base64 murni Rust, SHA-256 streaming (FIPS 180-4), penulisan potongan idempoten
//! ke slot flash pasif (B.2), 3 uji mandiri (B.4), dan rollback ESP-IDF.

use crate::akuisisi::baca_adc_live_terkendali;
use crate::inferensi::inferensi;
use crate::vektor_acuan::{KELUARAN_ACUAN_INT8, VEKTOR_UJI};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OtaState {
    Idle,
    Offered,
    Downloading,
    Verifying,
    ReadyToBoot,
    Rebooting,
    SelfTest,
    Confirmed,
    Failed,
    RolledBack,
}

impl OtaState {
    pub fn as_str(&self) -> &'static str {
        match self {
            OtaState::Idle => "IDLE",
            OtaState::Offered => "OFFERED",
            OtaState::Downloading => "DOWNLOADING",
            OtaState::Verifying => "VERIFYING",
            OtaState::ReadyToBoot => "READY_TO_BOOT",
            OtaState::Rebooting => "REBOOTING",
            OtaState::SelfTest => "SELF_TEST",
            OtaState::Confirmed => "CONFIRMED",
            OtaState::Failed => "FAILED",
            OtaState::RolledBack => "ROLLED_BACK",
        }
    }
}

#[derive(Debug, Clone)]
pub struct ManifesOta {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub fw_version: String,
    pub fw_version_code: u32,
    pub fw_sha256: String,
    pub fw_size_byte: usize,
    pub chunk_size_byte: usize,
    pub chunk_count: usize,
    pub min_fw_version_code: u32,
    pub allow_downgrade: bool,
    pub timeout_unduh_s: u64,
    pub timeout_self_test_s: u64,
}

#[derive(Debug, Clone)]
pub struct PotonganOta {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub seq: usize,
    pub total: usize,
    pub data_b64: String,
    pub chunk_sha256: String,
}

#[derive(Debug, Clone)]
pub struct OtaStatusPayload {
    pub campaign_id: String,
    pub state: OtaState,
    pub state_sebelumnya: OtaState,
    pub alasan: Option<String>,
    pub chunk_diterima: usize,
    pub chunk_total: usize,
    pub fw_version_berjalan: String,
    pub fw_version_sasaran: String,
    pub slot_aktif: String,
    pub slot_sasaran: String,
}

/// Ekstraktor nilai JSON ringan (tanpa dependensi eksternal) untuk muatan datar ota/offer & ota/chunk.
fn json_cari_nilai<'a>(json: &'a str, kunci: &str) -> Option<&'a str> {
    let pola = format!("\"{}\"", kunci);
    let mut pos = 0;
    while let Some(idx) = json[pos..].find(&pola) {
        let setelah_kunci = pos + idx + pola.len();
        let sisa = json[setelah_kunci..].trim_start();
        if let Some(setelah_titik2) = sisa.strip_prefix(':') {
            return Some(setelah_titik2.trim_start());
        }
        pos = setelah_kunci;
    }
    None
}

fn json_string(json: &str, kunci: &str) -> Option<String> {
    let v = json_cari_nilai(json, kunci)?;
    let isi = v.strip_prefix('"')?;
    let mut out = String::new();
    let mut esc = false;
    for ch in isi.chars() {
        if esc {
            out.push(ch);
            esc = false;
        } else if ch == '\\' {
            esc = true;
        } else if ch == '"' {
            return Some(out);
        } else {
            out.push(ch);
        }
    }
    None
}

fn json_u64(json: &str, kunci: &str) -> Option<u64> {
    let v = json_cari_nilai(json, kunci)?;
    let token: String = v.chars().take_while(|c| c.is_ascii_digit()).collect();
    if token.is_empty() {
        return None;
    }
    token.parse::<u64>().ok()
}

fn json_bool(json: &str, kunci: &str) -> Option<bool> {
    let v = json_cari_nilai(json, kunci)?;
    if v.starts_with("true") {
        Some(true)
    } else if v.starts_with("false") {
        Some(false)
    } else {
        None
    }
}

impl ManifesOta {
    /// Mengurai JSON manifes pada topik `ota/offer` (Lampiran B.1).
    pub fn dari_json(json: &str) -> Option<Self> {
        Some(Self {
            schema_version: json_string(json, "schema_version")?,
            campaign_id: json_string(json, "campaign_id")?,
            device_id: json_string(json, "device_id")?,
            fw_version: json_string(json, "fw_version")?,
            fw_version_code: json_u64(json, "fw_version_code")? as u32,
            fw_sha256: json_string(json, "fw_sha256")?.to_ascii_lowercase(),
            fw_size_byte: json_u64(json, "fw_size_byte")? as usize,
            chunk_size_byte: json_u64(json, "chunk_size_byte")? as usize,
            chunk_count: json_u64(json, "chunk_count")? as usize,
            min_fw_version_code: json_u64(json, "min_fw_version_code").unwrap_or(0) as u32,
            allow_downgrade: json_bool(json, "allow_downgrade").unwrap_or(false),
            timeout_unduh_s: json_u64(json, "timeout_unduh_s").unwrap_or(180),
            timeout_self_test_s: json_u64(json, "timeout_self_test_s").unwrap_or(45),
        })
    }
}

impl PotonganOta {
    /// Mengurai JSON potongan pada topik `ota/chunk` (Lampiran B.2).
    pub fn dari_json(json: &str) -> Option<Self> {
        Some(Self {
            schema_version: json_string(json, "schema_version")?,
            campaign_id: json_string(json, "campaign_id")?,
            device_id: json_string(json, "device_id")?,
            seq: json_u64(json, "seq")? as usize,
            total: json_u64(json, "total")? as usize,
            data_b64: json_string(json, "data")?,
            chunk_sha256: json_string(json, "chunk_sha256")?.to_ascii_lowercase(),
        })
    }
}

/// Decoder Base64 standar (RFC 4648) murni Rust tanpa crate eksternal.
pub fn decode_base64(input: &str) -> Option<Vec<u8>> {
    fn val(b: u8) -> Option<u8> {
        match b {
            b'A'..=b'Z' => Some(b - b'A'),
            b'a'..=b'z' => Some(b - b'a' + 26),
            b'0'..=b'9' => Some(b - b'0' + 52),
            b'+' => Some(62),
            b'/' => Some(63),
            _ => None,
        }
    }
    let clean: Vec<u8> = input
        .bytes()
        .filter(|b| !b.is_ascii_whitespace())
        .collect();
    if clean.len() % 4 != 0 {
        return None;
    }
    let mut out = Vec::with_capacity((clean.len() / 4) * 3);
    for quad in clean.chunks_exact(4) {
        let a = val(quad[0])?;
        let b = val(quad[1])?;
        out.push((a << 2) | (b >> 4));
        if quad[2] != b'=' {
            let c = val(quad[2])?;
            out.push((b << 4) | (c >> 2));
            if quad[3] != b'=' {
                let d = val(quad[3])?;
                out.push((c << 6) | d);
            }
        }
    }
    Some(out)
}

/// Abstraksi penyimpanan slot pasif agar logika OTA teruji identik di host maupun flash ESP32-S3.
pub trait PenyimpananSlot {
    fn kapasitas_slot_byte(&self) -> usize;
    fn hapus_slot_pasif(&mut self, ukuran_byte: usize) -> Result<(), &'static str>;
    fn tulis_pada_offset(&mut self, offset: usize, data: &[u8]) -> Result<(), &'static str>;
    fn sha256_slot(&self, ukuran_byte: usize) -> Result<String, &'static str>;
    fn tandai_siap_boot(&mut self) -> Result<(), &'static str>;
    fn konfirmasi_slot_baru(&mut self) -> Result<(), &'static str>;
    fn pulihkan_slot_lama(&mut self) -> Result<(), &'static str>;
}

/// Implementasi slot memori RAM untuk pengujian deterministik di host (`cargo test`).
pub struct SlotMemoriSimulasi {
    pub kapasitas: usize,
    pub buffer_pasif: Vec<u8>,
    pub slot_aktif: String,
    pub slot_sasaran: String,
    pub ditandai_boot: bool,
    pub dikonfirmasi: bool,
}

impl SlotMemoriSimulasi {
    pub fn baru(kapasitas: usize) -> Self {
        Self {
            kapasitas,
            buffer_pasif: Vec::new(),
            slot_aktif: "A".to_string(),
            slot_sasaran: "B".to_string(),
            ditandai_boot: false,
            dikonfirmasi: false,
        }
    }
}

impl PenyimpananSlot for SlotMemoriSimulasi {
    fn kapasitas_slot_byte(&self) -> usize {
        self.kapasitas
    }

    fn hapus_slot_pasif(&mut self, ukuran_byte: usize) -> Result<(), &'static str> {
        self.buffer_pasif = vec![0xFF; ukuran_byte];
        self.ditandai_boot = false;
        self.dikonfirmasi = false;
        Ok(())
    }

    fn tulis_pada_offset(&mut self, offset: usize, data: &[u8]) -> Result<(), &'static str> {
        if offset + data.len() > self.buffer_pasif.len() {
            return Err("offset_melebihi_slot");
        }
        self.buffer_pasif[offset..offset + data.len()].copy_from_slice(data);
        Ok(())
    }

    fn sha256_slot(&self, ukuran_byte: usize) -> Result<String, &'static str> {
        let len = ukuran_byte.min(self.buffer_pasif.len());
        Ok(sha256_hex(&self.buffer_pasif[..len]))
    }

    fn tandai_siap_boot(&mut self) -> Result<(), &'static str> {
        self.ditandai_boot = true;
        Ok(())
    }

    fn konfirmasi_slot_baru(&mut self) -> Result<(), &'static str> {
        self.dikonfirmasi = true;
        std::mem::swap(&mut self.slot_aktif, &mut self.slot_sasaran);
        Ok(())
    }

    fn pulihkan_slot_lama(&mut self) -> Result<(), &'static str> {
        self.ditandai_boot = false;
        self.dikonfirmasi = false;
        Ok(())
    }
}

#[cfg(feature = "espidf")]
pub mod esp_ota_slot {
    //! Implementasi nyata partisi flash OTA dual-slot A/B pada ESP32-S3 via API C ESP-IDF.
    //! Menggunakan `esp_partition_erase_range` + `esp_partition_write` pada offset `seq * chunk_size_byte`
    //! agar penulisan 100% idempoten (T-OTA-07), diikuti verifikasi SHA-256 streaming sebelum boot.
    use super::{PenyimpananSlot, Sha256Hasher};
    use esp_idf_svc::nvs::{EspDefaultNvsPartition, EspNvs, NvsDefault};
    use esp_idf_svc::sys;

    const NVS_NAMESPACE_OTA: &str = "iot5_ota";

    #[derive(Debug, Clone, Default)]
    pub struct KonteksOtaNvs {
        pub pending: u8, // 0=idle, 1=menunggu SELF_TEST di slot baru, 2=ROLLED_BACK T-OTA-04 sudah terbit
        pub campaign_id: String,
        pub fw_sasaran: String,
        pub slot_sasaran: String,
        pub chunk_total: u32,
    }

    pub fn simpan_konteks_ota_nvs(nvs: &EspDefaultNvsPartition, ctx: &KonteksOtaNvs) {
        if let Ok(mut store) = EspNvs::<NvsDefault>::new(nvs.clone(), NVS_NAMESPACE_OTA, true) {
            let _ = store.set_u8("pending", ctx.pending);
            let _ = store.set_str("camp_id", &ctx.campaign_id);
            let _ = store.set_str("target_fw", &ctx.fw_sasaran);
            let _ = store.set_str("target_slot", &ctx.slot_sasaran);
            let _ = store.set_u32("chunks", ctx.chunk_total);
            println!(
                "[ota-nvs] Simpan konteks: pending={} camp={} fw={} slot={} chunks={}",
                ctx.pending, ctx.campaign_id, ctx.fw_sasaran, ctx.slot_sasaran, ctx.chunk_total
            );
        } else {
            println!("[ota-nvs] GAGAL membuka namespace {}", NVS_NAMESPACE_OTA);
        }
    }

    pub fn baca_konteks_ota_nvs(nvs: &EspDefaultNvsPartition) -> KonteksOtaNvs {
        let mut ctx = KonteksOtaNvs::default();
        if let Ok(store) = EspNvs::<NvsDefault>::new(nvs.clone(), NVS_NAMESPACE_OTA, true) {
            let mut buf = [0u8; 64];
            if let Ok(Some(v)) = store.get_u8("pending") {
                ctx.pending = v;
            }
            if let Ok(Some(s)) = store.get_str("camp_id", &mut buf) {
                ctx.campaign_id = s.to_string();
            }
            if let Ok(Some(s)) = store.get_str("target_fw", &mut buf) {
                ctx.fw_sasaran = s.to_string();
            }
            if let Ok(Some(s)) = store.get_str("target_slot", &mut buf) {
                ctx.slot_sasaran = s.to_string();
            }
            if let Ok(Some(v)) = store.get_u32("chunks") {
                ctx.chunk_total = v;
            }
        }
        ctx
    }

    pub fn set_pending_ota_nvs(nvs: &EspDefaultNvsPartition, nilai: u8) {
        if let Ok(mut store) = EspNvs::<NvsDefault>::new(nvs.clone(), NVS_NAMESPACE_OTA, true) {
            let _ = store.set_u8("pending", nilai);
        }
    }

    #[derive(Debug, Clone, Copy, PartialEq, Eq)]
    pub enum StatusBootOta {
        Normal,
        PendingVerify,
        PulihDariRollback,
    }

    pub struct SlotEspIdfOta {
        partisi_pasif: *const sys::esp_partition_t,
        kapasitas: usize,
        sektor_terhapus: Vec<bool>,
        pub slot_aktif: &'static str,
        pub slot_sasaran: &'static str,
    }

    // SAFETY: pointer esp_partition_t dari ESP-IDF bersifat statis & read-only sepanjang umur firmware.
    unsafe impl Send for SlotEspIdfOta {}

    impl SlotEspIdfOta {
        pub fn baru() -> Result<Self, &'static str> {
            let aktif = unsafe { sys::esp_ota_get_running_partition() };
            let pasif = unsafe { sys::esp_ota_get_next_update_partition(std::ptr::null()) };
            if aktif.is_null() || pasif.is_null() {
                return Err("partisi_ota_tidak_ditemukan");
            }
            let (slot_aktif, slot_sasaran) = unsafe {
                if (*aktif).subtype == sys::esp_partition_subtype_t_ESP_PARTITION_SUBTYPE_APP_OTA_0 {
                    ("A", "B")
                } else {
                    ("B", "A")
                }
            };
            let kapasitas = unsafe { (*pasif).size as usize };
            Ok(Self {
                partisi_pasif: pasif,
                kapasitas,
                sektor_terhapus: Vec::new(),
                slot_aktif,
                slot_sasaran,
            })
        }
    }

    impl PenyimpananSlot for SlotEspIdfOta {
        fn kapasitas_slot_byte(&self) -> usize {
            self.kapasitas
        }

        fn hapus_slot_pasif(&mut self, ukuran_byte: usize) -> Result<(), &'static str> {
            if ukuran_byte > self.kapasitas {
                return Err("ukuran_melebihi_slot");
            }
            // Lazy sector-by-sector erase (4 KB): menandai peta sektor tanpa memblokir 16 detik
            // saat ota/offer masuk, sehingga potongan awal (seq 0..166) tidak pernah terlewat!
            let jumlah_sektor = (ukuran_byte + 4095) / 4096;
            self.sektor_terhapus = vec![false; jumlah_sektor];
            Ok(())
        }

        fn tulis_pada_offset(&mut self, offset: usize, data: &[u8]) -> Result<(), &'static str> {
            if offset + data.len() > self.kapasitas {
                return Err("offset_melebihi_slot");
            }
            if data.is_empty() {
                return Ok(());
            }
            let sektor_awal = offset / 4096;
            let sektor_akhir = (offset + data.len() - 1) / 4096;
            if sektor_akhir >= self.sektor_terhapus.len() {
                self.sektor_terhapus.resize(sektor_akhir + 1, false);
            }
            for s in sektor_awal..=sektor_akhir {
                if !self.sektor_terhapus[s] {
                    let err = unsafe {
                        sys::esp_partition_erase_range(self.partisi_pasif, s * 4096, 4096)
                    };
                    if err != sys::ESP_OK {
                        return Err("hapus_flash_gagal");
                    }
                    self.sektor_terhapus[s] = true;
                }
            }
            let err = unsafe {
                sys::esp_partition_write(
                    self.partisi_pasif,
                    offset,
                    data.as_ptr() as *const core::ffi::c_void,
                    data.len(),
                )
            };
            if err != sys::ESP_OK {
                return Err("tulis_flash_gagal");
            }
            Ok(())
        }

        fn sha256_slot(&self, ukuran_byte: usize) -> Result<String, &'static str> {
            if ukuran_byte > self.kapasitas {
                return Err("ukuran_melebihi_slot");
            }
            let mut hasher = Sha256Hasher::baru();
            let mut buf = [0u8; 4096];
            let mut offset = 0usize;
            while offset < ukuran_byte {
                let len = (ukuran_byte - offset).min(buf.len());
                let err = unsafe {
                    sys::esp_partition_read(
                        self.partisi_pasif,
                        offset,
                        buf.as_mut_ptr() as *mut core::ffi::c_void,
                        len,
                    )
                };
                if err != sys::ESP_OK {
                    return Err("baca_flash_gagal");
                }
                hasher.update(&buf[..len]);
                offset += len;
            }
            Ok(hasher.selesai_hex())
        }

        fn tandai_siap_boot(&mut self) -> Result<(), &'static str> {
            let err = unsafe { sys::esp_ota_set_boot_partition(self.partisi_pasif) };
            if err != sys::ESP_OK {
                return Err("set_boot_partition_gagal");
            }
            Ok(())
        }

        fn konfirmasi_slot_baru(&mut self) -> Result<(), &'static str> {
            tandai_app_valid().map_err(|_| "mark_app_valid_gagal")
        }

        fn pulihkan_slot_lama(&mut self) -> Result<(), &'static str> {
            // Pemulihan aktual dipanggil setelah status ROLLED_BACK sempat diterbitkan ke broker
            Ok(())
        }
    }

    pub fn cek_status_boot_ota() -> StatusBootOta {
        unsafe {
            let aktif = sys::esp_ota_get_running_partition();
            if !aktif.is_null() {
                let mut state: sys::esp_ota_img_states_t = 0;
                let rc = sys::esp_ota_get_state_partition(aktif, &mut state);
                println!("[ota-boot] esp_ota_get_state_partition rc={} state={}", rc, state);
                if rc == sys::ESP_OK
                    && (state == sys::esp_ota_img_states_t_ESP_OTA_IMG_PENDING_VERIFY
                        || state == sys::esp_ota_img_states_t_ESP_OTA_IMG_NEW)
                {
                    return StatusBootOta::PendingVerify;
                }
            }
            let invalid = sys::esp_ota_get_last_invalid_partition();
            if !invalid.is_null() {
                return StatusBootOta::PulihDariRollback;
            }
            StatusBootOta::Normal
        }
    }

    pub fn tandai_app_valid() -> Result<(), sys::EspError> {
        sys::esp!(unsafe { sys::esp_ota_mark_app_valid_cancel_rollback() })
    }

    pub fn picu_rollback_dan_reboot() -> ! {
        unsafe {
            let rc = sys::esp_ota_mark_app_invalid_rollback_and_reboot();
            println!(
                "[ota-rollback] esp_ota_mark_app_invalid_rollback_and_reboot rc={}, fallback set_boot_partition",
                rc
            );
            let lama = sys::esp_ota_get_next_update_partition(std::ptr::null());
            if !lama.is_null() {
                let _ = sys::esp_ota_set_boot_partition(lama);
            }
            sys::esp_restart();
        }
    }

    pub fn reboot_sekarang() -> ! {
        unsafe { sys::esp_restart() }
    }
}

pub struct KlienOta<S: PenyimpananSlot> {
    pub device_id: String,
    pub fw_version_berjalan: String,
    pub fw_version_code_berjalan: u32,
    pub slot_aktif: String,
    pub slot_sasaran: String,
    pub state: OtaState,
    pub manifes_aktif: Option<ManifesOta>,
    pub bitmap_potongan: Vec<bool>,
    pub mulai_unduh_ms: u64,
    pub mulai_self_test_ms: u64,
    pub penyimpanan: S,
    pub log_status: Vec<OtaStatusPayload>,
    indeks_terkirim: usize,
}

impl<S: PenyimpananSlot> KlienOta<S> {
    pub fn baru(
        device_id: &str,
        fw_version: &str,
        fw_version_code: u32,
        penyimpanan: S,
    ) -> Self {
        Self::dengan_slot(device_id, fw_version, fw_version_code, "A", "B", penyimpanan)
    }

    pub fn dengan_slot(
        device_id: &str,
        fw_version: &str,
        fw_version_code: u32,
        slot_aktif: &str,
        slot_sasaran: &str,
        penyimpanan: S,
    ) -> Self {
        Self {
            device_id: device_id.to_string(),
            fw_version_berjalan: fw_version.to_string(),
            fw_version_code_berjalan: fw_version_code,
            slot_aktif: slot_aktif.to_string(),
            slot_sasaran: slot_sasaran.to_string(),
            state: OtaState::Idle,
            manifes_aktif: None,
            bitmap_potongan: Vec::new(),
            mulai_unduh_ms: 0,
            mulai_self_test_ms: 0,
            penyimpanan,
            log_status: Vec::new(),
            indeks_terkirim: 0,
        }
    }

    /// Mengambil transisi status baru yang belum diterbitkan ke broker MQTT (`ota/status`).
    pub fn ambil_log_baru(&mut self) -> Vec<OtaStatusPayload> {
        if self.indeks_terkirim >= self.log_status.len() {
            return Vec::new();
        }
        let baru = self.log_status[self.indeks_terkirim..].to_vec();
        self.indeks_terkirim = self.log_status.len();
        baru
    }

    pub fn catat_transisi_eksternal(&mut self, ke: OtaState, alasan: Option<&str>) {
        let _ = self.transisi(ke, alasan);
    }

    pub fn reset_waktu_mulai_unduh(&mut self, sekarang_ms: u64) {
        self.mulai_unduh_ms = sekarang_ms;
    }

    pub fn catat_aktivitas_unduh(&mut self, sekarang_ms: u64) {
        self.mulai_unduh_ms = sekarang_ms;
    }

    pub fn campaign_id_aktif(&self) -> Option<&str> {
        self.manifes_aktif.as_ref().map(|m| m.campaign_id.as_str())
    }

    pub fn ringkasan_kampanye_aktif(&self) -> Option<(String, String, usize)> {
        self.manifes_aktif
            .as_ref()
            .map(|m| (m.campaign_id.clone(), m.fw_version.clone(), m.chunk_count))
    }

    /// Menjalankan 3 pemeriksaan uji mandiri (ADC, inferensi vektor acuan, jaringan).
    pub fn uji_mandiri_perangkat(
        &self,
        adc_uji: Option<[i32; 4]>,
        jaringan_terhubung: bool,
    ) -> bool {
        let cek_adc = baca_adc_live_terkendali(adc_uji).is_ok();
        let y = inferensi(&VEKTOR_UJI[0]);
        let cek_inf = (y[0] - KELUARAN_ACUAN_INT8[0][0]).abs() <= 1e-2
            && (y[1] - KELUARAN_ACUAN_INT8[0][1]).abs() <= 1e-2;
        cek_adc && cek_inf && jaringan_terhubung
    }

    /// Mencatat transisi status pasca-reboot (`REBOOTING -> SELF_TEST -> CONFIRMED/ROLLED_BACK`)
    /// ke antrean `ota/status` tanpa mengubah `self.state` dari `Idle`.
    pub fn catat_status_pasca_reboot(
        &mut self,
        campaign_id: &str,
        fw_sasaran: &str,
        chunk_total: usize,
        dari: OtaState,
        ke: OtaState,
        alasan: Option<&str>,
    ) {
        self.log_status.push(OtaStatusPayload {
            campaign_id: campaign_id.to_string(),
            state: ke,
            state_sebelumnya: dari,
            alasan: alasan.map(|s| s.to_string()),
            chunk_diterima: chunk_total,
            chunk_total,
            fw_version_berjalan: self.fw_version_berjalan.clone(),
            fw_version_sasaran: fw_sasaran.to_string(),
            slot_aktif: self.slot_aktif.clone(),
            slot_sasaran: self.slot_sasaran.clone(),
        });
    }

    fn transisi(&mut self, ke: OtaState, alasan: Option<&str>) -> OtaStatusPayload {
        let dari = self.state;
        self.state = ke;
        let (camp_id, target_ver, total) = match &self.manifes_aktif {
            Some(m) => (m.campaign_id.clone(), m.fw_version.clone(), m.chunk_count),
            None => ("none".to_string(), self.fw_version_berjalan.clone(), 0),
        };
        let diterima = self.bitmap_potongan.iter().filter(|&&b| b).count();
        let payload = OtaStatusPayload {
            campaign_id: camp_id,
            state: ke,
            state_sebelumnya: dari,
            alasan: alasan.map(|s| s.to_string()),
            chunk_diterima: diterima,
            chunk_total: total,
            fw_version_berjalan: self.fw_version_berjalan.clone(),
            fw_version_sasaran: target_ver,
            slot_aktif: self.slot_aktif.clone(),
            slot_sasaran: self.slot_sasaran.clone(),
        };
        self.log_status.push(payload.clone());
        payload
    }

    pub fn terima_manifes(&mut self, manifes: ManifesOta, sekarang_ms: u64) -> OtaState {
        self.manifes_aktif = Some(manifes.clone());
        self.transisi(OtaState::Offered, None);

        if manifes.schema_version != "1.0"
            || manifes.device_id != self.device_id
            || manifes.chunk_size_byte == 0
            || manifes.chunk_count == 0
            || manifes.fw_sha256.len() != 64
        {
            self.transisi(OtaState::Failed, Some("manifes_tidak_sah"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return OtaState::Failed;
        }

        if self.fw_version_code_berjalan < manifes.min_fw_version_code {
            self.transisi(OtaState::Failed, Some("manifes_tidak_sah"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return OtaState::Failed;
        }

        if manifes.fw_version_code <= self.fw_version_code_berjalan && !manifes.allow_downgrade {
            self.transisi(OtaState::Failed, Some("versi_turun"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return OtaState::Failed;
        }

        if manifes.fw_size_byte > self.penyimpanan.kapasitas_slot_byte() {
            self.transisi(OtaState::Failed, Some("ukuran_melebihi_slot"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return OtaState::Failed;
        }

        if self.penyimpanan.hapus_slot_pasif(manifes.fw_size_byte).is_err() {
            self.transisi(OtaState::Failed, Some("tulis_flash_gagal"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return OtaState::Failed;
        }

        self.bitmap_potongan = vec![false; manifes.chunk_count];
        self.mulai_unduh_ms = sekarang_ms;
        self.transisi(OtaState::Downloading, None);
        OtaState::Downloading
    }

    /// Menulis potongan secara idempoten pada offset `seq * chunk_size_byte` (Lampiran B.2).
    pub fn terima_potongan(
        &mut self,
        campaign_id: &str,
        seq: usize,
        data: &[u8],
        chunk_sha256: &str,
    ) -> (bool, bool) {
        if self.state != OtaState::Downloading {
            return (false, false);
        }
        let manifes = match &self.manifes_aktif {
            Some(m) if m.campaign_id == campaign_id => m.clone(),
            _ => return (false, false),
        };
        if seq >= manifes.chunk_count {
            return (false, false);
        }
        if sha256_hex(data) != chunk_sha256 {
            return (false, false);
        }
        // Idempoten: jika potongan `seq` sudah diterima sebelumnya dengan hash cocok,
        // lewati penulisan ulang ke NOR flash (tetap kembalikan diterima=true, cocok=true).
        if !self.bitmap_potongan[seq] {
            let offset = seq * manifes.chunk_size_byte;
            if self.penyimpanan.tulis_pada_offset(offset, data).is_err() {
                self.transisi(OtaState::Failed, Some("tulis_flash_gagal"));
                self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
                return (false, true);
            }
            self.bitmap_potongan[seq] = true;
            let diterima_unik = self.bitmap_potongan.iter().filter(|&&b| b).count();
            // Laporkan progres unduhan ke dasbor 5C tiap 50 potongan agar progress bar bergerak live
            if diterima_unik < manifes.chunk_count && diterima_unik % 50 == 0 {
                self.transisi(OtaState::Downloading, None);
            }
        }

        if self.bitmap_potongan.iter().all(|&b| b) {
            self.selesaikan_unduhan();
        }
        (true, true)
    }

    pub fn periksa_timeout_unduh(&mut self, sekarang_ms: u64) {
        if self.state != OtaState::Downloading {
            return;
        }
        if let Some(m) = &self.manifes_aktif {
            if sekarang_ms.saturating_sub(self.mulai_unduh_ms) >= m.timeout_unduh_s * 1000 {
                self.transisi(OtaState::Failed, Some("unduh_tidak_lengkap"));
                self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            }
        }
    }

    fn selesaikan_unduhan(&mut self) {
        let m = match &self.manifes_aktif {
            Some(x) => x.clone(),
            None => return,
        };
        self.transisi(OtaState::Verifying, None);
        let hash_aktual = match self.penyimpanan.sha256_slot(m.fw_size_byte) {
            Ok(h) => h,
            Err(_) => {
                self.transisi(OtaState::Failed, Some("tulis_flash_gagal"));
                self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
                return;
            }
        };
        if hash_aktual != m.fw_sha256 {
            self.transisi(OtaState::Failed, Some("hash_tidak_cocok"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return;
        }
        if self.penyimpanan.tandai_siap_boot().is_err() {
            self.transisi(OtaState::Failed, Some("tulis_flash_gagal"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return;
        }
        self.transisi(OtaState::ReadyToBoot, None);
        self.transisi(OtaState::Rebooting, None);
    }

    /// Menjalankan 3 pemeriksaan uji mandiri setelah boot dari slot baru (Lampiran B.4).
    pub fn jalankan_self_test(
        &mut self,
        sekarang_ms: u64,
        adc_uji: Option<[i32; 4]>,
        jaringan_terhubung: bool,
        simulasi_boot_watchdog_gagal: bool,
    ) -> OtaState {
        if self.state == OtaState::Rebooting || self.state == OtaState::Idle {
            self.mulai_self_test_ms = sekarang_ms;
            self.transisi(OtaState::SelfTest, None);
        }
        if self.state != OtaState::SelfTest {
            return self.state;
        }

        if simulasi_boot_watchdog_gagal {
            let _ = self.penyimpanan.pulihkan_slot_lama();
            self.transisi(OtaState::RolledBack, Some("boot_gagal_watchdog"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return OtaState::RolledBack;
        }

        if let Some(m) = &self.manifes_aktif {
            if sekarang_ms.saturating_sub(self.mulai_self_test_ms) >= m.timeout_self_test_s * 1000 {
                let _ = self.penyimpanan.pulihkan_slot_lama();
                self.transisi(OtaState::RolledBack, Some("self_test_timeout"));
                self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
                return OtaState::RolledBack;
            }
        }

        let ok = self.uji_mandiri_perangkat(adc_uji, jaringan_terhubung);
        if ok {
            let _ = self.penyimpanan.konfirmasi_slot_baru();
            if let Some(m) = &self.manifes_aktif {
                self.fw_version_berjalan = m.fw_version.clone();
                self.fw_version_code_berjalan = m.fw_version_code;
                std::mem::swap(&mut self.slot_aktif, &mut self.slot_sasaran);
            }
            self.transisi(OtaState::Confirmed, None);
            self.transisi(OtaState::Idle, Some("kampanye_selesai"));
            OtaState::Confirmed
        } else {
            let _ = self.penyimpanan.pulihkan_slot_lama();
            self.transisi(OtaState::RolledBack, Some("self_test_gagal"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            OtaState::RolledBack
        }
    }
}

/// SHA-256 streaming murni Rust sesuai FIPS 180-4 (hemat RAM untuk verifikasi flash 4 MB).
pub struct Sha256Hasher {
    h: [u32; 8],
    buf: [u8; 64],
    buf_len: usize,
    total_len: u64,
}

impl Sha256Hasher {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
        0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
        0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
        0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
        0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
        0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];

    pub fn baru() -> Self {
        Self {
            h: [
                0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c,
                0x1f83d9ab, 0x5be0cd19,
            ],
            buf: [0u8; 64],
            buf_len: 0,
            total_len: 0,
        }
    }

    fn kompres(&mut self, blok: &[u8; 64]) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                blok[4 * i],
                blok[4 * i + 1],
                blok[4 * i + 2],
                blok[4 * i + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = self.h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let temp1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(Self::K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let temp2 = s0.wrapping_add(maj);

            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(temp1);
            d = c;
            c = b;
            b = a;
            a = temp1.wrapping_add(temp2);
        }
        self.h[0] = self.h[0].wrapping_add(a);
        self.h[1] = self.h[1].wrapping_add(b);
        self.h[2] = self.h[2].wrapping_add(c);
        self.h[3] = self.h[3].wrapping_add(d);
        self.h[4] = self.h[4].wrapping_add(e);
        self.h[5] = self.h[5].wrapping_add(f);
        self.h[6] = self.h[6].wrapping_add(g);
        self.h[7] = self.h[7].wrapping_add(hh);
    }

    pub fn update(&mut self, data: &[u8]) {
        self.total_len += data.len() as u64;
        let mut i = 0;
        while i < data.len() {
            let ruang = 64 - self.buf_len;
            let salin = (data.len() - i).min(ruang);
            self.buf[self.buf_len..self.buf_len + salin].copy_from_slice(&data[i..i + salin]);
            self.buf_len += salin;
            i += salin;
            if self.buf_len == 64 {
                let blok = self.buf;
                self.kompres(&blok);
                self.buf_len = 0;
            }
        }
    }

    pub fn selesai_hex(mut self) -> String {
        let bit_len = self.total_len * 8;
        self.buf[self.buf_len] = 0x80;
        self.buf_len += 1;
        if self.buf_len > 56 {
            for b in &mut self.buf[self.buf_len..64] {
                *b = 0;
            }
            let blok = self.buf;
            self.kompres(&blok);
            self.buf_len = 0;
        }
        for b in &mut self.buf[self.buf_len..56] {
            *b = 0;
        }
        self.buf[56..64].copy_from_slice(&bit_len.to_be_bytes());
        let blok = self.buf;
        self.kompres(&blok);
        self.h.iter().map(|v| format!("{:08x}", v)).collect::<String>()
    }
}

pub fn sha256_hex(data: &[u8]) -> String {
    let mut h = Sha256Hasher::baru();
    h.update(data);
    h.selesai_hex()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn buat_biner_dan_manifes(ver: &str, code: u32, payload: &[u8]) -> (ManifesOta, Vec<u8>) {
        let m = ManifesOta {
            schema_version: "1.0".to_string(),
            campaign_id: "ota-test-01".to_string(),
            device_id: "d3-5a-b01".to_string(),
            fw_version: ver.to_string(),
            fw_version_code: code,
            fw_sha256: sha256_hex(payload),
            fw_size_byte: payload.len(),
            chunk_size_byte: 16,
            chunk_count: (payload.len() + 15) / 16,
            min_fw_version_code: 1,
            allow_downgrade: false,
            timeout_unduh_s: 30,
            timeout_self_test_s: 10,
        };
        (m, payload.to_vec())
    }

    #[test]
    fn uji_parser_json_base64_dan_sha256() {
        assert_eq!(decode_base64("SGVsbG8gRVNQMzk=").unwrap(), b"Hello ESP39");
        assert_eq!(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        let offer_json = r#"{
            "schema_version": "1.0",
            "campaign_id": "ota-d3-01",
            "device_id": "d3-5a-b01",
            "fw_version": "0.2.0",
            "fw_version_code": 2,
            "fw_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "fw_size_byte": 1024,
            "chunk_size_byte": 512,
            "chunk_count": 2,
            "min_fw_version_code": 1,
            "allow_downgrade": false,
            "timeout_unduh_s": 120,
            "timeout_self_test_s": 45
        }"#;
        let m = ManifesOta::dari_json(offer_json).expect("parse manifes");
        assert_eq!(m.fw_version, "0.2.0");
        assert_eq!(m.chunk_count, 2);
        assert!(!m.allow_downgrade);

        let chunk_json = r#"{"schema_version":"1.0","campaign_id":"ota-d3-01","device_id":"d3-5a-b01","seq":0,"total":2,"data":"SGVsbG8=","chunk_sha256":"185f8db32271fe25f561a6fc938b2e264306ec304eda518007d1764826381969"}"#;
        let c = PotonganOta::dari_json(chunk_json).expect("parse chunk");
        assert_eq!(c.seq, 0);
        assert_eq!(decode_base64(&c.data_b64).unwrap(), b"Hello");
    }

    #[test]
    fn uji_skenario_ota_01_sampai_07() {
        let payload = b"FIRMWARE_ESP32S3_V0_2_0_VALID___".to_vec();
        let (manifes, data) = buat_biner_dan_manifes("0.2.0", 2, &payload);
        let mut klien = KlienOta::baru("d3-5a-b01", "0.1.0", 1, SlotMemoriSimulasi::baru(4096));
        assert_eq!(klien.terima_manifes(manifes, 0), OtaState::Downloading);
        let h1 = sha256_hex(&data[16..32]);
        let h0 = sha256_hex(&data[0..16]);
        assert_eq!(klien.terima_potongan("ota-test-01", 1, &data[16..32], &h1), (true, true));
        assert_eq!(klien.terima_potongan("ota-test-01", 1, &data[16..32], &h1), (true, true));
        assert_eq!(klien.terima_potongan("ota-test-01", 0, &data[0..16], &h0), (true, true));
        assert_eq!(klien.state, OtaState::Rebooting);
        assert_eq!(
            klien.jalankan_self_test(1000, Some([1000, 1000, 1000, 1000]), true, false),
            OtaState::Confirmed
        );
        assert_eq!(klien.fw_version_berjalan, "0.2.0");
        assert_eq!(klien.slot_aktif, "B");
        assert!(!klien.ambil_log_baru().is_empty());

        // T-OTA-02: hash salah
        let (mut m_bad, _) = buat_biner_dan_manifes("0.3.0", 3, &payload);
        m_bad.fw_sha256 = "f".repeat(64);
        assert_eq!(klien.terima_manifes(m_bad, 0), OtaState::Downloading);
        klien.terima_potongan("ota-test-01", 0, &data[0..16], &h0);
        klien.terima_potongan("ota-test-01", 1, &data[16..32], &h1);
        assert_eq!(klien.fw_version_berjalan, "0.2.0");
        assert!(klien.log_status.iter().any(|s| s.alasan.as_deref() == Some("hash_tidak_cocok")));

        // T-OTA-03: timeout unduh
        let (m_to, _) = buat_biner_dan_manifes("0.3.0", 3, &payload);
        klien.terima_manifes(m_to, 0);
        klien.terima_potongan("ota-test-01", 0, &data[0..16], &h0);
        klien.periksa_timeout_unduh(31_000);
        assert_eq!(klien.state, OtaState::Idle);
        assert!(klien.log_status.iter().any(|s| s.alasan.as_deref() == Some("unduh_tidak_lengkap")));

        // T-OTA-04: gagal uji mandiri -> ROLLED_BACK
        let (m_st, _) = buat_biner_dan_manifes("0.3.0", 3, &payload);
        klien.terima_manifes(m_st, 0);
        klien.terima_potongan("ota-test-01", 0, &data[0..16], &h0);
        klien.terima_potongan("ota-test-01", 1, &data[16..32], &h1);
        assert_eq!(
            klien.jalankan_self_test(100, Some([1000, 1000, 1000, 1000]), false, false),
            OtaState::RolledBack
        );
        assert_eq!(klien.fw_version_berjalan, "0.2.0");

        // T-OTA-05: gagal boot watchdog -> ROLLED_BACK
        let (m_wd, _) = buat_biner_dan_manifes("0.3.0-failtest", 3, &payload);
        klien.terima_manifes(m_wd, 0);
        klien.terima_potongan("ota-test-01", 0, &data[0..16], &h0);
        klien.terima_potongan("ota-test-01", 1, &data[16..32], &h1);
        assert_eq!(
            klien.jalankan_self_test(100, Some([1000, 1000, 1000, 1000]), true, true),
            OtaState::RolledBack
        );
        assert_eq!(klien.fw_version_berjalan, "0.2.0");

        // T-OTA-06: penurunan versi ditolak di OFFERED
        let (m_down, _) = buat_biner_dan_manifes("0.1.0", 1, &payload);
        assert_eq!(klien.terima_manifes(m_down, 0), OtaState::Failed);
        assert!(klien.log_status.iter().any(|s| s.alasan.as_deref() == Some("versi_turun")));
    }

    #[test]
    fn uji_self_test_dan_pasca_reboot_nvs() {
        let mut klien = KlienOta::dengan_slot(
            "g00-b01",
            "1.4.0",
            170,
            "B",
            "A",
            SlotMemoriSimulasi::baru(4096),
        );
        assert!(klien.uji_mandiri_perangkat(Some([1000, 1000, 1000, 1000]), true));
        assert!(!klien.uji_mandiri_perangkat(None, true));
        assert!(!klien.uji_mandiri_perangkat(Some([1000, 1000, 1000, 1000]), false));

        klien.catat_status_pasca_reboot(
            "ota-nvs-01",
            "1.4.0",
            603,
            OtaState::Rebooting,
            OtaState::SelfTest,
            None,
        );
        klien.catat_status_pasca_reboot(
            "ota-nvs-01",
            "1.4.0",
            603,
            OtaState::SelfTest,
            OtaState::Confirmed,
            None,
        );
        assert_eq!(klien.state, OtaState::Idle);
        let logs = klien.ambil_log_baru();
        assert_eq!(logs.len(), 2);
        assert_eq!(logs[0].campaign_id, "ota-nvs-01");
        assert_eq!(logs[0].state, OtaState::SelfTest);
        assert_eq!(logs[1].state, OtaState::Confirmed);
        assert_eq!(logs[1].chunk_diterima, 603);
        assert_eq!(logs[1].chunk_total, 603);
    }
}
