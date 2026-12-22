# Matriks Pengujian Kelas 5A (Lampiran C.1)

- **Kelompok Kelas 5A:** Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
- **Pasangan Kelas 5C:** Adrianta Fajar Surapramana, M Farel Alberto Firest
- **Catatan:** Status diisi jujur (`LULUS`, `GAGAL`, atau `BELUM`) dengan nama berkas bukti nyata, bukan tanda centang.

| Kode | Yang Diuji | Bukti | Status |
|---|---|---|---|
| `T-DAT-01` | Hash SHA-256 setiap berkas unduhan cocok pada 2x pemeriksaan | `data/checksums.sha256` | **LULUS** |
| `T-DAT-02` | Jumlah baris hasil hitungan sendiri & selisih terhadap laman UCI dijelaskan | `data/kartu_data_D3.md`, `data/ringkasan_muat_D3.json` | **LULUS** |
| `T-DAT-03` | Sebaran target per gas (kuantil, rerata, simpangan baku, proporsi nol) | `data/kartu_data_D3.md` | **LULUS** |
| `T-VAL-01` | Pembagian blok waktu berjeda (2000 baris) tidak menyeberangkan jendela | `hasil/manifes_uji.json`, `src/praproses.py --uji-unit` | **LULUS** |
| `T-VAL-02` | Manifes uji di-*commit* sebelum *commit* penyetelan/pelatihan pertama | `git log --oneline` (`82fde7c`), `hasil/manifes_uji.json.sha256` | **LULUS** |
| `T-VAL-03` | Parameter penskalaan dihitung hanya di dalam lipatan latih | `src/praproses.py --uji-unit` (`PenskalaStandard`) | **LULUS** |
| `T-VAL-04` | Hasil dapat diulang identik dengan *seed* sama (`20260503`) | `hasil/metrik_P3_utama.json` vs `hasil/metrik_P3_ulang.json` | **LULUS** |
| `T-MOD-01` | Garis dasar Ridge dilatih & dibandingkan terhadap TinyMLP (kedua kampanye) | `hasil/skor_per_lipatan.csv`, `hasil/ringkasan_evaluasi_P3.json` | **LULUS** |
| `T-MOD-02` | Metrik per lipatan tersimpan lengkap, bukan hanya rata-rata | `hasil/skor_per_lipatan.csv` | **LULUS** |
| `T-MOD-03` | Ukuran bobot (`3.688 B`) & penyangga kerja (`576 B`) di bawah anggaran (`16 KB / 4 KB`) | `tools/ekspor_bobot.py`, `hasil/model_rs.sha256` | **LULUS** |
| `T-INF-01` | 100 vektor acuan: selisih keluaran Rust terhadap Python di bawah ambang (`5,0 / 0,5 ppm`) | `hasil/uji_acuan_rust_host.csv` (`cargo test` LULUS di host); `hasil/uji_acuan_papan.csv` belum di papan fisik | **BELUM** (LULUS di host Rust; papan fisik `[PERLU VERIFIKASI]`) |
| `T-INF-02` | Kasus batas disertakan (target min/maks, norma fitur ekstrem) | `hasil/vektor_acuan.csv`, `firmware/src/vektor_acuan.rs` | **LULUS** |
| `T-INF-03` | Waktu inferensi dari $\ge 1000$ pengulangan: median, p95, maksimum | `hasil/waktu_inferensi_host.csv` (host); `hasil/waktu_inferensi.csv` (papan fisik) | **BELUM** (LULUS di host Rust; papan fisik `[PERLU VERIFIKASI]`) |
| `T-MQTT-01` | Muatan terbit lolos validasi skema platform 5C tanpa penolakan | `tools/penerbit_tiruan.py --dry-run`, `kontrak/skema_muatan_v1.0.json`; menunggu `penghitung_penerimaan.csv` 5C | **BELUM** (`[PERLU VERIFIKASI]` sesi integrasi 5C) |
| `T-MQTT-02` | Pembatasan laju ditegakkan di sisi perangkat (`PembatasLaju`) | `firmware/src/telemetri.rs` (`cargo test` LULUS); menunggu rekaman di papan fisik | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-MQTT-03` | Pesan wasiat (LWT) terbit saat sambungan terputus paksa | `firmware/src/jaringan.rs`, `tools/penerbit_tiruan.py`; menunggu rekaman broker 5C | **BELUM** (`[PERLU VERIFIKASI]` sesi integrasi 5C) |
| `T-MQTT-05` | Perangkat menandai `ts_sync: false` bila jam belum tersinkronisasi | `firmware/src/telemetri.rs` (`cargo test` LULUS); menunggu rekaman boot papan | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-MQTT-06` | Sesi telemetri kontinu $\ge 30$ menit tanpa putus tak terjelaskan | Menunggu berita acara uji `I2` bersama 5C | **BELUM** (`[PERLU VERIFIKASI]` sesi integrasi 5C) |
| `T-OTA-01` | Pembaruan normal `IDLE` -> `CONFIRMED` | `firmware/src/ota.rs` (`cargo test` LULUS di host); menunggu `hasil/ota_status_T-OTA-01.log` papan | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-OTA-02` | Hash salah -> `FAILED`, slot aktif utuh | `firmware/src/ota.rs` (`cargo test` LULUS); menunggu log papan | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-OTA-03` | Unduhan terputus -> `FAILED` (`unduh_tidak_lengkap`), kembali `IDLE` | `firmware/src/ota.rs` (`cargo test` LULUS); menunggu log papan | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-OTA-04` | Gagal uji mandiri -> `SELF_TEST` -> `ROLLED_BACK` | `firmware/src/ota.rs` (`cargo test` LULUS); menunggu log papan | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-OTA-05` | Gagal *boot* -> *watchdog* memulihkan slot lama (`ROLLED_BACK`) | `firmware/src/ota.rs` (`cargo test` LULUS); menunggu log papan (`-failtest`) | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-OTA-06` | Penurunan versi ditolak di `OFFERED` (`versi_turun`) | `firmware/src/ota.rs` (`cargo test` LULUS); menunggu log papan | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-OTA-07` | Potongan ganda & tidak berurutan (penulisan idempoten): hash akhir cocok | `firmware/src/ota.rs` (`cargo test` LULUS); menunggu log papan | **BELUM** (LULUS unit test host; papan fisik `[PERLU VERIFIKASI]`) |
| `T-RPL-01` | Mode `replay` berjalan penuh atas cuplikan berlabel | `firmware/src/main.rs` (`replay_contoh` teruji host); menunggu `hasil/replay_hasil.csv` papan | **BELUM** (`[PERLU VERIFIKASI]` di papan fisik) |
| `T-LIV-01` | Mode `live` membaca sensor; garis dasar & hanyutan terekam | `firmware/src/akuisisi.rs` (`PerekamGarisDasar` + `driver_ads1115`); menunggu `hasil/live_rekaman.csv` | **BELUM** (`[PERLU VERIFIKASI]` di perangkat keras) |
