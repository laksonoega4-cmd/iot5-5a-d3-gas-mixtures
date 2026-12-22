# sebar_co.gp -- Diagram sebar prediksi vs acuan (CO, himpunan uji beku B5)
# Masukan: dok/dat/residu_p3.dat
# Kolom: 1 idx | 2 pend_acuan | 3 pend_pred | 4 pend_res | 5 et_acuan | 6 et_pred | 7 et_res
load "dok/gnuplot/umum.gp"
set output "dok/gbr/sebar_co.pdf"

set xlabel "Konsentrasi CO acuan (ppm)"
set ylabel "Konsentrasi CO prediksi (ppm)"
set xrange [0:560]
set yrange [-50:560]
set key top left

plot "dok/dat/residu_p3.dat" using 2:3 with points pt 5 ps 0.45 lc rgb "#964B00" title "Prediksi TinyMLP", \
     x ls 9 with lines title "Garis ideal y = x"
