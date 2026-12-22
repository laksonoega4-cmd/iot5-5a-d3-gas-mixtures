# Skema Pengkondisian Sinyal & Koneksi Perangkat Keras (Mode Live)

> **Status:** `[PERLU VERIFIKASI]` — sesuaikan nilai resistor beban ($R_L$), alamat I2C, dan pin GPIO dengan papan ESP32-S3 serta sensor fisik kelompok 5A, lalu ekspor skema final ke `dok/skema_pengkondisian.pdf`.

## 1. Rangkaian Pembagi Tegangan Sensor MOX -> ADS1115
```text
  +5V Catu Pemanas (Heater) --------+
                                    |
                          [ Sensor Gas MOX (Rs) ]
                                    |
                                    +-----> Kanal A0..A3 ADS1115 (0..3,3 V)
                                    |
                               [ R_L (beban) ]
                                    |
  GND ------------------------------+
```

## 2. Pemetaan Pin & Bus I2C (Rencana Awal ESP32-S3)
| Komponen | Pin ESP32-S3 | Keterangan |
|---|---|---|
| ADS1115 SDA | `[ISI GPIO SDA, mis. GPIO8]` | Pull-up 4,7 kOhm ke 3,3 V |
| ADS1115 SCL | `[ISI GPIO SCL, mis. GPIO9]` | Pull-up 4,7 kOhm ke 3,3 V |
| Alamat I2C ADS1115 | `0x48`, `0x49`, `0x4A`, `0x4B` | Maksimal 4 modul = 16 kanal |
| Laju cuplik ADC | `128 SPS` (mode *single-shot* di `driver_ads1115`) | Verifikasi terhadap lembar data ADS1115 |

## 3. Proteksi Tegangan Masukan ADC
Pastikan tegangan keluaran pembagi $V_{\text{out}} = V_c \cdot \frac{R_L}{R_s + R_L}$ tidak pernah melampaui $V_{DD} + 0{,}3\text{ V}$ ($3{,}6\text{ V}$ untuk catu $3{,}3\text{ V}$) saat konsentrasi gas tinggi menyebabkan $R_s$ turun tajam.
