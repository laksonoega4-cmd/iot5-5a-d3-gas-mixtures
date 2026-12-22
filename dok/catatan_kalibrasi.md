# Catatan Kalibrasi & Pengkondisian Sinyal (Mode Live)

- **Tim Kelas 5A:** Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
- **Status:** `[PERLU VERIFIKASI]` — menunggu koneksi larik sensor gas fisik dan modul ADC (mis. ADS1115 via I2C) pada papan ESP32-S3.

## 1. Spesifikasi Perangkat Keras (Wajib Diisi dari Lembar Data Resmi — Bagian 3.3)
| Parameter | Nilai | Nomor Revisi & Tanggal Unduh Lembar Data |
|---|---|---|
| Varian modul ESP32-S3 | `[ISI, mis. ESP32-S3-WROOM-1-N8R8]` | `[ISI REVISI & TANGGAL UNDUH]` |
| Kapasitas Flash & PSRAM | `[ISI, mis. 8 MB Flash, 8 MB PSRAM]` | `[ISI REVISI & TANGGAL UNDUH]` |
| Frekuensi jam CPU & kondisi cache | `[ISI, mis. 240 MHz, warm cache]` | `[ISI REVISI & TANGGAL UNDUH]` |
| Pengubah Analog-ke-Digital | `[ISI, mis. ADS1115 16-bit I2C 0x48..0x4B]` | `[ISI REVISI & TANGGAL UNDUH]` |
| Tipe & jumlah sensor gas fisik | `[ISI TIPE & JUMLAH SENSOR]` | `[ISI LEMBAR DATA SENSOR]` |

## 2. Prosedur Mode Live (Bagian 8.3)
1. **Waktu pemanasan (*warm-up*):** catat durasi pemanasan sensor sebelum pembacaan dinyatakan sah (umumnya $\ge 15$–$30$ menit untuk sensor MOX; dipantau oleh `PerekamGarisDasar` pada `firmware/src/akuisisi.rs`).
2. **Rekaman garis dasar (*baseline*):** rekam `hasil/live_rekaman.csv` selama periode tanpa paparan gas (udara bersih), catat suhu dan kelembapan ruangan, lalu laporkan rerata, simpangan baku, dan hanyutan maksimum (`kOhm`).
3. **Batas klaim wajib:** Dataset D3 memakai 16 sensor Figaro TGS (4x TGS2600, 4x TGS2602, 4x TGS2610, 4x TGS2620) pada tegangan pemanas tetap 5 V dalam kamar uji laboratorium terkendali. Karena larik sensor ruang kuliah berbeda jumlah, tipe, dan pengondisiannya, mode `live` **hanya dilaporkan sebagai bukti rantai akuisisi, pengondisian sinyal, dan ADC bekerja**, bukan klaim akurasi pengenalan gas ruangan.
