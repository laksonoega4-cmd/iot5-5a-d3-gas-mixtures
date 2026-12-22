# waktu_inferensi_cdf.gp -- Distribusi kumulatif empiris waktu inferensi (>= 1000 pengulangan)
# Masukan: dok/dat/waktu_inferensi_cdf.dat (CDF dihitung di tahap evaluasi Python, bukan di gnuplot)
# Kolom: 1 waktu_us | 2 proporsi_kumulatif
load "dok/gnuplot/umum.gp"
set output "dok/gbr/waktu_inferensi_cdf.pdf"

set xlabel "Waktu inferensi (mikrodetik)"
set ylabel "Proporsi kumulatif"
set xrange [0:*]
set yrange [0:1]
set key bottom right

plot "dok/dat/waktu_inferensi_cdf.dat" using 1:2 ls 1 with lines title "CDF empiris"
