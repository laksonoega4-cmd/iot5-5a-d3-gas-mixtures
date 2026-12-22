# Sistem IoT Terintegrasi untuk Inferensi Sensor Gas — Kelas 5A (Tugas P3 / D3)

**Mata Kuliah:** Teknologi IoT (Semester 5) — Departemen Teknik Instrumentasi, ITS  
**Dosen Pengampu:** Ahmad Radhy, S.Si., M.Si  
**Dataset & Tugas:** **D3 — *Gas Sensor Array Under Dynamic Gas Mixtures*** (UCI #322, DOI `10.24432/C5WP4C`, CC BY 4.0) — Tugas **P3** (Regresi Konsentrasi Simultan)

---

## 1. Identitas Kelompok & Pembagian Kerja (Butir Wajib 1)

- **Kelas 5A (Sisi Edge: Dataset, Python TinyML, Embedded Rust ESP32-S3, Klien MQTT & OTA):**
  1. **Ega Laksono Putra** — `[ISI NRP & rincian pembagian kerja aktual sebelum M8]`
  2. **Irsyad Wiratama** — `[ISI NRP & rincian pembagian kerja aktual sebelum M8]`
  3. **Gigan Alfiandi Arka** — `[ISI NRP & rincian pembagian kerja aktual sebelum M8]`
- **Pasangan Integrasi Kelas 5C (Sisi Platform: Broker MQTT, Ingestion, Basis Data, Dasbor, Server OTA, Laporan PDF Otomatis):**
  1. **Adrianta Fajar Surapramana**
  2. **M Farel Alberto Firest**
- **Ruang Nama Integrasi Usulan (M1/M2):** `iot5/d3-5a5c/d3-5a-b01/{kategori}/{subtopik}`

---

## 2. Perintah Tunggal Build & Kompilasi Laporan (Butir Wajib 2)

> Semua perintah dijalankan dari direktori akar repositori di **Windows PowerShell**.

- **Menjalankan seluruh rantai Python + Rust (data -> pelatihan -> ekspor -> uji unit host -> nilai laporan -> pindai kredensial):**
  ```powershell
  .\jalankan_semua.ps1
  ```
- **Perintah tunggal mengompilasi grafik `gnuplot` dan laporan PDF (`dok/laporan.pdf`):**
  ```powershell
  .\tools\kompilasi_laporan.ps1
  ```
- **Menjalankan uji unit & simulasi host firmware Rust:**
  ```powershell
  cd firmware
  cargo test --offline
  cargo run --offline --release -- simulasi_host_csv
  ```
- **Kompilasi silang & *flash* ke papan fisik ESP32-S3 (Jalur B: `std` di atas ESP-IDF):**
  ```powershell
  # Setelah menjalankan `espup install` dan memuat variabel lingkungan ESP
  cd firmware
  cargo esp-build
  espflash flash --monitor --partition-table partisi.csv target/xtensa-esp32s3-espidf/release/iot5_firmware
  ```
- **Menjalankan penerbit tiruan M2 untuk menguji platform Kelas 5C (`"synthetic": true`):**
  ```powershell
  .\.venv\Scripts\python.exe tools/penerbit_tiruan.py --dry-run
  # Dengan broker 5C aktif (setelah mengisi variabel lingkungan lokal, BUKAN di kode):
  .\.venv\Scripts\python.exe tools/penerbit_tiruan.py --jumlah 20 --uji-duplikat
  ```

---

## 3. Daftar Versi Alat & Pustaka (Butir Wajib 3)

| Komponen | Versi Terpasang / Tercatat | Keterangan |
|---|---|---|
| Python | `3.11.9` | Daftar lengkap paket terkunci pada `hasil/lingkungan.txt` (`numpy 2.2.5`, `PyYAML 6.0.5`, `paho-mqtt 2.2.0`) |
| Rust / Cargo | `rustc 1.98.1`, `cargo 1.98.1` | Dependensi terkunci pada `firmware/Cargo.toml` & `firmware/Cargo.lock` (`esp-idf-svc 0.49.1`) |
| Toolchain ESP | `esp` (`espup`), `espflash` | Terpasang di sistem; target papan `xtensa-esp32s3-espidf` |
| Git | `2.55.0.windows.5` | Riwayat *commit* membuktikan pembekuan manifes uji sebelum penyetelan (`T-VAL-02`) |
| gnuplot | `[PERLU VERIFIKASI]` | Belum terpasang di mesin penyusunan awal; skrip `.gp` & data `.dat` siap dirender |
| Distribusi TeX (`pdflatex`/`bibtex`) | `[PERLU VERIFIKASI]` | Belum terpasang di mesin penyusunan awal; `dok/laporan.tex`, `dok/nilai.tex`, & `dok/referensi.bib` siap dikompilasi |

---

## 4. Peta Berkas Keluaran ke Angka & Gambar di Laporan (Butir Wajib 4)

| Bagian / Tabel / Gambar di `dok/laporan.tex` | Berkas Keluaran Sumber |
|---|---|
| Kartu data D3, SHA-256, selisih baris vs UCI (Bagian 2.1) | `data/kartu_data_D3.md`, `data/ringkasan_muat_D3.json`, `data/checksums.sha256` |
| Pembekuan himpunan uji $B_5$ & jeda 2000 baris (Bagian 2.2) | `hasil/manifes_uji.json`, `hasil/manifes_uji.json.sha256`, `git log` |
| Tabel 1 (MAE CV luar 5 lipatan: Ridge vs TinyMLP, 2 kampanye) | `hasil/ringkasan_evaluasi_P3.json`, `hasil/metrik_P3_utama.json`, `hasil/skor_per_lipatan.csv` |
| Tabel 2 (Dampak kuantisasi `int8` per kanal & memori) | `hasil/ringkasan_evaluasi_P3.json`, `hasil/model_rs.sha256`, `hasil/uji_acuan_rust_host.csv`, `hasil/waktu_inferensi_host.csv` |
| Gambar 1 (`skor_per_lipatan.pdf`) | `dok/dat/skor_per_lipatan.dat` + `dok/gnuplot/skor_per_lipatan.gp` |
| Gambar 2 (`sebar_etilena.pdf`) | `dok/dat/residu_p3.dat` + `dok/gnuplot/sebar_etilena.gp` |
| Gambar 3 (`sebar_co.pdf`) | `dok/dat/residu_p3.dat` + `dok/gnuplot/sebar_co.gp` |
| Gambar 4 (`hist_residu_etilena.pdf`) | `dok/dat/hist_residu_etilena.dat` + `dok/gnuplot/hist_residu_etilena.gp` |
| Gambar 5 (`waktu_inferensi_cdf.pdf`) | `dok/dat/waktu_inferensi_cdf.dat` + `dok/gnuplot/waktu_inferensi_cdf.gp` |
| Makro angka otomatis di `.tex` | `dok/nilai.tex` (dibangkitkan `tools/bangkit_nilai_laporan.py`; cadangan: `dok/nilai_contoh.tex`) |
| Matriks pengujian lengkap | `hasil/matriks_pengujian_5A.md` |

---

## 5. Daftar Butir yang Belum Selesai (Butir Wajib 5)

| No | Milestone / Butir | Status | Rencana Penyelesaian |
|---|---|---|---|
| 1 | Eksekusi & pengukuran langsung pada papan fisik ESP32-S3 (`uji_acuan_papan.csv`, `waktu_inferensi.csv`, `replay_hasil.csv`) | **TERBUKA** | Kompilasi `cargo esp-build`, *flash* dengan `partisi.csv`, dan rekam keluaran serial saat papan fisik tersedia |
| 2 | Akuisisi larik sensor gas fisik (*mode live*: `live_rekaman.csv`, `dok/skema_pengkondisian.pdf`, pengisian lembar data di `dok/catatan_kalibrasi.md`) | **TERBUKA** | Hubungkan larik sensor + ADS1115 I2C, catat waktu pemanasan, garis dasar tanpa paparan, dan hanyutan |
| 3 | Penandatanganan kontrak M2 & uji integrasi lintas kelas (`I1`–`I6`, `T-MQTT-01..06`, `T-OTA-01..07` fisik) bersama Adrianta & M Farel (5C) | **TERBUKA** | Laksanakan sesi integrasi M2/M5/M6 menggunakan `kontrak/*.md`, `kontrak/skema_muatan_v1.0.json`, dan `tools/penerbit_tiruan.py` |
| 4 | Render grafik PDF `gnuplot` dan kompilasi `dok/laporan.pdf` | **TERBUKA** | Jalankan `.\tools\kompilasi_laporan.ps1` setelah memasang `gnuplot` dan MiKTeX/TeX Live |

---

## 6. Daftar Pernyataan Bertanda `[PERLU VERIFIKASI]` (Butir Wajib 6)

1. **Pengukuran perangkat keras `Papan ESP32-S3 int8` (`uji_acuan_papan.csv`, `waktu_inferensi.csv`, `replay_hasil.csv`, `live_rekaman.csv`):** belum ada papan fisik ESP32-S3 dan larik sensor yang terhubung pada komputer penyusunan saat ini.
2. **Integrasi broker & server OTA Kelas 5C (`I1`–`I6`):** menunggu broker bersama dan sesi verifikasi bersama pasangan Kelas 5C (Adrianta Fajar Surapramana & M Farel Alberto Firest).
3. **Keluaran visual grafik `dok/gnuplot/*.gp` dan PDF `dok/laporan.pdf`:** `gnuplot` dan `pdflatex` belum terpasang di mesin penyusunan saat ini.

---

## 7. Pernyataan Bebas Kredensial (Butir Wajib 7)

Arsip dan seluruh riwayat *commit* Git repositori ini **tidak memuat** kredensial, kata sandi, token, sertifikat klien, maupun kunci privat:
- Hanya berkas contoh kosong (`.env.contoh` dan `konfigurasi.contoh.yaml`) yang disertakan.
- Kredensial perangkat di Rust hanya dibaca saat kompilasi via `option_env!()` (`firmware/src/jaringan.rs`) dan di Python via `os.environ.get()`.
- Diverifikasi dengan `tools/pindai_kredensial.py` (`0 temuan` pada seluruh berkas kerja dan `git log -p --all`).

---

### Catatan Atribusi (Bagian 2.4)
- Struktur rantai kerja repositori ini diadaptasi dari contoh proyek mata kuliah Teknologi IoT untuk dataset D3 (`gas-sensor-array-under-dynamic-gas-mixtures`) yang diberikan oleh dosen pengampu, kemudian dikembangkan, diperluas, dieksekusi penuh, serta didokumentasikan secara mandiri oleh kelompok Kelas 5A (penambahan fitur transien `slope_quarter` menjadi 96 fitur, peningkatan kuantisasi *per-output-channel* `int8` untuk lolos Gerbang G3, pelengkapan seluruh topik telemetri + skema JSON 5C + driver ADS1115/ESP-IDF, dan analisis penuh kedua kampanye D3).
- Himpunan data D3: Jordi Fonollosa (2015), *Gas Sensor Array Under Dynamic Gas Mixtures*, UCI Machine Learning Repository, DOI `10.24432/C5WP4C`, Lisensi CC BY 4.0; artikel asal: Fonollosa et al., *Sensors and Actuators B: Chemical*, vol. 215, pp. 618–629, 2015.
