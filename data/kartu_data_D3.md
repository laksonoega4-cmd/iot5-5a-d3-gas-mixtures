# Kartu Data D3 — Gas Sensor Array Under Dynamic Gas Mixtures

> Dibangkitkan otomatis oleh `src/muat.py` pada `2026-12-22T04:36:24Z`.
> Kelompok Kelas 5A: Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka.

## K1. Identitas Resmi Himpunan Data
- **Nama resmi:** Gas Sensor Array Under Dynamic Gas Mixtures
- **Tautan UCI:** https://archive.ics.uci.edu/dataset/322/gas+sensor+array+under+dynamic+gas+mixtures
- **DOI:** `10.24432/C5WP4C`
- **Lisensi:** CC BY 4.0
- **Donatur:** Jordi Fonollosa (donasi 2015-03-19)
- **Tanggal verifikasi arsip lokal:** `2026-12-22T04:36:24Z`

## K2. Jumlah Berkas, Ukuran, dan Hash SHA-256
| Berkas | Ukuran (byte) | SHA-256 |
|---|---:|---|
| `gas+sensor+array+under+dynamic+gas+mixtures.zip` | 369,001,314 | `8b6323b801363e11343ba1a5a7718e76666b715e753b3a40dbdfd1838d953fe7` |
| `ethylene_CO.txt` | 642,945,087 | `eb979ebf40f22bb7206b4fdd335fad6da51ad0289d2a37fdb1fff2f6e425487e` |
| `ethylene_methane.txt` | 638,311,247 | `a00f383f2734850cf61370dc687cb09e9b400648549567a2f6a43e5c6a99aaf2` |

Daftar hash disimpan pada `data/checksums.sha256` dan diverifikasi konsistensinya dua kali berturut-turut (`T-DAT-01`).

## K3. Jumlah Baris Hasil Hitungan Sendiri
- **Total baris data mentah (tanpa header):** 8,386,765
- **Total baris valid terbaca:** 7,552,053
- **Total baris dibuang:** 834,712

### Kampanye `ethylene_CO.txt`
- **Baris fisik:** 4,208,262 (baris header: 1, teks header: `Time (seconds), CO conc (ppm), Ethylene conc (ppm), sensor readings (16 channels)`)
- **Baris valid terbaca:** 3,373,711
- **Baris dibuang:** kolom!=19=0, non-numerik/NaN=0, sensor <= 0.001=834550
- **Anomali waktu mundur:** 0
- **Rentang waktu terekam:** 1.91 s s.d. 42087.55 s (11.69 jam)
- **Sebaran target gas pendamping (ppm):** min=0.00, p25=0.00, median=0.00, p75=266.67, maks=533.33, mean=124.50, std=159.10, proporsi nol=59.07%
- **Sebaran target etilena (ppm):** min=0.00, p25=0.00, median=6.67, p75=10.00, maks=20.00, mean=5.27, std=5.67, proporsi nol=49.12%
### Kampanye `ethylene_methane.txt`
- **Baris fisik:** 4,178,505 (baris header: 1, teks header: `Time (seconds), Methane conc (ppm), Ethylene conc (ppm), sensor readings (16 channels)`)
- **Baris valid terbaca:** 4,178,342
- **Baris dibuang:** kolom!=19=0, non-numerik/NaN=0, sensor <= 0.001=162
- **Anomali waktu mundur:** 0
- **Rentang waktu terekam:** 1.61 s s.d. 41790.19 s (11.61 jam)
- **Sebaran target gas pendamping (ppm):** min=0.00, p25=0.00, median=0.00, p75=100.00, maks=296.67, mean=58.09, std=76.64, proporsi nol=55.73%
- **Sebaran target etilena (ppm):** min=0.00, p25=0.00, median=0.00, p75=8.33, maks=20.00, mean=4.37, std=5.52, proporsi nol=56.85%


## K4. Daftar Kolom, Satuan, dan Peran
| Indeks (0-based) | Nama Kolom | Satuan | Peran |
|---:|---|---|---|
| 0 | `time_s` | detik (`s`) | Pengenal urutan waktu / indeks blok |
| 1 | `conc_pendamping` (CO / Metana) | `ppm` | Target regresi 1 |
| 2 | `conc_etilena` (Etilena) | `ppm` | Target regresi 2 |
| 3–18 | `sensor_00` .. `sensor_15` | mentah $S_i \rightarrow \text{k}\Omega = 40000 / S_i$ | Masukan (16 sensor Figaro TGS: 4x TGS2602, 4x TGS2600, 4x TGS2610, 4x TGS2620) |

## K5. Distribusi Target
Lihat sebaran kuantil, rerata, simpangan baku, dan proporsi nilai nol per kampanye pada K3. Kedua target kontinu memiliki proporsi besar pada kondisi garis dasar (0 ppm) serta rentang campuran dinamis.

## K6. Nilai Hilang, Nilai di Luar Rentang, dan Baris Dibuang
- Setiap baris dengan jumlah kolom != 19, `NaN`/`Inf`, atau pembacaan sensor $S_i \le 0.001$ dibuang dan jumlahnya dicatat pada K3.
- Pembacaan $S_i \le 0$ harus dibuang agar konversi $\text{k}\Omega = 40000 / S_i$ terdefinisi tanpa pembagian nol.

## K7. Variabel Pengelompokan dan Alasan Pemilihan
- **Variabel pengelompokan:** Identitas **kampanye** (`ethylene_CO.txt` dan `ethylene_methane.txt` dipisah ketat, tidak digabung) dan **blok waktu berurutan** pada setiap kampanye.
- **Alasan:** Data berupa rekaman kontinu 100 Hz dengan autokorelasi temporal tinggi; pembagian acak per baris membocorkan sampel berdekatan dan jendela bertumpang tindih ke sisi latih dan uji. Lebar jeda `2000` baris (20 detik, $2\times$ panjang jendela `1000` baris) dibuang di tiap perbatasan blok latih–uji.

## K8. Selisih terhadap Metadata Laman UCI
- **Jumlah instans pada laman UCI (periksa 2026-12-04):** 4,178,504
- **Jumlah baris data mentah tanpa header (hitungan sendiri):** 8,386,765
- **Jumlah baris valid terbaca (hitungan sendiri):** 7,552,053
- **Selisih (valid terbaca - laman UCI):** +3,373,549 baris
- **Penjelasan:** Ditemukan dua penyebab utama selisih yang saling menjelaskan:
  1. Angka `4.178.504` pada laman UCI sama persis dengan jumlah baris data mentah (tanpa header) dari **satu berkas kampanye saja**, yaitu `ethylene_methane.txt` (`4.178.505` baris fisik minus 1 header = `4.178.504`), bukan gabungan kedua kampanye (`ethylene_CO.txt` memiliki `4.208.261` baris data mentah tambahan sehingga gabungan mentahnya `8.386.765` baris).
  2. Pada `ethylene_CO.txt` terdapat `834.550` baris dengan minimal satu kanal sensor bernilai $S_i \le 0{,}001$ (dan `162` baris pada `ethylene_methane.txt`, termasuk ~1,6 detik awal rekaman), sehingga konversi $\text{k}\Omega = 40000 / S_i$ tidak terdefinisi dan baris tersebut dibuang secara eksplisit. Total baris valid gabungan kedua kampanye menjadi `7.552.053` baris.
