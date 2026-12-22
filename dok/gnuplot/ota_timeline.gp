# ota_timeline.gp -- Templat diagram waktu kampanye OTA (Lampiran D.2.4)
# Masukan: dok/dat/ota_timeline.dat (diisi saat pengujian integrasi M6 bersama Kelas 5C)
# Kolom: 1 indeks_perangkat | 2 t_mulai_s | 3 t_selesai_s | 4 kode_keadaan
# kode_keadaan: 1 DOWNLOADING | 2 VERIFYING | 3 SELF_TEST | 4 CONFIRMED | 5 FAILED | 6 ROLLED_BACK
load "dok/gnuplot/umum.gp"
set output "dok/gbr/ota_timeline.pdf"

set xlabel "Waktu sejak kampanye dimulai (s)"
set ylabel "Indeks perangkat"
set yrange [-0.5:*]
set ytics 1
unset grid
set style fill solid 0.85 border lc rgb "#6E6E6E"

plot "dok/dat/ota_timeline.dat" using (($2+$3)/2):1:(($3-$2)/2):(0.35):4 with boxxyerror lc variable notitle
