// Berkas kerangka awal sebelum tools/ekspor_bobot.py dijalankan.
// Akan ditimpa otomatis setelah pelatihan model selesai.

pub const MODEL_ID: &str = "P3-ethylene_CO-stub";
pub const MODEL_SHA256: &str = "0000000000000000000000000000000000000000000000000000000000000000";
pub const KAMPANYE_MODEL: &str = "ethylene_CO";

pub const JUMLAH_FITUR: usize = 96;
pub const JUMLAH_H1: usize = 32;
pub const JUMLAH_H2: usize = 16;
pub const JUMLAH_TARGET: usize = 2;

pub const UKURAN_BOBOT_BYTE: usize = 4596;
pub const PENYANGGA_KERJA_BYTE: usize = 640;

pub const FITUR_RERATA: [f32; JUMLAH_FITUR] = [0.0; JUMLAH_FITUR];
pub const FITUR_SKALA: [f32; JUMLAH_FITUR] = [1.0; JUMLAH_FITUR];

pub const W0_Q: [[i8; JUMLAH_FITUR]; JUMLAH_H1] = [[0; JUMLAH_FITUR]; JUMLAH_H1];
pub const W0_SKALA: f32 = 1.0;
pub const B0: [f32; JUMLAH_H1] = [0.0; JUMLAH_H1];

pub const W1_Q: [[i8; JUMLAH_H1]; JUMLAH_H2] = [[0; JUMLAH_H1]; JUMLAH_H2];
pub const W1_SKALA: f32 = 1.0;
pub const B1: [f32; JUMLAH_H2] = [0.0; JUMLAH_H2];

pub const W2_Q: [[i8; JUMLAH_H2]; JUMLAH_TARGET] = [[0; JUMLAH_H2]; JUMLAH_TARGET];
pub const W2_SKALA: f32 = 1.0;
pub const B2: [f32; JUMLAH_TARGET] = [0.0; JUMLAH_TARGET];
