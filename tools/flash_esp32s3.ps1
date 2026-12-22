# Skrip build, hitung SHA-256 biner, flash ke ESP32-S3 (COM14, 16 MB), dan rekam CSV serial.
param(
    [string]$Port = "COM14",
    [switch]$SkipBuild,
    [switch]$SkipCapture
)
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$fwDir = Join-Path $root "firmware"
$targetDir = "C:\t"
$binPath = Join-Path $targetDir "xtensa-esp32s3-espidf\release\iot5_firmware"

if (-not $SkipBuild) {
    Write-Host "=== [1/3] Kompilasi silang firmware Rust -> xtensa-esp32s3-espidf (release, target=$targetDir) ==="
    $clangBin = Join-Path $env:USERPROFILE ".rustup\toolchains\esp\xtensa-esp32-elf-clang\esp-clang\bin"
    $gccBin = Join-Path $env:USERPROFILE ".rustup\toolchains\esp\xtensa-esp-elf\bin"
    $env:LIBCLANG_PATH = $clangBin
    $env:PATH = "$gccBin;$clangBin;$env:PATH"
    $env:CARGO_TARGET_DIR = $targetDir

    $vsBatch = "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
    if (Test-Path $vsBatch) {
        cmd /c "`"$vsBatch`" >nul && cd /d `"$fwDir`" && cargo +esp build -Z build-std=std,panic_abort --target xtensa-esp32s3-espidf --features espidf --release"
    } else {
        Push-Location $fwDir
        try {
            cargo +esp build -Z build-std=std,panic_abort --target xtensa-esp32s3-espidf --features espidf --release
        } finally {
            Pop-Location
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "Kompilasi ESP32-S3 gagal (exit=$LASTEXITCODE)." }
}

if (-not (Test-Path $binPath)) {
    throw "Biner ESP32-S3 tidak ditemukan di $binPath"
}

$hash = (Get-FileHash -Path $binPath -Algorithm SHA256).Hash.ToLower()
$shaFile = Join-Path $root "hasil\firmware_esp32s3.sha256"
"$hash  firmware/target/xtensa-esp32s3-espidf/release/iot5_firmware" | Set-Content -Path $shaFile -Encoding UTF8
Write-Host "[sha256] Biner ESP32-S3: $hash -> hasil/firmware_esp32s3.sha256"

Write-Host "=== [2/3] Flashing ke ESP32-S3 pada $Port (Flash 16 MB, partisi A/B) ==="
Push-Location $fwDir
try {
    espflash flash --port $Port --flash-size 16mb --partition-table partisi.csv $binPath
    if ($LASTEXITCODE -ne 0) { throw "espflash gagal (exit=$LASTEXITCODE)." }
} finally {
    Pop-Location
}

if (-not $SkipCapture) {
    Write-Host "=== [3/3] Menangkap CSV hasil uji papan dari $Port ==="
    Push-Location $root
    try {
        & ".\.venv\Scripts\python.exe" tools/tangkap_serial_papan.py --port $Port
    } finally {
        Pop-Location
    }
}
