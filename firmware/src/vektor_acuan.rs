// Berkas kerangka awal sebelum tools/buat_vektor_acuan.py dijalankan.
use crate::model::{JUMLAH_FITUR, JUMLAH_TARGET};

pub const JUMLAH_VEKTOR_ACUAN: usize = 1;
pub const VEKTOR_UJI: [[f32; JUMLAH_FITUR]; JUMLAH_VEKTOR_ACUAN] = [[0.0; JUMLAH_FITUR]];
pub const KELUARAN_ACUAN_F32: [[f32; JUMLAH_TARGET]; JUMLAH_VEKTOR_ACUAN] = [[0.0; JUMLAH_TARGET]];
pub const KELUARAN_ACUAN_INT8: [[f32; JUMLAH_TARGET]; JUMLAH_VEKTOR_ACUAN] = [[0.0; JUMLAH_TARGET]];
pub const TARGET_ACUAN_PPM: [[f32; JUMLAH_TARGET]; JUMLAH_VEKTOR_ACUAN] = [[0.0; JUMLAH_TARGET]];
