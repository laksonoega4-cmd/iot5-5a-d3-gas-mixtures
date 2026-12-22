# hist_residu_etilena.gp -- Sebaran residu (prediksi - acuan) etilena pada himpunan uji beku B5
# Masukan: dok/dat/hist_residu_etilena.dat (binning dihitung pada tahap evaluasi Python)
# Kolom: 1 pusat_bin_ppm | 2 jumlah_sampel
load "dok/gnuplot/umum.gp"
set output "dok/gbr/hist_residu_etilena.pdf"

set xlabel "Residu etilena: prediksi - acuan (ppm)"
set ylabel "Frekuensi jendela uji"
set xrange [-10:10]
set yrange [0:*]
set style fill solid 0.75 border lc rgb "#265C91"
set boxwidth 0.55

plot "dok/dat/hist_residu_etilena.dat" using 1:2 with boxes lc rgb "#265C91" title "Sebaran residu TinyMLP"
