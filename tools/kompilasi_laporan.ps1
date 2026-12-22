# Skrip perintah tunggal untuk merender grafik gnuplot & mengompilasi dok/laporan.pdf
# Memenuhi ketentuan F4 (Bagian 2.1) dan butir 2 README (Bagian 15.2).
$ErrorActionPreference = "Stop"

if (-not (Get-Command gnuplot -ErrorAction SilentlyContinue)) {
    throw "gnuplot tidak ditemukan di PATH. Pasang gnuplot terlebih dahulu (mis. winget install Gnuplot.Gnuplot)."
}
if (-not (Get-Command pdflatex -ErrorAction SilentlyContinue)) {
    throw "pdflatex tidak ditemukan di PATH. Pasang MiKTeX atau TeX Live terlebih dahulu."
}

New-Item -ItemType Directory -Force -Path "dok/gbr" | Out-Null
foreach ($gp in @('skor_per_lipatan.gp','sebar_etilena.gp','sebar_co.gp','hist_residu_etilena.gp','waktu_inferensi_cdf.gp')) {
    Write-Host "[gnuplot] Merender dok/gnuplot/$gp ..."
    gnuplot "dok/gnuplot/$gp"
}

Push-Location dok
try {
    pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
    bibtex laporan
    pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
    pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex

    $errCount = (Select-String -Path laporan.log -Pattern '^!' -AllMatches).Count
    $citUndef = (Select-String -Path laporan.log -Pattern 'Citation.*undefined' -AllMatches).Count
    $refUndef = (Select-String -Path laporan.log -Pattern 'Reference.*undefined' -AllMatches).Count
    Write-Host "[verifikasi log] error=$errCount | citation_undefined=$citUndef | reference_undefined=$refUndef"
} finally {
    Pop-Location
}
