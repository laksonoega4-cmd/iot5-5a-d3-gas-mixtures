# Kontrak Manifes dan Protokol OTA v1.0

- **Status:** Draf lengkap siap dibekukan pada Milestone M2 (menunggu tanda tangan perwakilan Kelas 5A dan Kelas 5C)
- **Versi Skema (`schema_version`):** `"1.0"`
- **Tim Kelas 5A (Klien OTA):** Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
- **Tim Kelas 5C (Server OTA & Registri):** Adrianta Fajar Surapramana, M Farel Alberto Firest

## 1. Prinsip & Tata Letak Slot A/B
1. Dua slot aplikasi OTA (`ota_0` = Slot A, `ota_1` = Slot B) + `otadata` sesuai `firmware/partisi.csv`. Slot aktif tidak pernah ditimpa.
2. Verifikasi SHA-256 seluruh biner terhadap `fw_sha256` pada manifes dilakukan **sebelum boot** (keadaan `VERIFYING`).
3. Setelah *boot* pertama dari slot baru (`SELF_TEST`), firmware wajib lulus 3 uji mandiri sebelum menerbitkan `CONFIRMED`:
   - Pembacaan ADC / perangkat keras berhasil dan berada dalam rentang wajar.
   - Inferensi pada 1 vektor acuan tersemat (`VEKTOR_UJI[0]`) cocok terhadap `KELUARAN_ACUAN_INT8[0]`.
   - Sambungan Wi-Fi & MQTT terbentuk dan minimal satu pesan berhasil diterbitkan.
4. Jika uji mandiri gagal, tenggat `timeout_self_test_s` terlampaui, atau *watchdog* memicu reset saat *boot*, perangkat kembali ke slot lama dan menerbitkan `ROLLED_BACK`.

## 2. Manifes OTA (`ota/offer`, diterbitkan Kelas 5C, QoS 1)
*(Angka ukuran/timeout bersifat **ilustratif**; ditetapkan final bersama saat M2).*
```json
{
  "schema_version": "1.0",
  "campaign_id": "ota-d3-0001",
  "device_id": "d3-5a-b01",
  "ts": "2026-12-22T10:30:00Z",

  "fw_version": "0.2.0",
  "fw_version_code": 2,
  "fw_sha256": "<sha256 64-hex biner firmware>",
  "fw_size_byte": 1048576,

  "chunk_size_byte": 1024,
  "chunk_count": 1024,
  "chunk_encoding": "base64",

  "min_fw_version_code": 1,
  "allow_downgrade": false,

  "timeout_unduh_s": 180,
  "timeout_self_test_s": 45,

  "catatan": "Contoh manifes ilustratif; disepakati bersama pada M2."
}
```

## 3. Muatan Potongan (`ota/chunk`, diterbitkan Kelas 5C, QoS 1)
- Medan wajib: `schema_version`, `campaign_id`, `device_id`, `seq` (0-based), `total`, `data` (base64), `chunk_sha256`.
- **Penulisan idempoten wajib (`T-OTA-07`):** klien 5A menulis potongan ke offset `seq * chunk_size_byte` pada slot pasif dan melacak bitmap `seq` yang diterima, sehingga potongan duplikat maupun datang tidak berurutan tetap menghasilkan SHA-256 biner akhir yang identik.

## 4. Kesepuluh Keadaan Wajib (`ota/status`, diterbitkan Kelas 5A, QoS 1)
| `state` | Nilai `alasan` yang Diizinkan |
|---|---|
| `IDLE` | `null`, `kampanye_selesai`, `kampanye_dibatalkan` |
| `OFFERED` | `null` |
| `DOWNLOADING` | `null` |
| `VERIFYING` | `null` |
| `READY_TO_BOOT` | `null` |
| `REBOOTING` | `null` |
| `SELF_TEST` | `null` |
| `CONFIRMED` | `null`, `rollback_selesai` |
| `FAILED` | `manifes_tidak_sah`, `versi_turun`, `ukuran_melebihi_slot`, `unduh_tidak_lengkap`, `hash_tidak_cocok`, `tulis_flash_gagal` |
| `ROLLED_BACK` | `self_test_gagal`, `self_test_timeout`, `boot_gagal_watchdog` |

Catatan keselarasan 5A–5C: muatan `ota/status` dan `ota/ack` dari 5A turut menyertakan 9 medan wajib bersama (`schema_version`, `device_id`, `msg_id`, `ts`, `ts_sync`, `uptime_ms`, `fw_version`, `mode`, `synthetic`) agar lolos validasi umum di ingestion 5C tanpa pengecualian khusus.

## 5. Konfirmasi Potongan (`ota/ack`, diterbitkan Kelas 5A, QoS 1)
- Medan tambahan: `campaign_id`, `seq`, `diterima` (`boolean`), `chunk_hash_cocok` (`boolean`).
- Baku awal: 1 konfirmasi per potongan (dapat diubah menjadi per 8 potongan lewat usulan perubahan tertulis bila broker padat).

## 6. Skenario Wajib Uji (`T-OTA-01` s.d. `T-OTA-07`)
1. `T-OTA-01`: Pembaruan normal `IDLE` -> `CONFIRMED`.
2. `T-OTA-02`: Manifes dengan `fw_sha256` salah -> `FAILED` (`hash_tidak_cocok`), slot aktif utuh.
3. `T-OTA-03`: Unduhan terputus di tengah -> `FAILED` (`unduh_tidak_lengkap`) setelah `timeout_unduh_s`, kembali `IDLE`.
4. `T-OTA-04`: Firmware baru gagal uji mandiri -> `SELF_TEST` -> `ROLLED_BACK` (`self_test_gagal`).
5. `T-OTA-05`: Firmware bertanda `-failtest` gagal *boot* -> *watchdog* memulihkan slot lama -> `ROLLED_BACK` (`boot_gagal_watchdog`).
6. `T-OTA-06`: Penurunan versi (`fw_version_code` <= berjalan, `allow_downgrade=false`) -> ditolak di `OFFERED` -> `FAILED` (`versi_turun`).
7. `T-OTA-07`: Potongan ganda & tidak berurutan -> penulisan idempoten -> hash akhir cocok.

## 7. Riwayat Versi Kontrak
| Versi | Tanggal | Disetujui oleh (5A / 5C) | Perubahan |
|---|---|---|---|
| 1.0 | `[ISI TANGGAL M2]` | `[Perwakilan 5A: Ega/Irsyad/Gigan]` / `[Perwakilan 5C: Adrianta/Farel]` | Versi awal protokol OTA A/B, dibekukan pada M2 |
