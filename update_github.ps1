param(
    [string]$Pesan = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if ([string]::IsNullOrWhiteSpace($Pesan)) {
    $Pesan = "chore: perbarui proyek $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
}

# Pastikan remote origin sudah terpasang
$remotes = git remote
if ($LASTEXITCODE -ne 0) {
    throw "Gagal membaca daftar remote Git."
}
if (-not ($remotes -contains "origin")) {
    throw "Remote 'origin' belum terpasang. Jalankan: git remote add origin <URL_REPO>"
}

Write-Host "=== [1/4] Menambahkan perubahan ==="
git add -A
if ($LASTEXITCODE -ne 0) {
    throw "git add gagal (exit=$LASTEXITCODE)."
}

Write-Host "=== [2/4] Pemeriksaan berkas sensitif ==="
$stagedFiles = git diff --cached --name-only
if ($LASTEXITCODE -ne 0) {
    throw "Gagal memeriksa berkas ter-stage."
}

$polaSensitif = "(^|/)(\.env|rahasia\.yaml|secrets\.rs)$|\.(bin|pem|key)$"
$temuanSensitif = $stagedFiles | Where-Object { $_ -match $polaSensitif }
if ($temuanSensitif) {
    Write-Host "DITOLAK! Berkas sensitif terdeteksi di staging:" -ForegroundColor Red
    $temuanSensitif | ForEach-Object { Write-Host " - $_" -ForegroundColor Red }
    git reset
    throw "Staging dibatalkan demi keamanan."
}

Write-Host "=== [3/4] Commit perubahan ==="
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git commit -m $Pesan
    if ($LASTEXITCODE -ne 0) {
        throw "git commit gagal (exit=$LASTEXITCODE)."
    }
} else {
    Write-Host "Tidak ada perubahan baru untuk di-commit."
}

Write-Host "=== [4/4] Push ke GitHub (origin main) ==="
git push origin main
if ($LASTEXITCODE -ne 0) {
    throw "git push gagal (exit=$LASTEXITCODE)."
}

Write-Host "=== Selesai! Commit terakhir ===" -ForegroundColor Green
git log -1 --oneline
