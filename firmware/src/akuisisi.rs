//! Modul akuisisi dan ekstraksi fitur jendela waktu untuk D3 (16 kanal sensor x 6 fitur = 96 fitur).
//! Rumus konversi resistansi mengikuti dokumentasi UCI: kOhm = 40000 / S_i.

use crate::model::JUMLAH_FITUR;

pub const JUMLAH_SENSOR: usize = 16;
pub const FITUR_PER_SENSOR: usize = 6;
pub const KONVERSI_KOHM_PEMBILANG: f32 = 40000.0;
pub const SENSOR_MIN_VALID: f32 = 1.0e-3;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ModeOperasi {
    Replay,
    Live,
}

impl ModeOperasi {
    pub fn as_str(&self) -> &'static str {
        match self {
            ModeOperasi::Replay => "replay",
            ModeOperasi::Live => "live",
        }
    }
}

/// Mengubah satu baris pembacaan mentah S_i menjadi resistansi dalam kOhm.
/// Mengembalikan None jika ada pembacaan non-finite atau <= SENSOR_MIN_VALID (mencegah bagi nol).
pub fn konversi_baris_ke_kohm(s_mentah: &[f32; JUMLAH_SENSOR]) -> Option<[f32; JUMLAH_SENSOR]> {
    let mut out = [0.0_f32; JUMLAH_SENSOR];
    for i in 0..JUMLAH_SENSOR {
        if !s_mentah[i].is_finite() || s_mentah[i] <= SENSOR_MIN_VALID {
            return None;
        }
        out[i] = KONVERSI_KOHM_PEMBILANG / s_mentah[i];
    }
    Some(out)
}

/// Menghitung 6 fitur per sensor [mean, std, delta_half, slope_quarter, min, max] -> [f32; 96].
/// Rumus ini dirancang 100% identik dengan `hitung_fitur_jendela` pada `src/praproses.py`.
pub fn ekstrak_fitur_jendela(jendela_kohm: &[[f32; JUMLAH_SENSOR]]) -> [f32; JUMLAH_FITUR] {
    let mut fitur = [0.0_f32; JUMLAH_FITUR];
    let n = jendela_kohm.len();
    if n == 0 {
        return fitur;
    }
    let paruh = n / 2;
    let kuartal = (n / 4).max(1);
    let awal_q_akhir = n.saturating_sub(kuartal);

    let nf = n as f64;
    let p1f = (paruh.max(1)) as f64;
    let p2f = ((n - paruh).max(1)) as f64;
    let q1f = kuartal as f64;
    let q2f = ((n - awal_q_akhir).max(1)) as f64;

    for s in 0..JUMLAH_SENSOR {
        let mut sum = 0.0_f64;
        let mut sum_p1 = 0.0_f64;
        let mut sum_p2 = 0.0_f64;
        let mut sum_q1 = 0.0_f64;
        let mut sum_q2 = 0.0_f64;
        let mut min_v = f32::INFINITY;
        let mut max_v = f32::NEG_INFINITY;

        for (t, baris) in jendela_kohm.iter().enumerate() {
            let v = baris[s];
            let vf = v as f64;
            sum += vf;
            if t < paruh {
                sum_p1 += vf;
            } else {
                sum_p2 += vf;
            }
            if t < kuartal {
                sum_q1 += vf;
            }
            if t >= awal_q_akhir {
                sum_q2 += vf;
            }
            if v < min_v {
                min_v = v;
            }
            if v > max_v {
                max_v = v;
            }
        }

        let mean = sum / nf;
        let mut var_sum = 0.0_f64;
        for baris in jendela_kohm {
            let d = (baris[s] as f64) - mean;
            var_sum += d * d;
        }
        let std = (var_sum / nf).sqrt();
        let delta_half = (sum_p2 / p2f) - (sum_p1 / p1f);
        let slope_quarter = (sum_q2 / q2f) - (sum_q1 / q1f);

        let base = s * FITUR_PER_SENSOR;
        fitur[base] = mean as f32;
        fitur[base + 1] = std as f32;
        fitur[base + 2] = delta_half as f32;
        fitur[base + 3] = slope_quarter as f32;
        fitur[base + 4] = min_v;
        fitur[base + 5] = max_v;
    }
    fitur
}

/// Perekam garis dasar (baseline) dan hanyutan (drift) untuk Mode Live (Bagian 8.3).
#[derive(Debug, Clone)]
pub struct PerekamGarisDasar {
    pub durasi_pemanasan_ms: u64,
    pub sampel_pertama_kohm: Option<[f32; JUMLAH_SENSOR]>,
    pub sampel_terakhir_kohm: Option<[f32; JUMLAH_SENSOR]>,
    pub jumlah_sampel: u64,
}

impl PerekamGarisDasar {
    pub fn baru(durasi_pemanasan_ms: u64) -> Self {
        Self {
            durasi_pemanasan_ms,
            sampel_pertama_kohm: None,
            sampel_terakhir_kohm: None,
            jumlah_sampel: 0,
        }
    }

    pub fn sudah_hangat(&self, uptime_ms: u64) -> bool {
        uptime_ms >= self.durasi_pemanasan_ms
    }

    pub fn catat(&mut self, uptime_ms: u64, kohm: [f32; JUMLAH_SENSOR]) {
        if !self.sudah_hangat(uptime_ms) {
            return;
        }
        if self.sampel_pertama_kohm.is_none() {
            self.sampel_pertama_kohm = Some(kohm);
        }
        self.sampel_terakhir_kohm = Some(kohm);
        self.jumlah_sampel += 1;
    }

    /// Mengembalikan hanyutan maksimum (kOhm) antara awal dan akhir rekaman garis dasar.
    pub fn hanyutan_maks_kohm(&self) -> Option<f32> {
        let a = self.sampel_pertama_kohm?;
        let b = self.sampel_terakhir_kohm?;
        let mut maks = 0.0_f32;
        for i in 0..JUMLAH_SENSOR {
            maks = maks.max((b[i] - a[i]).abs());
        }
        Some(maks)
    }
}

/// Pembacaan ADC terkendali untuk uji mandiri & mode live.
/// Pada target ESP32-S3 fisik, gunakan modul `driver_ads1115` di bawah fitur `espidf`.
pub fn baca_adc_live_terkendali(sampel_uji: Option<[i32; 4]>) -> Result<[i32; 4], &'static str> {
    match sampel_uji {
        Some(adc) => {
            if adc.iter().any(|&v| v < 0 || v > 32767) {
                Err("pembacaan_adc_di_luar_rentang")
            } else {
                Ok(adc)
            }
        }
        None => Err("driver_i2c_belum_terhubung_di_host"),
    }
}

#[cfg(feature = "espidf")]
pub mod driver_ads1115 {
    //! Driver ringkas ADS1115 (16-bit ADC I2C, alamat 0x48..0x4B) di atas `esp-idf-svc`.
    //! Konfigurasi default: FSR +/-4.096 V (PGA=001, 1 LSB = 0.125 mV), single-shot 128 SPS.
    use esp_idf_svc::hal::delay::FreeRtos;
    use esp_idf_svc::hal::i2c::I2cDriver;

    pub const REG_CONVERSION: u8 = 0x00;
    pub const REG_CONFIG: u8 = 0x01;
    pub const ALAMAT_DEFAULT: [u8; 4] = [0x48, 0x49, 0x4A, 0x4B];

    pub fn baca_satu_kanal(
        i2c: &mut I2cDriver<'_>,
        alamat: u8,
        kanal: u8,
    ) -> Result<i16, esp_idf_svc::sys::EspError> {
        let mux: u16 = match kanal {
            0 => 0x4000,
            1 => 0x5000,
            2 => 0x6000,
            _ => 0x7000,
        };
        // OS=1 (mulai konversi), MUX=AINx/GND, PGA=+/-4.096V (0x0200), MODE=single-shot (0x0100), DR=128SPS (0x0080), COMP_QUE=disable (0x0003)
        let cfg: u16 = 0x8000 | mux | 0x0200 | 0x0100 | 0x0080 | 0x0003;
        let cmd = [REG_CONFIG, (cfg >> 8) as u8, (cfg & 0xFF) as u8];
        i2c.write(alamat, &cmd, 100)?;
        FreeRtos::delay_ms(10);
        let mut buf = [0u8; 2];
        i2c.write_read(alamat, &[REG_CONVERSION], &mut buf, 100)?;
        Ok(i16::from_be_bytes(buf))
    }

    pub fn konversi_lsb_ke_resistansi_kohm(lsb: i16, v_catu: f32, r_beban_kohm: f32) -> Option<f32> {
        let v_out = (lsb as f32) * 0.000125_f32;
        if v_out <= 1e-4 || v_out >= v_catu {
            return None;
        }
        Some(r_beban_kohm * (v_catu - v_out) / v_out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uji_konversi_fitur_6_dan_garis_dasar() {
        let baris = [4000.0_f32; JUMLAH_SENSOR];
        let kohm = konversi_baris_ke_kohm(&baris).expect("baris valid");
        assert!((kohm[0] - 10.0).abs() < 1e-5);

        // Ramp linier dari 10.0 ke 20.0 (1000 cuplikan)
        let mut jendela = Vec::with_capacity(1000);
        for i in 0..1000 {
            let v = 10.0_f32 + 10.0_f32 * (i as f32) / 999.0_f32;
            jendela.push([v; JUMLAH_SENSOR]);
        }
        let f = ekstrak_fitur_jendela(&jendela);
        assert!((f[0] - 15.0).abs() < 1e-2); // mean
        assert!(f[1] > 2.8);                 // std
        assert!(f[2] > 4.9);                 // delta_half
        assert!(f[3] > 7.4);                 // slope_quarter
        assert!((f[4] - 10.0).abs() < 1e-4); // min
        assert!((f[5] - 20.0).abs() < 1e-4); // max

        let mut gd = PerekamGarisDasar::baru(900_000);
        assert!(!gd.sudah_hangat(100_000));
        gd.catat(100_000, [10.0; JUMLAH_SENSOR]);
        assert_eq!(gd.jumlah_sampel, 0);
        gd.catat(900_000, [10.0; JUMLAH_SENSOR]);
        gd.catat(960_000, [10.4; JUMLAH_SENSOR]);
        assert!((gd.hanyutan_maks_kohm().unwrap() - 0.4).abs() < 1e-4);
    }
}
