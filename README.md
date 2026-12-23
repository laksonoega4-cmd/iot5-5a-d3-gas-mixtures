# Sistem IoT Terintegrasi untuk Inferensi Sensor Gas — Kelas 5A (Tugas P3 / D3)

**Mata Kuliah:** Teknologi IoT (Semester 5) — Departemen Teknik Instrumentasi, ITS Surabaya  
**Dosen Pengampu:** Ahmad Radhy, S.Si., M.Si  
**Dataset & Tugas:** **D3 — *Gas Sensor Array Under Dynamic Gas Mixtures*** (UCI #322, DOI `10.24432/C5WP4C`, CC BY 4.0) — Tugas **P3** (Regresi Konsentrasi Simultan)  
**Laporan Teknis PDF:** [`dok/laporan.pdf`](dok/laporan.pdf) (sumber LaTeX: [`dok/laporan.tex`](dok/laporan.tex))

---

## 1. Identitas Kelompok & Pembagian Kerja (Butir Wajib 1)

- **Kelas 5A (Sisi Edge — Dataset, Python TinyML, Embedded Rust ESP32-S3, Klien MQTT & OTA):**
  1. **Ega Laksono Putra (2042241075)** — pengembangan *firmware* Embedded Rust ESP32-S3, integrasi Wi-Fi/MQTT/OTA *dual-slot*, dan pengujian papan fisik.
  2. **Irsyad Wiratama (2042241094)** — kurasi & audit dataset D3, pra-pemrosesan 96 fitur, pelatihan & evaluasi model TinyML Python, serta kuantisasi `int8`.
  3. **Gigan Alfiandi Arka (2042241129)** — penyusunan kontrak MQTT/OTA v1.0, dokumentasi teknis (`README.md`, grafik, & laporan LaTeX/PDF), serta verifikasi pengujian integrasi 5A–5C.
- **Pasangan Integrasi Kelas 5C (Sisi Platform Cloud — Broker MQTT, Ingestion, Basis Data, Dasbor, Server OTA, Laporan PDF):**
  1. **Adrianta Fajar Surapramana**
  2. **M Farel Alberto Firest**
  - **Catatan Repositori:** Kelas 5C mengelola **repositori GitHub tersendiri** untuk kode platform backend, ingestion, basis data, dan dasbor (`https://iot-ota.netlify.app`).
- **Ruang Nama Integrasi MQTT:**
  - **Aktif (sesi integrasi nyata di `broker.emqx.io:1883`):** `iot5/g00-5a5c/g00-b01/{kategori}/{subtopik}`
  - **Usulan awal kontrak M1/M2:** `iot5/d3-5a5c/d3-5a-b01/{kategori}/{subtopik}`

---

## 2. Panduan Eksekusi Setelah `git clone` (Butir Wajib 2)

> Semua perintah dijalankan dari direktori akar repositori di **Windows PowerShell**.

### A. Uji Cepat Tanpa Mengunduh Dataset Mentah 1,5 GB
Seluruh berkas keluaran hasil pelatihan, vektor acuan, data evaluasi papan fisik ESP32-S3, grafik, dan laporan PDF sudah tersedia di repositori. Setelah `git clone`:

```powershell
# 1. Buat virtual environment & pasang dependensi Python
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Jalankan 7 uji unit Rust & simulasi kesetaraan/latensi host
cd firmware
cargo test
cargo run -- simulasi_host_csv
cd ..

# 3. Audit keamanan berkas terlacak & seluruh riwayat commit Git
.\.venv\Scripts\python.exe tools/pindai_kredensial.py

# 4. Bangkitkan ulang 5 grafik publikasi & laporan PDF (dok/laporan.pdf)
.\.venv\Scripts\python.exe tools/bangkit_grafik_laporan.py
.\.venv\Scripts\python.exe tools/bangkit_laporan_pdf.py
```

*(Catatan: apabila `firmware/.env` dibuat lokal untuk flashing ESP32-S3, gunakan flag `--hanya-git` pada `tools/pindai_kredensial.py --hanya-git` agar berkas lokal yang diabaikan Git tidak ikut dipindai.)*

### B. Re-run Penuh dari Dataset Mentah UCI D3
Dataset mentah (`> 1,5 GB` setelah diekstrak) sengaja tidak dimasukkan ke GitHub. Untuk mengulang seluruh rantai kerja dari tahap pembacaan data:

1. Unduh arsip resmi UCI #322 (`gas+sensor+array+under+dynamic+gas+mixtures.zip`, DOI `10.24432/C5WP4C`) dan simpan di `data/raw/`.
2. Jalankan perintah tunggal:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\jalankan_semua.ps1
   ```

### C. Kompilasi Silang, *Flash* ESP32-S3, & Skrip Bantu Lainnya
- **Flash ke papan fisik ESP32-S3 (Jalur B: `std` di atas ESP-IDF v5.3.2):**
  ```powershell
  # Salin firmware/.env.contoh -> firmware/.env lalu isi Wi-Fi 2,4 GHz & broker MQTT lokal
  powershell -ExecutionPolicy Bypass -File .\tools\flash_esp32s3.ps1
  ```
- **Kompilasi alternatif menggunakan `gnuplot` dan `pdflatex` (jika terpasang):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\tools\kompilasi_laporan.ps1
  ```
- **Uji penerbit tiruan M2 (`"synthetic": true`):**
  ```powershell
  .\.venv\Scripts\python.exe tools/penerbit_tiruan.py --dry-run
  ```
- **Perbarui repositori GitHub secara aman:**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\update_github.ps1 -Pesan "chore: ringkasan perubahan"
  ```

---

## 3. Daftar Versi Alat & Pustaka (Butir Wajib 3)

| Komponen | Versi Terpasang / Tercatat | Keterangan |
|---|---|---|
| Python | `3.11.9` | Terkunci di `hasil/lingkungan.txt` (`numpy 2.2.5`, `scipy 1.15.3`, `matplotlib`, `PyYAML 6.0.5`, `paho-mqtt 2.2.0`, `pyserial 3.5`) |
| Rust / Cargo | `rustc 1.98.1`, `cargo 1.98.1` | Dependensi terkunci di `firmware/Cargo.toml` & `firmware/Cargo.lock` (`esp-idf-svc 0.49.1`, ESP-IDF v5.3.2) |
| Toolchain ESP | `esp` (`espup`), `espflash` | Target papan fisik `xtensa-esp32s3-espidf` (16 MB Flash, 240 MHz) |
| Git | `2.55.0.windows.5` | Riwayat *commit* membuktikan pembekuan manifes uji sebelum penyetelan (`T-VAL-02`) |
| Pembuat Grafik & PDF | `matplotlib` + Edge/Chrome Headless | Membangkitkan 5 grafik vektor/300 DPI di `dok/gbr/` dan `dok/laporan.pdf`; skrip alternatif `gnuplot` & `pdflatex` juga tersedia |
| `gnuplot` / `pdflatex` | `[PERLU VERIFIKASI]` | Opsional — belum terpasang di mesin penyusun saat ini; berkas `.gp`, `.dat`, dan `.tex` tetap disertakan lengkap |

---

## 4. Peta Berkas Keluaran ke Angka & Gambar di Laporan (Butir Wajib 4)

| Bagian / Tabel / Gambar di `dok/laporan.pdf` & `dok/laporan.tex` | Berkas Keluaran Sumber |
|---|---|
| Tabel 1 (Kartu data D3, SHA-256, selisih baris vs UCI) | `data/kartu_data_D3.md`, `data/ringkasan_muat_D3.json`, `data/checksums.sha256` |
| Pembekuan himpunan uji $B_5$ & jeda 2000 baris | `hasil/manifes_uji.json`, `hasil/manifes_uji.json.sha256`, `git log` |
| Tabel 2 (Tata letak partisi flash 16 MB ESP32-S3) | `firmware/partisi.csv` |
| Tabel 3 (Sembilan subtopik kontrak MQTT v1.0) | `kontrak/kontrak_mqtt_v1.0.md`, `kontrak/skema_muatan_v1.0.json` |
| Tabel 4 (Kinerja model Python CV luar & Uji Beku $B_5$, 2 kampanye) | `hasil/ringkasan_evaluasi_P3.json`, `hasil/metrik_P3_utama.json`, `hasil/skor_per_lipatan.csv` |
| Tabel 5 (Dampak kuantisasi `int8` per kanal, memori & latensi papan fisik) | `hasil/ringkasan_evaluasi_P3.json`, `hasil/model_rs.sha256`, `hasil/uji_acuan_papan.csv`, `hasil/waktu_inferensi.csv`, `hasil/replay_hasil.csv` |
| Tabel 6 (Matriks pengujian lengkap `T-DAT..T-LIV`) | `hasil/matriks_pengujian_5A.md`, `hasil/ota_status_*.log` |
| Gambar 1 (`skor_per_lipatan.png`/`.pdf`) | `hasil/skor_per_lipatan.csv` -> `tools/bangkit_grafik_laporan.py` |
| Gambar 2 (`sebar_prediksi_P3.png`/`.pdf`) | `hasil/residu_P3.csv`, `hasil/ringkasan_evaluasi_P3.json` |
| Gambar 3 (`residu_P3.png`/`.pdf`) | `hasil/residu_P3.csv`, `hasil/ringkasan_evaluasi_P3.json` |
| Gambar 4 (`deret_waktu_P3.png`/`.pdf`) | `hasil/residu_P3.csv` |
| Gambar 5 (`waktu_inferensi_cdf.png`/`.pdf`) | `hasil/waktu_inferensi.csv` (ESP32-S3 240 MHz, median `244 µs`, p95 `250 µs`, maks `258 µs`) |
| Gambar 6–7 (Lampiran bukti dasbor Kelas 5C & OTA `CONFIRMED`) | `dok/gbr/bukti_integrasi_registri_ota.jpg`, `dok/gbr/bukti_integrasi_ota_confirmed.jpg` |
| Paket serah terima untuk Kelas 5C | `hasil/paket_untuk_5c/RINGKASAN_SERAH_TERIMA_5A_KE_5C.md` |
| Makro angka otomatis untuk `.tex` | `dok/nilai.tex` (dibangkitkan `tools/bangkit_nilai_laporan.py`) |

---

## 5. Status Integrasi & Daftar Butir Terbuka (Butir Wajib 5)

### Sudah Selesai & Terverifikasi
- **ML & Papan Fisik (M1–M4):** Verifikasi SHA-256 dataset D3 (`7.552.053` baris valid), ekstraksi 96 fitur, pembekuan manifes uji (`82fde7c`), CV bersarang 5 lipatan pada kedua kampanye, determinisme 2 jalan (`T-VAL-04`), kuantisasi `int8` per kanal keluaran (`3.688 B` bobot, `576 B` penyangga), verifikasi 100 vektor acuan di ESP32-S3 (`1,4392 / 0,2738 ppm` vs `f32`), 1000× latensi di 240 MHz (median `244 µs`, p95 `250 µs`, maks `258 µs`), mode `replay` (`T-RPL-01`).
- **Integrasi Nyata 5A–5C (M5–M6):** ESP32-S3 (`g00-b01`) terhubung ke `broker.emqx.io:1883` mengirim telemetri `replay` (`synthetic: false`, 9 medan wajib, `gas_companion_ppm`, `ethylene_ppm`, `latensi_inferensi_us`, `model_id`, `model_sha256`) yang tampil di dasbor Kelas 5C (`https://iot-ota.netlify.app`). Kampanye OTA nyata **`ota-8fc833c3`** (`1.0.0 -> 1.3.0`) dan **`ota-a15d1e91`** (`1.0.0` Slot A -> `1.6.0` Slot B, `605/605`, `CONFIRMED`), serta skenario tolak hash salah (`T-OTA-02`), unduhan terputus (`T-OTA-03`), tolak versi turun (`T-OTA-06`), dan pengiriman ulang idempoten (`T-OTA-07`) berstatus **LULUS**.

### Masih Terbuka
| No | Butir | Status | Rencana Penyelesaian |
|---|---|---|---|
| 1 | Uji fisik rollback OTA gagal uji mandiri (`T-OTA-04`) dan gagal *boot*/*watchdog* (`T-OTA-05`) | **TERBUKA** | Lulus unit test host; citra `selftestfail` & `failtest` siap didorong untuk perekaman log `ROLLED_BACK` di papan |
| 2 | Bukti log khusus LWT putus paksa (`T-MQTT-03`), log pra-SNTP (`T-MQTT-05`), sesi kontinu >= 30 menit (`T-MQTT-06`), dan berita acara `I1–I6` bertanda tangan 5C | **TERBUKA** | Simpan tangkapan log broker/dasbor 5C dan tanda tangani `kontrak/berita_acara_integrasi_template.md` |
| 3 | Akuisisi larik sensor gas fisik (*mode live* — `T-LIV-01`, `hasil/live_rekaman.csv`, `dok/skema_pengkondisian.pdf`) | **TERBUKA** | Hubungkan larik sensor + ADS1115 I2C ke ESP32-S3, catat waktu pemanasan, garis dasar, dan hanyutan |

---

## 6. Daftar Pernyataan Bertanda `[PERLU VERIFIKASI]` (Butir Wajib 6)

1. **Akuisisi larik sensor fisik (*mode live* — `hasil/live_rekaman.csv`):** modul ADS1115 dan larik sensor gas fisik belum terhubung ke papan ESP32-S3.
2. **Uji fisik rollback OTA (`T-OTA-04`, `T-OTA-05`) & bukti LWT/pra-SNTP/sesi kontinu (`T-MQTT-03`, `T-MQTT-05`, `T-MQTT-06`):** logika kode sudah lulus `cargo test` di host; bukti log perangkat keras & berita acara bertanda tangan dengan Kelas 5C masih menunggu pengambilan final.
3. **Kompilasi alternatif `gnuplot` dan `pdflatex`:** keduanya belum terpasang pada mesin penyusun; PDF final [`dok/laporan.pdf`](dok/laporan.pdf) saat ini dirender dari berkas keluaran nyata menggunakan `matplotlib` dan peramban headless (Chromium/Edge).

---

## 7. Pernyataan Bebas Kredensial (Butir Wajib 7)

Repositori dan seluruh riwayat *commit* Git ini **tidak memuat** kredensial, kata sandi, token, sertifikat klien, maupun kunci privat:
- Hanya templat kosong (`.env.contoh`, `firmware/.env.contoh`, dan `konfigurasi.contoh.yaml`) yang disertakan.
- Kredensial perangkat di Rust hanya dibaca saat kompilasi via `option_env!()` (`firmware/src/jaringan.rs`) dan di Python via `os.environ.get()`.
- Berkas `firmware/.env` dan biner `*.bin` diabaikan oleh `.gitignore`.
- Diverifikasi dengan `tools/pindai_kredensial.py` (`0 temuan` pada seluruh berkas terlacak dan `git log -p --all`).

---

### Catatan Atribusi (Bagian 2.4)
- Struktur rantai kerja repositori ini diadaptasi dari contoh proyek mata kuliah Teknologi IoT untuk dataset D3 (`gas-sensor-array-under-dynamic-gas-mixtures`) yang diberikan oleh dosen pengampu, kemudian dikembangkan, dieksekusi penuh, dan didokumentasikan oleh kelompok Kelas 5A (96 fitur dengan `slope_quarter`, kuantisasi *per-output-channel* `int8`, firmware Rust ESP-IDF v5.3.2 dengan NVS OTA context persistence & *lazy 4 KB erase*, kontrak JSON terpadu 5A–5C, serta evaluasi kedua kampanye D3).
- Himpunan data D3: Jordi Fonollosa (2015), *Gas Sensor Array Under Dynamic Gas Mixtures*, UCI Machine Learning Repository, DOI `10.24432/C5WP4C`, Lisensi CC BY 4.0; artikel asal: Fonollosa et al., *Sensors and Actuators B: Chemical*, vol. 215, pp. 618–629, 2015.
