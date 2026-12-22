# sebar_etilena.gp -- Diagram sebar prediksi vs acuan (Etilena, himpunan uji beku B5)
# Masukan: dok/dat/residu_p3.dat
# Kolom: 1 idx | 2 pend_acuan | 3 pend_pred | 4 pend_res | 5 et_acuan | 6 et_pred | 7 et_res
load "dok/gnuplot/umum.gp"
set output "dok/gbr/sebar_etilena.pdf"

set xlabel "Konsentrasi etilena acuan (ppm)"
set ylabel "Konsentrasi etilena prediksi (ppm)"
set xrange [0:22]
set yrange [-3:23]
set key top left

plot "dok/dat/residu_p3.dat" using 5:6 with points pt 7 ps 0.45 lc rgb "#265C91" title "Prediksi TinyMLP", \
     x ls 9 with lines title "Garis ideal y = x"
