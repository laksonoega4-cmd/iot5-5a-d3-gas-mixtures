# Kontrak Topik dan Muatan MQTT v1.0

- **Status:** Draf lengkap siap dibekukan pada Milestone M2 (menunggu tanda tangan perwakilan Kelas 5A dan Kelas 5C)
- **Versi Skema (`schema_version`):** `"1.0"`
- **Tugas Kelas 5A terkait:** P3 — Regresi Konsentrasi pada D3 (*Gas Sensor Array Under Dynamic Gas Mixtures*)
- **Tim Kelas 5A (Edge):** Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
- **Tim Kelas 5C (Platform):** Adrianta Fajar Surapramana, M Farel Alberto Firest

## 1. Pola Topik
```text
iot5/{tenant}/{device_id}/{kategori}/{subtopik}
```
* `{tenant}`: pengenal pasangan kelompok 5A–5C (huruf kecil, angka, tanda hubung; default usulan M1/M2: `d3-5a5c`, dapat disesuaikan jika dosen menetapkan kode lain).
* `{device_id}`: pengenal tetap dan unik per papan ESP32-S3, tidak dipakai ulang (default papan 1: `d3-5a-b01`).
* `{kategori}`: hanya `telemetry`, `event`, `ota`, atau `state`.
* Langganan platform 5C memakai pola berkartu-liar `iot5/d3-5a5c/+/telemetry/#`, `iot5/d3-5a5c/+/event/#`, `iot5/d3-5a5c/+/ota/status`, `iot5/d3-5a5c/+/ota/ack`, dan `iot5/d3-5a5c/+/state/online`.

## 2. Daftar Topik, QoS, Retained, dan Batas Laju
| Subtopik | Penerbit | QoS | Retained | Laju Maksimum | Catatan & Penanganan Konsekuensi |
|---|---|---:|---|---|---|
| `telemetry/inference` | 5A | 1 | tidak | `1/detik` | Wajib deduplikasi di basis data 5C via `(device_id, msg_id)` |
| `telemetry/raw` | 5A | 0 | tidak | `10/detik` | Laju dibatasi di perangkat (`PembatasLaju`); kehilangan paket ditoleransi |
| `telemetry/health` | 5A | 1 | tidak | `1/menit` | Melaporkan heap bebas, RSSI, `reconnect_count`, `slot_aktif` |
| `event/alarm` | 5A | 1 | tidak | Jeda min. `10 detik` | Nilai `jenis` diizinkan: `konsentrasi_tinggi`, `sensor_jenuh`, `kalibrasi_hanyut` |
| `ota/status` | 5A | 1 | tidak | per transisi keadaan | 10 keadaan baku sesuai `kontrak_ota_v1.0.md` |
| `ota/ack` | 5A | 1 | tidak | 1 per potongan | Konfirmasi penerimaan & kecocokan hash potongan |
| `ota/offer` | 5C | 1 | tidak | per kampanye | Hak terbit HANYA untuk identitas server OTA 5C (ACL broker) |
| `ota/chunk` | 5C | 1 | tidak | `20/detik` | Hak terbit HANYA untuk identitas server OTA 5C; penulisan idempoten di 5A |
| `state/online` | 5A | 1 | **ya** | saat sambung & putus | Membedakan 3 keadaan: `online/boot`, `offline/shutdown`, `offline/will` (LWT) |

## 3. Medan Wajib Bersama (Semua Muatan JSON UTF-8 dari 5A)
Seluruh muatan terbitan 5A memuat 9 medan wajib bersama (Tabel A.3 panduan) agar validasi skema di 5C seragam:
- `schema_version` (`string`): `"1.0"`
- `device_id` (`string`): wajib identik dengan `{device_id}` pada topik
- `msg_id` (`string`): unik per perangkat (format: `{device_id}-{urut:09d}` atau `{device_id}-syn-{urut:09d}` untuk tiruan)
- `ts` (`string`): UTC ISO 8601 dengan zona eksplisit (`YYYY-MM-DDTHH:MM:SSZ`)
- `ts_sync` (`boolean`): `false` bila jam/SNTP perangkat belum sinkron (5C wajib memakai waktu terima platform untuk baris ini)
- `uptime_ms` (`integer`): lama perangkat hidup sejak *boot* dalam milidetik
- `fw_version` (`string`): versi semantik firmware yang sedang berjalan (dipakai dasbor 5C, bukan catatan unggahan)
- `mode` (`string`): `"replay"` atau `"live"`
- `synthetic` (`boolean`): `true` **hanya** untuk penerbit tiruan (`tools/penerbit_tiruan.py`) dan uji beban; `false` untuk perangkat/replay nyata. **Platform 5C wajib menyimpan medan ini dan mengecualikan `synthetic: true` dari seluruh statistik laporan akhir.**

## 4. Contoh Muatan Khusus Tugas P3 (Regresi) — `telemetry/inference`
*(Seluruh angka numerik di bawah bersifat **ilustratif**).*
```json
{
  "schema_version": "1.0",
  "device_id": "d3-5a-b01",
  "msg_id": "d3-5a-b01-000000001",
  "ts": "2026-12-22T10:30:00Z",
  "ts_sync": true,
  "uptime_ms": 12500,
  "fw_version": "0.1.0",
  "mode": "replay",
  "synthetic": false,

  "model_id": "P3-ethylene_CO-v1",
  "model_sha256": "<sha256 berkas model>",
  "tugas": "regresi",
  "label": null,
  "label_idx": null,
  "skor": null,
  "nilai": {
    "CO": 0.0,
    "etilena": 0.0
  },
  "nilai_satuan": "ppm",
  "latensi_inferensi_us": 0,
  "sumber_cuplikan": "D3:ethylene_CO:jendela00000"
}
```

## 5. Aturan Validasi Sisi Platform (Kelas 5C — Lampiran A.4)
- Ukuran maksimum muatan: `4096 byte` (ditolak ke surat mati dengan alasan `terlalu_besar` tanpa diproses sebagian).
- Muatan gagal validasi wajib disimpan utuh pada tabel surat mati beserta alasan (`json_tidak_sah`, `versi_tidak_dikenal`, `medan_hilang`, `tipe_salah`, `id_tidak_cocok`, `terlalu_besar`), penanda waktu, topik asal, dan versi skema yang diharapkan.
- Duplikat `msg_id` untuk `device_id` yang sama dibuang oleh *UNIQUE constraint* basis data dan dicatat pada penghitung duplikat (bukan penghitung penolakan).
- Nilai konsentrasi di luar rentang wajar (`< -50` atau `> 5000` ppm) disimpan dengan penanda `di_luar_rentang` agar tidak hilang sekaligus tidak mencemari statistik.
- Skema JSON resmi untuk validasi otomatis oleh Kelas 5C disertakan pada `kontrak/skema_muatan_v1.0.json`.

## 6. Riwayat Versi Kontrak
| Versi | Tanggal | Disetujui oleh (5A / 5C) | Perubahan |
|---|---|---|---|
| 1.0 | `[ISI TANGGAL M2]` | `[Perwakilan 5A: Ega/Irsyad/Gigan]` / `[Perwakilan 5C: Adrianta/Farel]` | Versi awal tugas P3/D3, dibekukan pada Milestone M2 |
