# Paket Serah Terima Kelas 5A -> Kelas 5C (Case D3 / Tugas P3)

- **Tim Kelas 5A (Edge / TinyML / ESP32-S3):** Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
- **Tim Kelas 5C (Cloud / MQTT / Dasbor / Server OTA / PDF):** Adrianta Fajar Surapramana, M Farel Alberto Firest
- **Dataset:** D3 — *Gas Sensor Array Under Dynamic Gas Mixtures* (UCI #322, DOI `10.24432/C5WP4C`, CC BY 4.0)
- **Topik MQTT Integrasi:** `iot5/g00-5a5c/g00-b01/{kategori}/{subtopik}` (`broker.emqx.io:1883`)

---

## 1. Aliran Telemetri MQTT (`telemetry/inference`, Kontrak v1.0)
- **Mode:** `"replay"` dengan `"synthetic": false`, laju berkala **1 pesan / 10 detik kontinu** (~360 pesan/jam, hemat kuota DB namun grafik Ringkasan & PDF tetap terisi live).
- **`msg_id` unik per-boot:** format `{device_id}-{8hex_esp_random}-{urut:06}` (mis. `g00-b01-3f9a12c0-000001`), tidak pernah mengulang dari `000000001` saat restart sehingga lolos `UNIQUE (device_id, msg_id)`.
- **9 Medan Wajib Bersama Lengkap:** `schema_version`, `device_id`, `msg_id`, `ts` (UTC ISO-8601), `ts_sync`, `uptime_ms`, `fw_version`, `mode`, `synthetic`.
- **Nilai & Metadata Model:**
  - `nilai.gas_companion_ppm` & `nilai.ethylene_ppm` (serta alias kontrak `nilai.CO` & `nilai.etilena`)
  - `model_id`: `P3-ethylene_CO-v1`
  - `model_sha256`: `e47374b98f7b73d7fd415510ffd5d048cd3c10cce0110a09b8bebdc84e0e6140`
  - `latensi_inferensi_us`: diukur nyata pada chip ESP32-S3 (`esp_timer_get_time`)

---

## 2. Firmware & Citra OTA Terbaru (Azure Blob Storage Kelas 5C)
- **Partisi Flash 16 MB (`firmware/partisi.csv`):** Dual-Slot A/B (`ota_0` 4 MB, `ota_1` 4 MB, `otadata`, `storage` 7,875 MB) dengan **bootloader rollback ESP-IDF v5.3.2 (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`)**.
- **Protokol OTA:** `ota/offer`, `ota/chunk` (2048 B / Base64, penulisan idempoten), `ota/ack`, dan `ota/status` **10 status lengkap** (`IDLE`, `OFFERED`, `DOWNLOADING`, `VERIFYING`, `READY_TO_BOOT`, `REBOOTING`, `SELF_TEST`, `CONFIRMED`, `FAILED`, `ROLLED_BACK`) dengan persistensi konteks kampanye di NVS (`iot5_ota`).
- **Firmware aktif di papan ESP32-S3 (Slot A):** `fw_version = "1.0.0"`, `fw_version_code = 100`.
- **Citra OTA terbaru untuk diunggah ke Azure Blob Storage:**
  - Berkas: `ota_v1.6.0.bin` (citra aplikasi mentah magic `0xE9`, **bukan ELF**)
  - `fw_version`: `"1.6.0"`
  - `fw_version_code`: `190`
  - Ukuran: `1.237.152 byte` (`605` chunk @ 2048 B)
  - SHA-256: `5f4ef1a5208259108601807b00d67c71527d0dae5a48f35d358edcfba3ffa3ed`
  - Berkas hash: `ota_v1.6.0.bin.sha256`

---

## 3. Metrik Evaluasi Model Regresi Dataset D3 (Blok Uji Beku `B5`, Anti-Leakage Gap 2.000 Baris)
*Pelatihan 2× jalan deterministik (`seed = 20260503`), reproduktibilitas `T-VAL-04` LULUS.*

### Kampanye 1: `ethylene_CO` ($n_{\text{latih}} = 5.609$, $n_{\text{uji B5}} = 1.123$ jendela)
| Model | Gas | MAE (ppm) | RMSE (ppm) | Bias (ppm) | $R^2$ |
|---|---|---:|---:|---:|---:|
| Ridge (`alpha=1000`, baseline) | CO | 75,84 | 110,73 | -42,14 | 0,437 |
| Ridge (`alpha=1000`, baseline) | Ethylene | 3,21 | 4,18 | +1,79 | 0,210 |
| TinyMLP `96→24→12→2` (`f32`) | CO | 49,71 | 87,27 | -21,87 | 0,651 |
| TinyMLP `96→24→12→2` (`f32`) | Ethylene | 1,92 | 2,85 | -0,35 | 0,633 |
| **TinyMLP `int8` (ESP32-S3)** | **CO** | **49,88** | **87,37** | **-22,14** | **0,650** |
| **TinyMLP `int8` (ESP32-S3)** | **Ethylene** | **1,89** | **2,83** | **-0,29** | **0,637** |

### Kampanye 2: `ethylene_methane` / CH4 ($n_{\text{latih}} = 6.950$, $n_{\text{uji B5}} = 1.391$ jendela)
| Model | Gas | MAE (ppm) | RMSE (ppm) | Bias (ppm) | $R^2$ |
|---|---|---:|---:|---:|---:|
| Ridge (`alpha=100`, baseline) | CH4 (Methane) | 25,63 | 41,01 | +4,71 | 0,554 |
| Ridge (`alpha=100`, baseline) | Ethylene | 2,58 | 3,70 | +0,10 | 0,594 |
| TinyMLP `96→24→12→2` (`f32`) | CH4 (Methane) | 20,83 | 36,42 | +10,22 | 0,649 |
| TinyMLP `96→24→12→2` (`f32`) | Ethylene | 2,07 | 3,50 | +0,15 | 0,638 |
| **TinyMLP `int8` (simulasi)** | **CH4 (Methane)** | **20,62** | **36,27** | **+9,85** | **0,651** |
| **TinyMLP `int8` (simulasi)** | **Ethylene** | **2,07** | **3,50** | **+0,24** | **0,638** |

### Bukti Perangkat Fisik ESP32-S3 (240 MHz)
- **Ukuran bobot (`model.rs`):** `3.688 byte` (anggaran `16.384 byte`).
- **RAM kerja (stack-only):** `576 byte` (anggaran `4.096 byte`).
- **Selisih maks vs Python `f32` (`T-INF-01`):** `1,4392 ppm` (CO) / `0,2738 ppm` (Ethylene) < ambang `5,0 / 0,5 ppm`.
- **Latensi inferensi 1.000× (`T-INF-03`):** median **`244 µs`**, p95 **`250 µs`**, maks **`258 µs`**.

---

## 4. Berkas Evaluasi & Lampiran di Folder Ini
1. `skor_per_lipatan.dat` — skor CV 5 lipatan kampanye `ethylene_CO`
2. `skor_per_lipatan_ch4.dat` — skor CV 5 lipatan kampanye `ethylene_methane` (CH4)
3. `residu_sebar_co.dat` — 1.123 titik acuan/prediksi/residu CO (blok uji beku `B5`)
4. `residu_sebar_eth.dat` — 1.123 titik acuan/prediksi/residu Ethylene (blok uji beku `B5`)
5. `latensi_cdf.dat` — CDF latensi inferensi nyata papan fisik ESP32-S3 (1.000 sampel, median `244 µs`, p95 `250 µs`)
6. `ota_timeline.dat` — linimasa nyata OTA `ota-8fc833c3` dari backend Kelas 5C ke ESP32-S3 (`155 detik`, `OFFERED -> DOWNLOADING -> VERIFYING -> READY_TO_BOOT -> REBOOTING -> BOOT_NEW_SLOT fw=1.3.0 slot=B`)
7. `ota_v1.6.0.bin` & `ota_v1.6.0.bin.sha256` — citra OTA terbaru untuk Azure Blob Storage Kelas 5C
