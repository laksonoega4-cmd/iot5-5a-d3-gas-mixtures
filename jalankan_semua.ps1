# Skrip eksekusi rantai penuh Kelas 5A (Tugas P3 / Dataset D3)
# Kelompok 5A: Ega Laksono Putra, Irsyad Wiratama, Gigan Alfiandi Arka
# Pasangan 5C: Adrianta Fajar Surapramana, M Farel Alberto Firest
$ErrorActionPreference = "Stop"

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    throw "Virtual environment .venv belum ada. Buat dengan: python -m venv --system-site-packages .venv"
}

Write-Host "=== [1/8] Verifikasi SHA-256 & Kartu Data D3 (M1) ==="
& $py src/muat.py --config src/konfigurasi.yaml

Write-Host "=== [2/8] Uji unit anti-kebocoran & ekstraksi jendela bertahap (96 fitur) ==="
& $py src/praproses.py --uji-unit
& $py src/praproses.py --config src/konfigurasi.yaml

Write-Host "=== [3/8] Bekukan manifes himpunan uji sebelum penyetelan (T-VAL-02) ==="
if (-not (Test-Path "hasil/manifes_uji.json")) {
    & $py src/latih.py --config src/konfigurasi.yaml --bekukan-manifes
    if (Test-Path ".git") {
        git add hasil/manifes_uji.json hasil/manifes_uji.json.sha256
        git commit -m "chore(m3): bekukan manifes himpunan uji D3 sebelum penyetelan (T-VAL-02)"
    }
} else {
    Write-Host "[lewati] hasil/manifes_uji.json sudah dibekukan sebelumnya."
}

Write-Host "=== [4/8] Pelatihan dua jalan untuk bukti reproduktibilitas (T-VAL-04) ==="
& $py src/latih.py --config src/konfigurasi.yaml --jalankan-pelatihan --tag-keluaran utama
& $py src/latih.py --config src/konfigurasi.yaml --jalankan-pelatihan --tag-keluaran ulang

Write-Host "=== [5/8] Evaluasi, cek reproduktibilitas, & ekspor .dat gnuplot ==="
& $py src/evaluasi.py --metrik hasil/metrik_P3_utama.json --metrik-pembanding hasil/metrik_P3_ulang.json --kampanye-utama ethylene_CO

Write-Host "=== [6/8] Ekspor bobot deterministik ke Rust & buat 100 vektor acuan ==="
& $py tools/ekspor_bobot.py --config src/konfigurasi.yaml
& $py tools/buat_vektor_acuan.py --config src/konfigurasi.yaml

Write-Host "=== [7/8] Uji unit Rust & simulasi kesetaraan/latensi host ==="
$vsBatch = "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
$fwDir = (Resolve-Path "firmware").Path
if (Test-Path $vsBatch) {
    cmd /c "`"$vsBatch`" >nul && cd /d `"$fwDir`" && cargo test && cargo run -- simulasi_host_csv"
    if ($LASTEXITCODE -ne 0) { throw "Uji unit/simulasi Rust gagal (exit=$LASTEXITCODE)." }
} else {
    Push-Location firmware
    try {
        cargo test
        if ($LASTEXITCODE -ne 0) { throw "cargo test gagal (exit=$LASTEXITCODE)." }
        cargo run -- simulasi_host_csv
        if ($LASTEXITCODE -ne 0) { throw "cargo run gagal (exit=$LASTEXITCODE)." }
    } finally {
        Pop-Location
    }
}
if (Test-Path "hasil/waktu_inferensi.csv") {
    & $py src/evaluasi.py --latensi-csv hasil/waktu_inferensi.csv
} else {
    & $py src/evaluasi.py --latensi-csv hasil/waktu_inferensi_host.csv
}
& $py tools/bangkit_nilai_laporan.py

Write-Host "=== [8/8] Pemindaian kredensial & pembangkitan grafik/laporan ==="
& $py tools/pindai_kredensial.py

if (Test-Path "tools/bangkit_grafik_laporan.py") {
    & $py tools/bangkit_grafik_laporan.py
}

if (Get-Command gnuplot -ErrorAction SilentlyContinue) {
    foreach ($gp in @('skor_per_lipatan.gp','sebar_etilena.gp','sebar_co.gp','hist_residu_etilena.gp','waktu_inferensi_cdf.gp')) {
        gnuplot "dok/gnuplot/$gp"
    }
} else {
    Write-Host "[info] gnuplot belum terpasang; grafik publikasi dibangkitkan via Python (matplotlib)."
}

if (Get-Command pdflatex -ErrorAction SilentlyContinue) {
    Push-Location dok
    try {
        pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
        bibtex laporan
        pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
        pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
    } finally {
        Pop-Location
    }
} elseif (Test-Path "tools/bangkit_laporan_pdf.py") {
    Write-Host "[info] pdflatex belum terpasang; membangkitkan dok/laporan.pdf via tools/bangkit_laporan_pdf.py."
    & $py tools/bangkit_laporan_pdf.py
} else {
    Write-Host "[PERLU VERIFIKASI] pdflatex belum terpasang; dok/laporan.pdf belum dikompilasi."
}

Write-Host "=== Selesai! ==="
