//! Modul klien OTA: mesin keadaan 10 status (Gambar 10.1), pemeriksaan manifes (Tabel B.1),
//! penulisan potongan idempoten ke slot pasif (B.2), 3 uji mandiri (B.4), dan rollback.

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

/// Abstraksi penyimpanan slot pasif agar logika OTA teruji di host maupun ESP-IDF.
pub trait PenyimpananSlot {
    fn kapasitas_slot_byte(&self) -> usize;
    fn hapus_slot_pasif(&mut self, ukuran_byte: usize) -> Result<(), &'static str>;
    fn tulis_pada_offset(&mut self, offset: usize, data: &[u8]) -> Result<(), &'static str>;
    fn baca_seluruh(&self, ukuran_byte: usize) -> Vec<u8>;
    fn tandai_siap_boot(&mut self) -> Result<(), &'static str>;
    fn konfirmasi_slot_baru(&mut self) -> Result<(), &'static str>;
    fn pulihkan_slot_lama(&mut self) -> Result<(), &'static str>;
}

/// Implementasi slot memori RAM untuk uji unit & simulasi deterministik di host.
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

    fn baca_seluruh(&self, ukuran_byte: usize) -> Vec<u8> {
        self.buffer_pasif[..ukuran_byte.min(self.buffer_pasif.len())].to_vec()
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
    //! Adaptor partisi OTA A/B ESP-IDF (`esp_ota_begin`, `esp_ota_write_with_offset`,
    //! `esp_ota_set_boot_partition`, `esp_ota_mark_app_valid_cancel_rollback`, dan rollback).
    //! Memerlukan `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y` pada `sdkconfig.defaults`.
    use esp_idf_svc::sys;

    pub fn tandai_app_valid() -> Result<(), sys::EspError> {
        sys::esp!(unsafe { sys::esp_ota_mark_app_valid_cancel_rollback() })
    }

    pub fn picu_rollback_dan_reboot() -> ! {
        unsafe {
            let _ = sys::esp_ota_mark_app_invalid_rollback_and_reboot();
            sys::esp_restart();
        }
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
}

impl<S: PenyimpananSlot> KlienOta<S> {
    pub fn baru(
        device_id: &str,
        fw_version: &str,
        fw_version_code: u32,
        penyimpanan: S,
    ) -> Self {
        Self {
            device_id: device_id.to_string(),
            fw_version_berjalan: fw_version.to_string(),
            fw_version_code_berjalan: fw_version_code,
            slot_aktif: "A".to_string(),
            slot_sasaran: "B".to_string(),
            state: OtaState::Idle,
            manifes_aktif: None,
            bitmap_potongan: Vec::new(),
            mulai_unduh_ms: 0,
            mulai_self_test_ms: 0,
            penyimpanan,
            log_status: Vec::new(),
        }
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
        let offset = seq * manifes.chunk_size_byte;
        if self.penyimpanan.tulis_pada_offset(offset, data).is_err() {
            self.transisi(OtaState::Failed, Some("tulis_flash_gagal"));
            self.transisi(OtaState::Idle, Some("kampanye_dibatalkan"));
            return (false, true);
        }
        self.bitmap_potongan[seq] = true;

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
        let biner = self.penyimpanan.baca_seluruh(m.fw_size_byte);
        if sha256_hex(&biner) != m.fw_sha256 {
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
        if self.state == OtaState::Rebooting {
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

        let cek_adc = baca_adc_live_terkendali(adc_uji).is_ok();
        let y = inferensi(&VEKTOR_UJI[0]);
        let cek_inf = (y[0] - KELUARAN_ACUAN_INT8[0][0]).abs() <= 1e-2
            && (y[1] - KELUARAN_ACUAN_INT8[0][1]).abs() <= 1e-2;
        let cek_net = jaringan_terhubung;

        if cek_adc && cek_inf && cek_net {
            let _ = self.penyimpanan.konfirmasi_slot_baru();
            if let Some(m) = &self.manifes_aktif {
                self.fw_version_berjalan = m.fw_version.clone();
                self.fw_version_code_berjalan = m.fw_version_code;
            }
            std::mem::swap(&mut self.slot_aktif, &mut self.slot_sasaran);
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

/// Implementasi SHA-256 murni sesuai FIPS 180-4 (tanpa crate eksternal).
pub fn sha256_hex(data: &[u8]) -> String {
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
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
        0x5be0cd19,
    ];

    let bit_len = (data.len() as u64) * 8;
    let mut msg = data.to_vec();
    msg.push(0x80);
    while (msg.len() % 64) != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bit_len.to_be_bytes());

    for chunk in msg.chunks_exact(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                chunk[4 * i],
                chunk[4 * i + 1],
                chunk[4 * i + 2],
                chunk[4 * i + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let temp1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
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
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
        h[5] = h[5].wrapping_add(f);
        h[6] = h[6].wrapping_add(g);
        h[7] = h[7].wrapping_add(hh);
    }
    h.iter().map(|v| format!("{:08x}", v)).collect::<String>()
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
    fn uji_skenario_ota_01_sampai_07() {
        let payload = b"FIRMWARE_ESP32S3_V0_2_0_VALID___".to_vec();
        let (manifes, data) = buat_biner_dan_manifes("0.2.0", 2, &payload);
        let mut klien = KlienOta::baru("d3-5a-b01", "0.1.0", 1, SlotMemoriSimulasi::baru(4096));
        assert_eq!(klien.terima_manifes(manifes, 0), OtaState::Downloading);
        let h1 = sha256_hex(&data[16..32]);
        let h0 = sha256_hex(&data[0..16]);
        // T-OTA-01 & T-OTA-07: tidak berurutan + duplikat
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
}
