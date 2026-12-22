# Skrip build, hitung SHA-256 biner, simpan citra OTA .bin, flash ke ESP32-S3 (16 MB),
# dan (opsional) tangkap CSV serial.
#
# Kredensial Wi-Fi/MQTT dibaca otomatis dari `firmware/.env` (diabaikan .gitignore)
# sehingga tidak pernah ditulis ke kode sumber atau riwayat Git.
param(
    [string]$Port = "COM14",
    [string]$FwVersion = "",
    [string]$FwVersionCode = "",
    [string]$SaveOtaBin = "",
    [switch]$FailtestSelfTest,
    [switch]$FailtestBoot,
    [switch]$SkipBuild,
    [switch]$SkipFlash,
    [switch]$SkipCapture
)
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$fwDir = Join-Path $root "firmware"
$envFile = Join-Path $fwDir ".env"
$targetDir = "C:\t"
$binPath = Join-Path $targetDir "xtensa-esp32s3-espidf\release\iot5_firmware"

# Muat variabel lokal dari firmware/.env bila ada (tanpa mencetak rahasia)
$kunciDiizinkan = @(
    "WIFI_SSID", "WIFI_PASSWORD",
    "MQTT_BROKER_URI", "MQTT_USERNAME", "MQTT_PASSWORD",
    "IOT5_TENANT", "IOT5_DEVICE_ID",
    "IOT5_FW_VERSION", "IOT5_FW_VERSION_CODE",
    "IOT5_REPLAY_INTERVAL_MS", "IOT5_REPLAY_MAKS_PESAN", "IOT5_KIRIM_RAW"
)
if (Test-Path $envFile) {
    Write-Host "[env] Memuat konfigurasi lokal dari firmware/.env (kredensial tidak dicetak)"
    foreach ($baris in Get-Content $envFile) {
        $t = $baris.Trim()
        if ($t -eq "" -or $t.StartsWith("#")) { continue }
        $idx = $t.IndexOf("=")
        if ($idx -le 0) { continue }
        $k = $t.Substring(0, $idx).Trim()
        $v = $t.Substring($idx + 1).Trim()
        if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
            $v = $v.Substring(1, $v.Length - 2)
        }
        if ($kunciDiizinkan -contains $k -and $v -ne "") {
            [System.Environment]::SetEnvironmentVariable($k, $v, "Process")
        }
    }
} else {
    Write-Host "[env] firmware/.env tidak ditemukan -> mode offline serial M4 (atau pakai env shell)."
}

# Override versi firmware bila diberikan via argumen CLI (mis. untuk build OTA v0.2.0)
if ($FwVersion -ne "") { $env:IOT5_FW_VERSION = $FwVersion }
if ($FwVersionCode -ne "") { $env:IOT5_FW_VERSION_CODE = $FwVersionCode }

$fitur = @("espidf")
if ($FailtestSelfTest) { $fitur += "failtest_selftest" }
if ($FailtestBoot) { $fitur += "failtest_boot" }
$fiturArg = ($fitur -join ",")

if (-not $SkipBuild) {
    $ssidInfo = if ($env:WIFI_SSID) { "TERKONFIGURASI (mode M5/M6 Wi-Fi+MQTT+OTA)" } else { "KOSONG (mode M4 offline serial)" }
    $verInfo = if ($env:IOT5_FW_VERSION) { $env:IOT5_FW_VERSION } else { "0.1.0" }
    Write-Host "=== [1/3] Kompilasi silang ESP32-S3 (fitur=$fiturArg, versi=$verInfo, wifi=$ssidInfo) ==="
    $espressifGcc = Join-Path $env:USERPROFILE ".espressif\tools\xtensa-esp-elf\esp-13.2.0_20240530\xtensa-esp-elf\bin"
    $clangBin = Join-Path $env:USERPROFILE ".rustup\toolchains\esp\xtensa-esp32-elf-clang\esp-clang\bin"
    $env:LIBCLANG_PATH = $clangBin
    $env:PATH = "$espressifGcc;$clangBin;$env:PATH"
    $env:CARGO_TARGET_DIR = $targetDir

    Push-Location $fwDir
    try {
        cargo +esp build -Z build-std=std,panic_abort --target xtensa-esp32s3-espidf --features $fiturArg --release
        if ($LASTEXITCODE -ne 0) { throw "Kompilasi ESP32-S3 gagal (exit=$LASTEXITCODE)." }
    } finally {
        Pop-Location
    }
}

if (-not (Test-Path $binPath)) {
    throw "Biner ELF ESP32-S3 tidak ditemukan di $binPath"
}

$hashElf = (Get-FileHash -Path $binPath -Algorithm SHA256).Hash.ToLower()
$shaFile = Join-Path $root "hasil\firmware_esp32s3.sha256"
"$hashElf  firmware/target/xtensa-esp32s3-espidf/release/iot5_firmware" | Set-Content -Path $shaFile -Encoding UTF8
Write-Host "[sha256] ELF ESP32-S3: $hashElf -> hasil/firmware_esp32s3.sha256"

if ($SaveOtaBin -ne "") {
    $otaBinFull = if ([System.IO.Path]::IsPathRooted($SaveOtaBin)) { $SaveOtaBin } else { Join-Path $root $SaveOtaBin }
    $otaDir = Split-Path -Parent $otaBinFull
    if ($otaDir -and -not (Test-Path $otaDir)) { New-Item -ItemType Directory -Path $otaDir -Force | Out-Null }
    Write-Host "=== [OTA] Mengekspor citra aplikasi mentah .bin (magic 0xE9) -> $otaBinFull ==="
    espflash save-image --chip esp32s3 --flash-size 16mb $binPath $otaBinFull
    if ($LASTEXITCODE -ne 0) { throw "espflash save-image gagal (exit=$LASTEXITCODE)." }
    $hashOta = (Get-FileHash -Path $otaBinFull -Algorithm SHA256).Hash.ToLower()
    $sizeOta = (Get-Item $otaBinFull).Length
    $otaShaPath = "$otaBinFull.sha256"
    "$hashOta  $(Split-Path -Leaf $otaBinFull)" | Set-Content -Path $otaShaPath -Encoding UTF8
    Write-Host "[OTA] Ukuran citra .bin : $sizeOta byte"
    Write-Host "[OTA] SHA-256 citra .bin: $hashOta -> $otaShaPath"
}

if (-not $SkipFlash) {
    $bootloaderBin = Get-ChildItem (Join-Path $targetDir "xtensa-esp32s3-espidf\release\build\esp-idf-sys-*\out\build\bootloader\bootloader.bin") -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
    Write-Host "=== [2/3] Flashing ke ESP32-S3 pada $Port (Flash 16 MB, partisi A/B, rollback bootloader) ==="
    Push-Location $fwDir
    try {
        if ($bootloaderBin) {
            Write-Host "[bootloader] Memakai bootloader ESP-IDF hasil kompilasi (CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y): $bootloaderBin"
            espflash flash --port $Port --flash-size 16mb --bootloader $bootloaderBin --partition-table partisi.csv $binPath
        } else {
            espflash flash --port $Port --flash-size 16mb --partition-table partisi.csv $binPath
        }
        if ($LASTEXITCODE -ne 0) { throw "espflash gagal (exit=$LASTEXITCODE)." }
    } finally {
        Pop-Location
    }
}

if (-not $SkipCapture -and -not $SkipFlash) {
    Write-Host "=== [3/3] Menangkap CSV hasil uji papan dari $Port ==="
    Push-Location $root
    try {
        & ".\.venv\Scripts\python.exe" tools/tangkap_serial_papan.py --port $Port
    } finally {
        Pop-Location
    }
}
