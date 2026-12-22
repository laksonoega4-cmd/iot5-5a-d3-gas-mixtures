# Berita Acara Integrasi Lintas Kelas (5A — 5C) — Case D3

- **Tanggal Sesi:** `[ISI TANGGAL SESI]`
- **Tahap Uji (Gambar 13.1):** `[I1 / I2 / I3 / I4 / I5 / I6]`
- **Peserta Kelas 5A (Edge):** Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
- **Peserta Kelas 5C (Platform):** Adrianta Fajar Surapramana, M Farel Alberto Firest
- **Versi Kontrak Berlaku:** `v1.0` (`kontrak_mqtt_v1.0.md`, `kontrak_ota_v1.0.md`, `skema_muatan_v1.0.json`)
- **`tenant` / `device_id`:** `d3-5a5c` / `d3-5a-b01`
- **SHA-256 Biner Firmware Teruji:** `[ISI SHA-256 BINER ESP32-S3]`

## Ringkasan Angka Sesi (Khususnya Uji I2 — Telemetri >= 30 Menit)
| Besaran | Nilai Tercatat | Keterangan |
|---|---:|---|
| Jumlah pesan diterbitkan (sisi 5A) | `[ISI]` | QoS 1 (`/inference`, `/health`, `/alarm`) + QoS 0 (`/raw`) |
| Jumlah baris tersimpan (sisi 5C) | `[ISI]` | Hanya `"synthetic": false` |
| Jumlah duplikat dibuang (sisi 5C) | `[ISI]` | Deduplikasi `(device_id, msg_id)` |
| Jumlah penolakan surat mati | `[ISI]` | Wajib `0` pada sesi lulus |
| Selisih & penjelasan angka | `[ISI]` | Mis. kehilangan QoS 0 `/raw`, duplikat QoS 1 dibuang, batas jendela waktu |

## Daftar Temuan & Tindak Lanjut
| No | Temuan / Beda Tafsir Kontrak | Penanggung Jawab | Status |
|---|---|---|---|
| 1 | `[ISI TEMUAN SAAT SESI INTEGRASI]` | `[5A / 5C]` | `[Selesai / Terbuka]` |

## Daftar Butir Belum Selesai
- `[ISI JIKA ADA]`

## Tanda Tangan Perwakilan Kedua Kelas
- Perwakilan Kelas 5A: ______________________ (Ega / Irsyad / Gigan)
- Perwakilan Kelas 5C: ______________________ (Adrianta / Farel)
