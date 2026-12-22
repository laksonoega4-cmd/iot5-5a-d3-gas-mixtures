# skor_per_lipatan.gp -- MAE per lipatan validasi silang luar (P3 Regresi, kampanye ethylene_CO)
# Masukan: dok/dat/skor_per_lipatan.dat
# Kolom: 1 lipatan | 2 ridge_mae_p | 3 mlp_mae_p | 4 ridge_mae_e | 5 mlp_mae_e
load "dok/gnuplot/umum.gp"
set output "dok/gbr/skor_per_lipatan.pdf"

set xlabel "Lipatan validasi silang blok waktu (B0--B4)"
set ylabel "MAE (ppm)"
set yrange [0:*]
set xtics 1
set style data linespoints

plot "dok/dat/skor_per_lipatan.dat" using 1:2 ls 9 title "Ridge (CO -- garis dasar)", \
     "" using 1:3 ls 1 title "TinyMLP (CO)", \
     "" using 1:4 ls 4 title "Ridge (Etilena -- garis dasar)", \
     "" using 1:5 ls 3 title "TinyMLP (Etilena)"
