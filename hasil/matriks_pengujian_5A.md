# Matriks Pengujian Kelas 5A (Lampiran C.1)

- **Kelompok Kelas 5A:** Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
- **Pasangan Kelas 5C:** Adrianta Fajar Surapramana, M Farel Alberto Firest (repositori GitHub terpisah untuk platform cloud/dasbor `https://iot-ota.netlify.app`)
- **Ruang Nama Integrasi Aktif:** `iot5/g00-5a5c/g00-b01/{kategori}/{subtopik}` pada `broker.emqx.io:1883`
- **Catatan:** Status diisi jujur (`LULUS`, `GAGAL`, atau `BELUM`) dengan nama berkas bukti nyata.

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
| `T-INF-01` | 100 vektor acuan di papan fisik ESP32-S3: selisih terhadap Python `f32` (`1,4392 / 0,2738 ppm`) di bawah ambang (`5,0 / 0,5 ppm`) | `hasil/uji_acuan_papan.csv`, `hasil/firmware_esp32s3.sha256` | **LULUS** |
| `T-INF-02` | Kasus batas disertakan (target min/maks, norma fitur ekstrem) | `hasil/vektor_acuan.csv`, `firmware/src/vektor_acuan.rs` | **LULUS** |
| `T-INF-03` | Waktu inferensi di papan fisik ESP32-S3 (1000 pengulangan, 240 MHz, *warm cache*): median `244 us`, p95 `250 us`, maks `258 us` | `hasil/waktu_inferensi.csv`, `hasil/log_serial_papan.log` | **LULUS** |
| `T-MQTT-01` | Muatan terbit lolos validasi skema platform 5C tanpa penolakan (`9 medan wajib`, `synthetic: false`, `nilai.gas_companion_ppm`/`ethylene_ppm`, `latensi_inferensi_us`, `model_id`, `model_sha256`) | `kontrak/skema_muatan_v1.0.json`, sesi `broker.emqx.io` (`iot5/g00-5a5c/g00-b01/telemetry/inference`), dasbor Kelas 5C `https://iot-ota.netlify.app` | **LULUS** |
| `T-MQTT-02` | Pembatasan laju ditegakkan di sisi perangkat (`PembatasLaju`) | `firmware/src/telemetri.rs` (`cargo test` LULUS) dan interval terukur 10 s pada papan fisik `g00-b01` | **LULUS** |
| `T-MQTT-03` | Pesan wasiat (LWT) terbit saat sambungan terputus paksa | `firmware/src/jaringan.rs`, `tools/penerbit_tiruan.py`; menunggu tangkapan log/screenshot LWT putus paksa dari dasbor 5C | **BELUM** (`[PERLU VERIFIKASI]` bukti log broker LWT) |
| `T-MQTT-05` | Perangkat menandai `ts_sync: false` bila jam belum tersinkronisasi | `firmware/src/telemetri.rs` (`cargo test` LULUS); menunggu rekaman log khusus pra-SNTP di papan fisik | **BELUM** (LULUS unit test host; log pra-SNTP papan fisik `[PERLU VERIFIKASI]`) |
| `T-MQTT-06` | Sesi telemetri kontinu >= 30 menit tanpa putus tak terjelaskan | Menunggu rekaman kontinu >= 30 menit dan berita acara uji `I2` bertanda tangan bersama 5C | **BELUM** (`[PERLU VERIFIKASI]` berita acara `I2` 5C) |
| `T-OTA-01` | Pembaruan normal `IDLE` -> `CONFIRMED` & boot ke partisi pasif (`ota_1`) | `hasil/ota_status_sesi_5c.log` (`ota-8fc833c3`, `1.0.0 -> 1.3.0`), kampanye `ota-a15d1e91` (`1.0.0` Slot A -> `1.6.0` Slot B, `605/605`, `CONFIRMED`, `dok/gbr/bukti_integrasi_ota_confirmed.jpg`), verifikasi `state/online` `slot_aktif: "B"` & telemetri `fw_version: "1.6.0"` | **LULUS** |
| `T-OTA-02` | Hash salah -> `FAILED` (`hash_tidak_cocok`), slot aktif utuh (207/207 chunk di flash fisik ESP32-S3) | `hasil/ota_status_T-OTA-02.log`, `firmware/src/ota.rs` | **LULUS** |
| `T-OTA-03` | Unduhan terputus -> `FAILED` (`unduh_tidak_lengkap`), kembali `IDLE` di papan fisik ESP32-S3 | `hasil/ota_status_T-OTA-03.log`, `firmware/src/ota.rs` | **LULUS** |
| `T-OTA-04` | Gagal uji mandiri -> `SELF_TEST` -> `ROLLED_BACK` | `firmware/src/ota.rs` (`cargo test` LULUS); citra `ota_v1.1.0-selftestfail.bin` & `ota_v1.4.0-selftestfail.bin` siap diuji | **BELUM** (LULUS unit test host; papan fisik menunggu pengujian) |
| `T-OTA-05` | Gagal *boot* -> *watchdog* memulihkan slot lama (`ROLLED_BACK`) | `firmware/src/ota.rs` (`cargo test` LULUS); bootloader rollback + citra `failtest` siap diuji | **BELUM** (LULUS unit test host; papan fisik menunggu pengujian) |
| `T-OTA-06` | Penurunan versi ditolak di `OFFERED` (`versi_turun`) di papan fisik ESP32-S3 | `hasil/ota_status_T-OTA-06.log`, `firmware/src/ota.rs` | **LULUS** |
| `T-OTA-07` | Potongan ganda & tidak berurutan (penulisan idempoten): hash akhir cocok | `hasil/ota_status_sesi_5c.log` (pengiriman ulang potongan & penulisan offset idempoten `seq * chunk_size_byte` pada `ota-8fc833c3` menghasilkan verifikasi SHA-256 cocok dan `CONFIRMED`), `firmware/src/ota.rs` | **LULUS** |
| `T-RPL-01` | Mode `replay` berjalan penuh di papan fisik ESP32-S3 atas 100 cuplikan berlabel D3 (`mode=replay`, `synthetic=false`) | `hasil/replay_hasil.csv`, `hasil/log_serial_papan.log` | **LULUS** |
| `T-LIV-01` | Mode `live` membaca sensor; garis dasar & hanyutan terekam | `firmware/src/akuisisi.rs` (`PerekamGarisDasar` + `driver_ads1115`); menunggu `hasil/live_rekaman.csv` | **BELUM** (`[PERLU VERIFIKASI]` di perangkat keras) |
