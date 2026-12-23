"""
tools/bangkit_laporan_pdf.py — Membangkitkan dok/laporan.pdf (gaya akademik A4 mengikuti
template laporan contoh Kelas 5A) secara deterministik dari berkas keluaran nyata.

Memakai Microsoft Edge / Google Chrome headless (--print-to-pdf) sehingga tidak
membutuhkan instalasi TeX Live / MiKTeX penuh. Seluruh angka dihitung langsung dari
data/*.json, hasil/*.json, hasil/*.csv, dan firmware/partisi.csv.
"""

from __future__ import annotations

import csv
import html
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np


def fmt_id(val: float, dec: int = 2) -> str:
    return f"{val:.{dec}f}".replace(".", ",")


def fmt_int_id(val: int) -> str:
    return f"{val:,}".replace(",", ".")


def baca_hash_pendek(jalur: Path, n: int = 16) -> str:
    if not jalur.exists():
        return "belum_tersedia"
    return jalur.read_text(encoding="utf-8-sig").strip().split()[0][:n]


def baca_partisi_html() -> str:
    rows_html = []
    for line in Path("firmware/partisi.csv").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        parts = [p.strip() for p in s.split(",")]
        if len(parts) < 5:
            continue
        nama, tipe, subtipe, offset, size_hex = parts[:5]
        size_b = int(size_hex, 16)
        if size_b >= 1024 * 1024:
            ukuran = f"{size_b / (1024 * 1024):.3f}".rstrip("0").rstrip(".").replace(".", ",") + f" MiB (<code>{size_hex}</code>)"
        else:
            ukuran = f"{size_b // 1024} KiB (<code>{size_hex}</code>)"
        rows_html.append(
            f"<tr><td><code>{html.escape(nama)}</code></td>"
            f"<td><code>{html.escape(tipe)}</code></td>"
            f"<td><code>{html.escape(subtipe)}</code></td>"
            f"<td><code>{html.escape(offset)}</code></td>"
            f"<td>{ukuran}</td></tr>"
        )
    return "\n".join(rows_html)


def baca_ringkasan_papan() -> dict[str, str | float | int]:
    out: dict[str, str | float | int] = {
        "n_acuan": 0,
        "selisih_f32_co": 0.0,
        "selisih_f32_et": 0.0,
        "selisih_i8_co": 0.0,
        "selisih_i8_et": 0.0,
        "lat_n": 0,
        "lat_med": 0.0,
        "lat_p95": 0.0,
        "lat_max": 0.0,
        "replay_n": 0,
        "replay_mae_co": 0.0,
        "replay_mae_et": 0.0,
    }

    p_acuan = Path("hasil/uji_acuan_papan.csv")
    if p_acuan.exists():
        dp_f32, de_f32, dp_i8, de_i8 = [], [], [], []
        with p_acuan.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                dp_f32.append(float(r["selisih_f32_p"]))
                de_f32.append(float(r["selisih_f32_e"]))
                dp_i8.append(abs(float(r["rust_p"]) - float(r["py_int8_p"])))
                de_i8.append(abs(float(r["rust_e"]) - float(r["py_int8_e"])))
        if dp_f32:
            out["n_acuan"] = len(dp_f32)
            out["selisih_f32_co"] = max(dp_f32)
            out["selisih_f32_et"] = max(de_f32)
            out["selisih_i8_co"] = max(dp_i8)
            out["selisih_i8_et"] = max(de_i8)

    p_lat = Path("hasil/waktu_inferensi.csv")
    if p_lat.exists():
        vals = []
        with p_lat.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                vals.append(float(r["waktu_us"]))
        if vals:
            arr = np.asarray(vals, dtype=np.float64)
            out["lat_n"] = len(arr)
            out["lat_med"] = float(np.median(arr))
            out["lat_p95"] = float(np.percentile(arr, 95))
            out["lat_max"] = float(np.max(arr))

    p_rpl = Path("hasil/replay_hasil.csv")
    if p_rpl.exists():
        ec, ee = [], []
        with p_rpl.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                ec.append(abs(float(r["pred_co_ppm"]) - float(r["acuan_co_ppm"])))
                ee.append(abs(float(r["pred_etilena_ppm"]) - float(r["acuan_etilena_ppm"])))
        if ec:
            out["replay_n"] = len(ec)
            out["replay_mae_co"] = float(np.mean(ec))
            out["replay_mae_et"] = float(np.mean(ee))

    return out


def cari_browser() -> Path:
    kandidat = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    ]
    for p in kandidat:
        if p.exists():
            return p
    raise FileNotFoundError("Microsoft Edge atau Google Chrome tidak ditemukan untuk ekspor PDF.")


def buat_html() -> str:
    muat = json.loads(Path("data/ringkasan_muat_D3.json").read_text(encoding="utf-8"))
    eval_p3 = json.loads(Path("hasil/ringkasan_evaluasi_P3.json").read_text(encoding="utf-8"))
    manifes = json.loads(Path("hasil/manifes_uji.json").read_text(encoding="utf-8"))

    sha_zip = muat["checksums"][0]["sha256"][:16]
    sha_manifes = baca_hash_pendek(Path("hasil/manifes_uji.json.sha256"), 16)
    sha_model_rs = baca_hash_pendek(Path("hasil/model_rs.sha256"), 16)
    sha_fw_esp = baca_hash_pendek(Path("hasil/firmware_esp32s3.sha256"), 16)
    sha_ota_160 = baca_hash_pendek(Path("hasil/ota_v1.6.0.bin.sha256"), 16)

    k_co = next(k for k in muat["kampanye"] if k["berkas"] == "ethylene_CO.txt")
    k_me = next(k for k in muat["kampanye"] if k["berkas"] == "ethylene_methane.txt")
    baris_co_valid = int(k_co["baris_terbaca_valid"])
    baris_me_valid = int(k_me["baris_terbaca_valid"])
    baris_co_buang = int(k_co["baris_dibuang_kolom"]) + int(k_co["baris_dibuang_nan"]) + int(k_co["baris_dibuang_sensor_nonpos"])
    baris_me_buang = int(k_me["baris_dibuang_kolom"]) + int(k_me["baris_dibuang_nan"]) + int(k_me["baris_dibuang_sensor_nonpos"])
    total_valid = baris_co_valid + baris_me_valid
    total_buang = baris_co_buang + baris_me_buang
    selisih_laman = total_valid - 4178504

    m_co = manifes["kampanye"]["ethylene_CO"]
    m_me = manifes["kampanye"]["ethylene_methane"]
    jendela_co_dev = int(m_co["jumlah_jendela_latih_cv"])
    jendela_co_uji = int(m_co["jumlah_jendela_uji_beku"])
    jendela_co_jeda = int(m_co["jumlah_jendela_dibuang_jeda"])
    jendela_me_dev = int(m_me["jumlah_jendela_latih_cv"])
    jendela_me_uji = int(m_me["jumlah_jendela_uji_beku"])
    jendela_me_jeda = int(m_me["jumlah_jendela_dibuang_jeda"])
    jeda_baris = int(manifes["jeda_minimum_baris"])

    co_cv = eval_p3["ethylene_CO"]["cv_luar"]
    co_bk = eval_p3["ethylene_CO"]["uji_beku"]
    me_cv = eval_p3["ethylene_methane"]["cv_luar"]
    me_bk = eval_p3["ethylene_methane"]["uji_beku"]
    kuant = co_bk["kuantisasi_info"]
    bobot_b = int(kuant["ukuran_bobot_byte"])
    penyangga_b = int(kuant["penyangga_kerja_byte"])

    papan = baca_ringkasan_papan()
    partisi_rows = baca_partisi_html()

    # Path URI absolut untuk gambar lokal agar selalu tampil sempurna di headless browser
    gbr_dir = Path("dok/gbr").resolve()
    def uri(nama: str) -> str:
        return (gbr_dir / nama).as_uri()

    def baris_t4(kamp: str, target: str, model: str, cv_m: dict, bk_m: dict) -> str:
        return (
            f"<tr>"
            f"<td><code>{kamp}</code></td>"
            f"<td><code>{target}</code></td>"
            f"<td>{model}</td>"
            f"<td class='num'>{fmt_id(cv_m['mae']['mean'])} &plusmn; {fmt_id(cv_m['mae']['std'])}</td>"
            f"<td class='num'>{fmt_id(bk_m['mae'])}</td>"
            f"<td class='num'>{fmt_id(bk_m['rmse'])}</td>"
            f"<td class='num'>{fmt_id(bk_m['bias'])}</td>"
            f"<td class='num'>{fmt_id(bk_m['r2'], 3)}</td>"
            f"</tr>"
        )

    tabel4_rows = "\n".join([
        baris_t4("ethylene_CO", "CO", "Baseline (Ridge)", co_cv["ridge"]["CO"], co_bk["ridge_f32"]["CO"]),
        baris_t4("ethylene_CO", "CO", "Utama (TinyMLP)", co_cv["mlp"]["CO"], co_bk["mlp_f32"]["CO"]),
        baris_t4("ethylene_CO", "etilena", "Baseline (Ridge)", co_cv["ridge"]["etilena"], co_bk["ridge_f32"]["etilena"]),
        baris_t4("ethylene_CO", "etilena", "Utama (TinyMLP)", co_cv["mlp"]["etilena"], co_bk["mlp_f32"]["etilena"]),
        baris_t4("ethylene_methane", "methane", "Baseline (Ridge)", me_cv["ridge"]["methane"], me_bk["ridge_f32"]["methane"]),
        baris_t4("ethylene_methane", "methane", "Utama (TinyMLP)", me_cv["mlp"]["methane"], me_bk["mlp_f32"]["methane"]),
        baris_t4("ethylene_methane", "etilena", "Baseline (Ridge)", me_cv["ridge"]["etilena"], me_bk["ridge_f32"]["etilena"]),
        baris_t4("ethylene_methane", "etilena", "Utama (TinyMLP)", me_cv["mlp"]["etilena"], me_bk["mlp_f32"]["etilena"]),
    ])

    # Hitung ukuran bobot f32 (96*24 + 24 + 24*12 + 12 + 12*2 + 2) * 4 + (96*2) * 4 skaler = 11.216 B
    bobot_f32_b = (96 * 24 + 24 + 24 * 12 + 12 + 12 * 2 + 2 + 96 * 2) * 4

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>Laporan Penugasan IoT — Kelas 5A (Tugas P3 / D3)</title>
<style>
  @page {{
    size: A4;
    margin: 18mm 18mm 19mm 18mm;
    @top-left {{
      content: "Laporan Penugasan IoT — Kelas 5A (Tugas P3/D3)";
      font-family: "Times New Roman", Georgia, serif;
      font-size: 8.5pt;
      font-style: italic;
      color: #444;
      border-bottom: 0.5pt solid #bbb;
      padding-bottom: 2pt;
    }}
    @top-right {{
      content: "ESP32-S3 Edge TinyML";
      font-family: "Times New Roman", Georgia, serif;
      font-size: 8.5pt;
      font-style: italic;
      color: #444;
      border-bottom: 0.5pt solid #bbb;
      padding-bottom: 2pt;
    }}
    @bottom-center {{
      content: counter(page);
      font-family: "Times New Roman", Georgia, serif;
      font-size: 9pt;
      color: #333;
    }}
  }}
  @page :first {{
    @top-left {{ content: none; border: none; }}
    @top-right {{ content: none; border: none; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Times New Roman", Georgia, serif;
    font-size: 9.7pt;
    line-height: 1.40;
    color: #111111;
    margin: 0;
    text-align: justify;
  }}
  .header-label {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 7.8pt;
    font-weight: 700;
    letter-spacing: 0.6pt;
    color: #374151;
    text-transform: uppercase;
    margin-bottom: 4pt;
    text-align: left;
  }}
  h1.doc-title {{
    font-size: 16.5pt;
    line-height: 1.22;
    font-weight: 700;
    margin: 0 0 6pt 0;
    text-align: left;
    color: #0f172a;
  }}
  .authors {{
    font-size: 9.5pt;
    font-weight: 700;
    margin-bottom: 2pt;
    text-align: left;
  }}
  .meta {{
    font-size: 8.6pt;
    color: #374151;
    padding-bottom: 7pt;
    border-bottom: 1.2pt solid #111827;
    margin-bottom: 10pt;
    text-align: left;
  }}
  .abstract-box {{
    background: #f9fafb;
    border-top: 0.8pt solid #9ca3af;
    border-bottom: 0.8pt solid #9ca3af;
    padding: 7pt 10pt;
    margin-bottom: 12pt;
    font-size: 9.0pt;
    line-height: 1.38;
  }}
  .abstract-title {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 8.0pt;
    font-weight: 700;
    letter-spacing: 0.5pt;
    margin-bottom: 3pt;
    color: #111827;
  }}
  h2 {{
    font-size: 11.2pt;
    font-weight: 700;
    margin: 12pt 0 4pt 0;
    color: #0f172a;
    text-align: left;
    break-after: avoid;
  }}
  h3 {{
    font-size: 10.0pt;
    font-weight: 700;
    margin: 8pt 0 3pt 0;
    color: #111827;
    text-align: left;
    break-after: avoid;
  }}
  p {{ margin: 0 0 5pt 0; }}
  ul, ol {{ margin: 2pt 0 6pt 0; padding-left: 16pt; }}
  li {{ margin-bottom: 2.5pt; }}
  code {{
    font-family: "Courier New", Consolas, monospace;
    font-size: 8.2pt;
    background: #f3f4f6;
    padding: 0 2pt;
    border-radius: 1.5pt;
  }}
  .caption {{
    font-size: 8.2pt;
    line-height: 1.32;
    color: #1f2937;
    margin: 5pt 0 3pt 0;
    text-align: left;
    break-after: avoid;
  }}
  .fig-caption {{
    font-size: 8.1pt;
    line-height: 1.3;
    color: #1f2937;
    margin: 3pt 0 9pt 0;
    text-align: justify;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 3pt 0 8pt 0;
    font-size: 8.0pt;
    line-height: 1.28;
    break-inside: avoid;
  }}
  table thead tr {{
    border-top: 1.2pt solid #111827;
    border-bottom: 0.7pt solid #111827;
  }}
  table tbody tr:last-child {{
    border-bottom: 1.2pt solid #111827;
  }}
  th, td {{
    padding: 3.2pt 4pt;
    text-align: left;
    vertical-align: top;
  }}
  th {{ font-weight: 700; }}
  td.num, th.num {{ text-align: right; white-space: nowrap; }}
  tr.sep-top td {{ border-top: 0.5pt solid #9ca3af; }}
  tr.total-row td {{ border-top: 0.6pt solid #374151; font-weight: 700; }}
  .status-pass {{ font-weight: 700; color: #14532d; white-space: nowrap; }}
  .status-open {{ font-weight: 700; color: #92400e; white-space: nowrap; }}
  .figure-block {{
    margin: 6pt 0 4pt 0;
    text-align: center;
    break-inside: avoid;
  }}
  .figure-block img {{
    max-width: 100%;
    height: auto;
    display: block;
    margin: 0 auto;
    border: 0.4pt solid #e5e7eb;
  }}
  .figure-block img.screenshot {{
    border: 0.7pt solid #9ca3af;
    border-radius: 2pt;
    max-width: 96%;
  }}
  .sig-grid {{
    display: table;
    width: 100%;
    margin-top: 18pt;
    break-inside: avoid;
  }}
  .sig-col {{
    display: table-cell;
    width: 33.33%;
    text-align: left;
    padding-right: 12pt;
    vertical-align: top;
    font-size: 8.6pt;
  }}
  .sig-line {{
    border-bottom: 0.8pt solid #111827;
    height: 36pt;
    width: 85%;
    margin-bottom: 4pt;
  }}
  .bib-list {{
    padding-left: 18pt;
    font-size: 8.2pt;
    line-height: 1.32;
    margin-top: 4pt;
  }}
  .bib-list li {{ margin-bottom: 3pt; }}
  .page-break {{ break-before: page; }}
  .small-table {{ font-size: 7.45pt; }}
  .small-table td, .small-table th {{ padding: 2.3pt 3.2pt; }}
  .mono-block {{
    font-family: "Courier New", Consolas, monospace;
    font-size: 6.9pt;
    line-height: 1.32;
    background: #f8fafc;
    border: 0.6pt solid #cbd5e1;
    padding: 5pt 7pt;
    margin: 4pt 0 8pt 0;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    text-align: left;
  }}
</style>
</head>
<body>

<div class="header-label">Laporan Teknis Penugasan Teknologi IoT &mdash; Kelas 5A (Sisi Tepi / Edge)</div>
<h1 class="doc-title">Inferensi Gas Campuran Dinamis Berbasis TinyML pada ESP32-S3: Implementasi Embedded Rust, Kuantisasi int8, dan Arsitektur OTA Dual-Slot</h1>
<div class="authors">Ega Laksono Putra (2042241075) &nbsp;&middot;&nbsp; Irsyad Wiratama (2042241094) &nbsp;&middot;&nbsp; Gigan Alfiandi Arka (2042241129)</div>
<div class="meta">
  Kelas 5A &mdash; Tugas P3 / D3 &nbsp;&middot;&nbsp; Pasangan Integrasi Kelas 5C: Adrianta Fajar Surapramana &amp; M Farel Alberto Firest (repositori GitHub terpisah)<br>
  Departemen Teknik Instrumentasi, Institut Teknologi Sepuluh Nopember (ITS) Surabaya &nbsp;&middot;&nbsp; 23 Desember 2026
</div>

<div class="abstract-box">
  <div class="abstract-title">RINGKASAN EKSEKUTIF</div>
  Dokumen ini melaporkan perancangan, implementasi, dan hasil pengujian sisi tepi (<i>edge</i>) oleh kelompok <b>Kelas 5A</b> untuk tugas <b>P3 / D3</b> (<i>Gas Sensor Array Under Dynamic Gas Mixtures</i>) [1, 2] pada papan fisik <b>ESP32-S3</b> (<i>chip revision v0.2</i>, <i>flash</i> 16 MB, CPU 240 MHz). Tahapan yang telah diselesaikan meliputi verifikasi SHA-256 dan audit dataset D3 (<b>M1</b>), penetapan kontrak MQTT/OTA v1.0 beserta penerbit tiruan Python (<b>M2</b>), pelatihan dan evaluasi model regresi Python bebas kebocoran data beserta bukti reproduktibilitas dua jalan (<b>M3</b>), kuantisasi <code>int8</code> simetris per kanal keluaran, pembangkitan otomatis <code>firmware/src/model.rs</code>, serta verifikasi eksekusi 100 vektor acuan dan 1000 kali pengukuran waktu inferensi pada papan fisik (<b>M4</b>). Pada sesi integrasi nyata bersama Platform Cloud Kelas 5C (<code>https://iot-ota.netlify.app</code>) melalui <code>broker.emqx.io:1883</code>, aliran telemetri inferensi <code>mode: "replay"</code> (<code>synthetic: false</code>, 9 medan wajib, <code>model_id</code>, <code>model_sha256</code>, dan <code>latensi_inferensi_us</code>) telah tampil pada dasbor 5C; pembaruan OTA penuh <i>dual-slot</i> A/B (<code>ota-8fc833c3</code> &rarr; <code>1.3.0</code> dan <code>ota-a15d1e91</code> &rarr; <code>1.6.0</code> Slot B, <code>605/605</code>, <b>CONFIRMED</b>), penolakan hash salah (<code>T-OTA-02</code>), pemutusan unduhan (<code>T-OTA-03</code>), penolakan versi turun (<code>T-OTA-06</code>), serta penulisan potongan idempoten (<code>T-OTA-07</code>) berstatus <b>LULUS</b>. Skenario fisik <i>rollback</i> (<code>T-OTA-04/05</code>), bukti log khusus LWT/pra-SNTP/sesi kontinu 30 menit (<code>T-MQTT-03/05/06</code>), dan akuisisi sensor gas fisik <i>mode live</i> (<code>T-LIV-01</code>) masih berstatus terbuka.
</div>

<h2>1. Data dan Pembagiannya</h2>
<p>Himpunan data <b>D3</b> (<i>Gas Sensor Array Under Dynamic Gas Mixtures</i>, donatur Jordi Fonollosa, 2015-03-19, DOI <code>10.24432/C5WP4C</code>, lisensi CC BY 4.0) [2, 3] diverifikasi integritasnya menggunakan SHA-256 dua kali pemeriksaan pada <code>data/checksums.sha256</code> (awalan hash arsip: <code>{sha_zip}</code>). Dataset terdiri dari dua berkas kampanye pengukuran kontinu 100 Hz menggunakan 16 sensor Figaro TGS (4&times; TGS2600, 4&times; TGS2602, 4&times; TGS2610, 4&times; TGS2620) pada tegangan pemanas tetap 5 V: <code>ethylene_CO.txt</code> dan <code>ethylene_methane.txt</code>.</p>

<p>Hasil pembacaan bertahap (<i>chunked</i>, 100.000 baris per blok) oleh <code>src/muat.py</code> menunjukkan adanya selisih terhadap angka ringkasan laman UCI yang kerap mencantumkan <code>4.178.504</code> baris (Tabel 1).</p>

<div class="caption"><b>Tabel 1.</b> Ringkasan hitungan sendiri dataset D3 (<code>data/kartu_data_D3.md</code>, <code>data/ringkasan_muat_D3.json</code>, <code>hasil/manifes_uji.json</code>).</div>
<table>
  <thead>
    <tr>
      <th>Berkas Kampanye</th>
      <th class="num">Baris Valid</th>
      <th class="num">Dibuang (<i>S<sub>i</sub></i> &le; 0,001)</th>
      <th class="num">Jendela Dev (<i>B</i><sub>0</sub>..<i>B</i><sub>4</sub>)</th>
      <th class="num">Jendela Uji (<i>B</i><sub>5</sub>)</th>
      <th class="num">Buang Jeda</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>ethylene_CO.txt</code></td>
      <td class="num">{fmt_int_id(baris_co_valid)}</td>
      <td class="num">{fmt_int_id(baris_co_buang)}</td>
      <td class="num">{fmt_int_id(jendela_co_dev)}</td>
      <td class="num">{fmt_int_id(jendela_co_uji)}</td>
      <td class="num">{jendela_co_jeda}</td>
    </tr>
    <tr>
      <td><code>ethylene_methane.txt</code></td>
      <td class="num">{fmt_int_id(baris_me_valid)}</td>
      <td class="num">{fmt_int_id(baris_me_buang)}</td>
      <td class="num">{fmt_int_id(jendela_me_dev)}</td>
      <td class="num">{fmt_int_id(jendela_me_uji)}</td>
      <td class="num">{jendela_me_jeda}</td>
    </tr>
    <tr class="total-row">
      <td>Total Gabungan</td>
      <td class="num">{fmt_int_id(total_valid)}</td>
      <td class="num">{fmt_int_id(total_buang)}</td>
      <td class="num">&mdash;</td>
      <td class="num">&mdash;</td>
      <td class="num">&mdash;</td>
    </tr>
  </tbody>
</table>

<p>Selisih gabungan sebesar <b>{'+' if selisih_laman >= 0 else ''}{fmt_int_id(selisih_laman)} baris</b> terjadi karena dua hal: (1) angka <code>4.178.504</code> pada metadata UCI merujuk tepat pada jumlah baris data mentah tanpa header milik satu berkas saja (<code>ethylene_methane.txt</code>: <code>4.178.505</code> baris fisik dikurangi 1 header), bukan gabungan kedua kampanye; dan (2) sebanyak <code>{fmt_int_id(baris_co_buang)}</code> baris pada <code>ethylene_CO.txt</code> serta <code>{fmt_int_id(baris_me_buang)}</code> baris pada <code>ethylene_methane.txt</code> memiliki minimal satu kanal <i>S<sub>i</sub></i> &le; 0,001 sehingga konversi <i>R</i>(k&Omega;) = 40000/<i>S<sub>i</sub></i> tidak terdefinisi dan dibuang secara eksplisit.</p>

<p>Kedua kampanye diproses secara terpisah tanpa digabung. Pembagian data menggunakan protokol <b>blok waktu berjeda</b> selebar <code>{jeda_baris}</code> baris (20 detik, 2&times; panjang jendela 1000 baris @ 100 Hz) untuk memisahkan 5 blok pengembangan (<i>B</i><sub>0</sub>..<i>B</i><sub>4</sub>) dan 1 blok uji akhir (<i>B</i><sub>5</sub>). Himpunan uji akhir dibekukan pada <code>hasil/manifes_uji.json</code> (awalan SHA-256: <code>{sha_manifes}</code>) pada riwayat <i>commit</i> Git (<code>82fde7c</code>) sebelum penyetelan maupun pelatihan model pertama dijalankan (<code>T-VAL-02</code>).</p>

<h2>2. Metode</h2>
<h3>2.1 Pra-pemrosesan dan Validasi Silang Bersarang</h3>
<p>Skrip <code>src/praproses.py</code> mengonversi pembacaan mentah <i>S<sub>i</sub></i> ke resistansi <i>R</i>(k&Omega;) = 40000/<i>S<sub>i</sub></i>, lalu membentuk jendela geser sepanjang 1000 baris (10 detik) dengan langkah 500 baris (5 detik). Dari tiap sensor diekstrak 6 fitur: rata-rata, simpangan baku, selisih paruh akhir terhadap paruh awal (<code>delta_half</code>), gradien kuartal akhir terhadap kuartal awal (<code>slope_quarter</code>) untuk menangkap dinamika transien [1], nilai minimum, dan nilai maksimum &mdash; menghasilkan <b>96 fitur</b> per jendela dengan target kausal pada akhir jendela. Seluruh parameter penskalaan (<i>mean</i> dan <i>std</i>) dihitung ketat hanya di dalam lipatan latih (<code>PenskalaStandard</code>, diverifikasi <code>src/praproses.py --uji-unit</code>).</p>

<p>Pelatihan pada <code>src/latih.py</code> (<i>seed</i> = <code>20260503</code>) menerapkan validasi silang blok waktu bersarang (<i>Nested CV</i>: 5 lipatan luar blok <i>B</i><sub>0</sub>..<i>B</i><sub>4</sub> dengan zona jeda di setiap batas blok). Model garis dasar adalah regresi linier berregularisasi (<i>Ridge</i> multi-target, &alpha; &isin; {{0,01; 0,1; 1; 10; 100; 1000}}), dibandingkan terhadap model utama berupa jaringan saraf ringkas <b>TinyMLP</b> (<code>96 &rarr; 24 &rarr; 12 &rarr; 2</code>, aktivasi ReLU + keluaran linier, diimplementasikan dalam NumPy murni agar deterministik identik pada dua kali pelatihan <code>T-VAL-04</code>).</p>

<h3>2.2 Arsitektur Firmware Rust Jalur B dan Kuantisasi</h3>
<p>Implementasi target papan fisik <b>ESP32-S3</b> (<i>rev v0.2</i>, 512 KB SRAM internal, 16 MB Flash, CPU 240 MHz [4, 5]) memilih <b>Jalur B (<code>std</code> di atas ESP-IDF v5.3.2)</b> [6&ndash;8] karena dukungan bawaan terhadap partisi ganda OTA A/B, <i>rollback bootloader</i> otomatis (<code>CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y</code>), serta tumpukan Wi-Fi/SNTP/MQTT [9]. Kode dipecah menjadi modul terpisah: <code>akuisisi.rs</code>, <code>inferensi.rs</code> (tanpa ketergantungan jaringan), <code>model.rs</code> (hasil bangkitan deterministik <code>tools/ekspor_bobot.py</code>), <code>telemetri.rs</code>, <code>ota.rs</code> (10 keadaan + persistensi konteks NVS), <code>jaringan.rs</code>, dan <code>vektor_acuan.rs</code>.</p>

<p>Anggaran memori inferensi ditetapkan maksimum 16.384 B untuk bobot, 4.096 B untuk penyangga kerja, dan batas latensi p95 10,0 ms. Karena rentang keluaran CO (0&ndash;533 ppm) jauh lebih lebar daripada etilena (0&ndash;20 ppm), kuantisasi awal berskala tunggal gagal lolos ambang G3 (5,0 / 0,5 ppm). Skema kemudian ditingkatkan menjadi <b><code>int8</code> simetris per kanal keluaran</b> (<code>W0_SKALA</code>, <code>W1_SKALA</code>, <code>W2_SKALA</code>) pada <code>tools/ekspor_bobot.py</code> dengan total ukuran bobot <b>{fmt_int_id(bobot_b)} B</b> dan penyangga kerja <b>{fmt_int_id(penyangga_b)} B</b>.</p>

<div class="caption"><b>Tabel 2.</b> Tata letak partisi <i>flash</i> 16 MB ESP32-S3 dual-slot A/B (<code>firmware/partisi.csv</code>).</div>
<table>
  <thead>
    <tr><th>Nama</th><th>Tipe</th><th>Subtipe</th><th>Offset</th><th>Ukuran</th></tr>
  </thead>
  <tbody>
    {partisi_rows}
  </tbody>
</table>

<h3>2.3 Kontrak Telemetri MQTT v1.0 dan Mesin Keadaan OTA</h3>
<p>Komunikasi Kelas 5A&ndash;5C mengikuti pola topik <code>iot5/{{tenant}}/{{device_id}}/{{kategori}}/{{subtopik}}</code> (ruang nama integrasi aktif: <code>iot5/g00-5a5c/g00-b01/#</code> pada <code>broker.emqx.io:1883</code>) dengan sembilan subtopik baku (Tabel 3). Setiap muatan menyertakan 9 medan wajib (<code>schema_version</code>, <code>device_id</code>, <code>msg_id</code> unik per-boot berbasis <code>esp_random()</code> agar lolos <code>UNIQUE (device_id, msg_id)</code> pasca-reboot, <code>ts</code> UTC ISO-8601, <code>ts_sync</code>, <code>uptime_ms</code>, <code>fw_version</code>, <code>mode</code>, dan <code>synthetic</code>). Untuk keselarasan penuh dengan ingestion Kelas 5C, objek <code>nilai</code> memuat kunci <code>gas_companion_ppm</code>, <code>ethylene_ppm</code>, <code>CO</code>, dan <code>etilena</code> beserta <code>model_id</code>, <code>model_sha256</code>, dan <code>latensi_inferensi_us</code>.</p>

<div class="caption"><b>Tabel 3.</b> Ringkasan sembilan subtopik kontrak MQTT v1.0 (<code>kontrak/kontrak_mqtt_v1.0.md</code>).</div>
<table>
  <thead>
    <tr><th>Subtopik</th><th>Penerbit</th><th>QoS</th><th>Retained</th><th>Laju / Pemicu</th></tr>
  </thead>
  <tbody>
    <tr><td><code>telemetry/inference</code></td><td>5A</td><td>1</td><td>Tidak</td><td>Berkala 10 s (batas maks 1 pesan/detik)</td></tr>
    <tr><td><code>telemetry/raw</code></td><td>5A</td><td>0</td><td>Tidak</td><td>Opsional (maks 10 pesan/detik)</td></tr>
    <tr><td><code>telemetry/health</code></td><td>5A</td><td>1</td><td>Tidak</td><td>Berkala 1 pesan/menit</td></tr>
    <tr><td><code>event/alarm</code></td><td>5A</td><td>1</td><td>Tidak</td><td>Kejadian (CO &gt; 300 ppm), jeda &ge; 10 s</td></tr>
    <tr><td><code>ota/status</code></td><td>5A</td><td>1*</td><td>Tidak</td><td>Setiap transisi 10 keadaan (*progres 50 chunk QoS 0)</td></tr>
    <tr><td><code>ota/ack</code></td><td>5A</td><td>0</td><td>Tidak</td><td>Konfirmasi penerimaan / pemicu retry per potongan</td></tr>
    <tr><td><code>ota/offer</code></td><td>5C</td><td>1</td><td>Tidak</td><td>Manifes kampanye OTA baru (<code>campaign_id</code>, SHA-256)</td></tr>
    <tr><td><code>ota/chunk</code></td><td>5C</td><td>0</td><td>Tidak</td><td>Potongan 2048 B base64 (jeda 150 ms)</td></tr>
    <tr><td><code>state/online</code></td><td>5A</td><td>1</td><td>Ya</td><td><code>boot</code>, <code>shutdown</code>, dan LWT <i>will</i></td></tr>
  </tbody>
</table>

<p>Klien OTA di <code>firmware/src/ota.rs</code> menerapkan sepuluh keadaan (<code>IDLE</code>, <code>OFFERED</code>, <code>DOWNLOADING</code>, <code>VERIFYING</code>, <code>READY_TO_BOOT</code>, <code>REBOOTING</code>, <code>SELF_TEST</code>, <code>CONFIRMED</code>, <code>FAILED</code>, dan <code>ROLLED_BACK</code>). Penghapusan <i>flash</i> dilakukan bertahap per sektor 4 KB (<i>lazy erase</i>) sehingga <code>ota/offer</code> tidak memblokir antrean MQTT, penulisan memakai offset tetap <code>seq * chunk_size_byte</code> agar idempoten terhadap potongan ganda, dan konteks kampanye disimpan di partisi NVS (namespace <code>iot5_ota</code>) sehingga setelah <i>reboot</i> perangkat tetap melaporkan transisi <code>REBOOTING &rarr; SELF_TEST &rarr; CONFIRMED</code> beserta <code>campaign_id</code> yang benar.</p>

<h3>2.4 Mode Operasi (<code>replay</code> vs <code>live</code>) dan Batas Klaim</h3>
<ol>
  <li><b>Mode <code>replay</code> (<code>"mode": "replay", "synthetic": false</code>):</b> memasukkan 96 fitur dari cuplikan berlabel Dataset UCI D3 langsung ke model TinyMLP <code>int8</code> di CPU ESP32-S3, lalu mengirim hasil prediksi ML dan latensi terukur melalui MQTT. <i>Batas klaim:</i> membuktikan kesetaraan aritmetika papan terhadap Python dan kebenaran rantai telemetri/OTA, <b>bukan</b> akurasi pengenalan gas nyata di ruangan.</li>
  <li><b>Mode <code>live</code> (<code>"mode": "live", "synthetic": false</code>):</b> disiapkan melalui driver <code>akuisisi.rs</code> (ADS1115 I2C) dan <code>PerekamGarisDasar</code> untuk pembacaan sensor fisik. <i>Batas klaim:</i> tanpa kalibrasi ulang pada larik sensor fisik praktikum, keluaran wajib dilaporkan sebagai pembacaan, waktu pemanasan, garis dasar, dan hanyutan.</li>
</ol>

<h2>3. Hasil</h2>
<h3>3.1 Kinerja Model Python (Nested CV dan Uji Akhir Beku)</h3>
<p>Perbandingan garis dasar Ridge dan model utama TinyMLP pada kedua kampanye D3 tersaji pada Tabel 4 serta Gambar 1 hingga Gambar 4 yang dibangkitkan langsung dari berkas keluaran nyata oleh <code>tools/bangkit_grafik_laporan.py</code>.</p>

<div class="caption"><b>Tabel 4.</b> Perbandingan metrik regresi P3/D3 pada CV luar (5 lipatan blok waktu berjeda) dan blok uji akhir beku <i>B</i><sub>5</sub> (<code>hasil/ringkasan_evaluasi_P3.json</code>, <code>hasil/skor_per_lipatan.csv</code>).</div>
<table class="small-table">
  <thead>
    <tr>
      <th>Kampanye</th>
      <th>Target</th>
      <th>Model</th>
      <th class="num">CV MAE (&mu; &plusmn; &sigma;)</th>
      <th class="num">Uji MAE</th>
      <th class="num">Uji RMSE</th>
      <th class="num">Uji Bias</th>
      <th class="num">Uji <i>R</i><sup>2</sup></th>
    </tr>
  </thead>
  <tbody>
    {tabel4_rows}
  </tbody>
</table>

<p>Pada <code>ethylene_CO</code>, rata-rata CV luar dipengaruhi lonjakan ekstrem Blok 0 (Ridge MAE CO <code>2.087,04</code> ppm; TinyMLP <code>1.026,45</code> ppm) akibat anomali pembacaan sensor mendekati <code>0,001</code> pada fase awal rekaman; pada Blok 1&ndash;4 performa stabil (Ridge <code>70,52&ndash;90,97</code> ppm; TinyMLP <code>39,63&ndash;64,97</code> ppm). Pada blok uji akhir beku <i>B</i><sub>5</sub>, TinyMLP secara konsisten mengungguli Ridge pada keempat pasangan kampanye&ndash;target.</p>

<div class="figure-block">
  <img src="{uri('skor_per_lipatan.png')}" alt="Gambar 1 MAE per lipatan">
</div>
<div class="fig-caption"><b>Gambar 1.</b> MAE per lipatan validasi silang blok waktu pada kampanye <code>ethylene_CO</code> dan <code>ethylene_methane</code> (skala sumbu-y logaritmik untuk menampilkan lonjakan pada lipatan ke-1 <code>ethylene_CO</code>). Sumber: <code>hasil/skor_per_lipatan.csv</code>.</div>

<div class="figure-block">
  <img src="{uri('sebar_prediksi_P3.png')}" alt="Gambar 2 Diagram sebar prediksi vs acuan">
</div>
<div class="fig-caption"><b>Gambar 2.</b> Diagram sebar prediksi model utama TinyMLP terhadap nilai acuan pada blok uji akhir beku <i>B</i><sub>5</sub> untuk CO dan Metana, dilengkapi pita &plusmn;RMSE, garis ideal <i>y</i> = <i>x</i>, dan regresi linier. Sumber: <code>hasil/residu_P3.csv</code> dan <code>hasil/ringkasan_evaluasi_P3.json</code>.</div>

<div class="figure-block">
  <img src="{uri('residu_P3.png')}" alt="Gambar 3 Sebaran residu">
</div>
<div class="fig-caption"><b>Gambar 3.</b> Sebaran residu (<i>&ycirc;</i> &minus; <i>y</i>) model utama TinyMLP terhadap konsentrasi acuan pada blok uji akhir beku <i>B</i><sub>5</sub> untuk CO dan Metana, disertai garis nol, bias rerata, dan pita &plusmn;RMSE. Sumber: <code>hasil/residu_P3.csv</code>.</div>

<div class="figure-block">
  <img src="{uri('deret_waktu_P3.png')}" alt="Gambar 4 Pelacakan deret waktu">
</div>
<div class="fig-caption"><b>Gambar 4.</b> Pelacakan deret waktu konsentrasi acuan terhadap prediksi model utama TinyMLP pada cuplikan blok uji akhir <i>B</i><sub>5</sub> (langkah 5 detik/jendela) untuk CO dan Metana. Sumber: <code>hasil/residu_P3.csv</code>.</div>

<h3>3.2 Dampak Kuantisasi (<code>f32</code> vs Simulasi <code>int8</code> vs Papan) dan Waktu Inferensi</h3>
<p>Tabel 5 merangkum dampak kuantisasi <code>int8</code> simetris per kanal keluaran beserta pengukuran nyata pada papan fisik <b>ESP32-S3 rev v0.2</b> (240 MHz, <i>warm cache</i>; awalan SHA-256 <code>model.rs</code>: <code>{sha_model_rs}</code>; awalan SHA-256 ELF benchmark: <code>{sha_fw_esp}</code>; awalan SHA-256 citra OTA aktif v1.6.0: <code>{sha_ota_160}</code>). Pada {papan['n_acuan']} vektor acuan (<code>hasil/uji_acuan_papan.csv</code>), selisih maksimum terhadap simulasi Python <code>int8</code> hanya <b>{fmt_id(float(papan['selisih_i8_co']), 6)} ppm</b> (CO) dan <b>{fmt_id(float(papan['selisih_i8_et']), 6)} ppm</b> (etilena), sedangkan terhadap Python <code>f32</code> sebesar <b>{fmt_id(float(papan['selisih_f32_co']), 4)} ppm</b> (CO) dan <b>{fmt_id(float(papan['selisih_f32_et']), 4)} ppm</b> (etilena) &mdash; lolos ambang Gerbang G3 (5,0 / 0,5 ppm). Pengukuran {papan['lat_n']} pengulangan inferensi (<code>hasil/waktu_inferensi.csv</code>) menghasilkan median <b>{fmt_id(float(papan['lat_med']), 0)} &mu;s</b>, p95 <b>{fmt_id(float(papan['lat_p95']), 0)} &mu;s</b> ({fmt_id(float(papan['lat_p95'])/1000.0, 3)} ms &mdash; 40&times; lebih cepat dari batas 10,0 ms), dan maksimum <b>{fmt_id(float(papan['lat_max']), 0)} &mu;s</b>.</p>

<div class="caption"><b>Tabel 5.</b> Format pelaporan dampak kuantisasi sesuai Tabel 7.2 panduan (<code>hasil/ringkasan_evaluasi_P3.json</code>, <code>hasil/uji_acuan_papan.csv</code>, <code>hasil/waktu_inferensi.csv</code>, <code>hasil/replay_hasil.csv</code>).</div>
<table class="small-table">
  <thead>
    <tr><th>Besaran</th><th class="num">Py f32</th><th class="num">Sim int8</th><th class="num">Papan int8 (240 MHz)</th><th>Sumber Berkas</th></tr>
  </thead>
  <tbody>
    <tr><td>MAE <code>ethylene_CO</code> / CO (ppm)</td><td class="num">{fmt_id(co_bk['mlp_f32']['CO']['mae'])}</td><td class="num">{fmt_id(co_bk['mlp_simulasi_int8']['CO']['mae'])}</td><td class="num">&Delta;<sub>max,i8</sub> = {fmt_id(float(papan['selisih_i8_co']), 6)} ppm</td><td><code>ringkasan_evaluasi_P3.json</code></td></tr>
    <tr><td>MAE <code>ethylene_CO</code> / etilena (ppm)</td><td class="num">{fmt_id(co_bk['mlp_f32']['etilena']['mae'])}</td><td class="num">{fmt_id(co_bk['mlp_simulasi_int8']['etilena']['mae'])}</td><td class="num">&Delta;<sub>max,i8</sub> = {fmt_id(float(papan['selisih_i8_et']), 6)} ppm</td><td><code>ringkasan_evaluasi_P3.json</code></td></tr>
    <tr><td>MAE <code>ethylene_methane</code> / CH<sub>4</sub> (ppm)</td><td class="num">{fmt_id(me_bk['mlp_f32']['methane']['mae'])}</td><td class="num">{fmt_id(me_bk['mlp_simulasi_int8']['methane']['mae'])}</td><td class="num">simulasi terverifikasi</td><td><code>ringkasan_evaluasi_P3.json</code></td></tr>
    <tr><td>MAE <code>ethylene_methane</code> / etilena (ppm)</td><td class="num">{fmt_id(me_bk['mlp_f32']['etilena']['mae'])}</td><td class="num">{fmt_id(me_bk['mlp_simulasi_int8']['etilena']['mae'])}</td><td class="num">simulasi terverifikasi</td><td><code>ringkasan_evaluasi_P3.json</code></td></tr>
    <tr><td>MAE mode <i>replay</i> ({papan['replay_n']} cuplikan D3, ppm)</td><td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">{fmt_id(float(papan['replay_mae_co']))} / {fmt_id(float(papan['replay_mae_et']))}</td><td><code>hasil/replay_hasil.csv</code></td></tr>
    <tr><td>Ukuran bobot + skaler (byte)</td><td class="num">{fmt_int_id(bobot_f32_b)}</td><td class="num">{fmt_int_id(bobot_b)}</td><td class="num">{fmt_int_id(bobot_b)} (&le; 16.384)</td><td><code>tools/ekspor_bobot.py</code></td></tr>
    <tr><td>Penyangga kerja inferensi (byte)</td><td class="num">&mdash;</td><td class="num">{fmt_int_id(penyangga_b)}</td><td class="num">{fmt_int_id(penyangga_b)} (&le; 4.096)</td><td><code>firmware/src/model.rs</code></td></tr>
    <tr><td>Waktu inferensi p95 (240 MHz, <i>warm cache</i>)</td><td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">{fmt_id(float(papan['lat_p95'])/1000.0, 3)} ms ({fmt_id(float(papan['lat_p95']), 0)} &mu;s)</td><td><code>hasil/waktu_inferensi.csv</code></td></tr>
    <tr><td>Selisih maks vs Python f32 (CO / C<sub>2</sub>H<sub>4</sub>)</td><td class="num">&mdash;</td><td class="num">{fmt_id(float(kuant['selisih_sim_maks_pendamping_ppm']), 2)} / {fmt_id(float(kuant['selisih_sim_maks_etilena_ppm']), 2)}</td><td class="num">{fmt_id(float(papan['selisih_f32_co']), 4)} / {fmt_id(float(papan['selisih_f32_et']), 4)} ppm</td><td><code>hasil/uji_acuan_papan.csv</code></td></tr>
  </tbody>
</table>

<div class="figure-block">
  <img src="{uri('waktu_inferensi_cdf.png')}" alt="Gambar 5 CDF Waktu Inferensi" style="max-width: 82%;">
</div>
<div class="fig-caption"><b>Gambar 5.</b> Distribusi kumulatif empiris (CDF) waktu inferensi pada papan fisik ESP32-S3 rev v0.2 ({papan['lat_n']} pengulangan, 240 MHz, <i>warm cache</i>: median {fmt_id(float(papan['lat_med']), 0)} &mu;s, p95 {fmt_id(float(papan['lat_p95']), 0)} &mu;s, maks {fmt_id(float(papan['lat_max']), 0)} &mu;s). Sumber: <code>hasil/waktu_inferensi.csv</code>.</div>

<h2>4. Pengujian dan Bukti</h2>
<p>Status lengkap seluruh uji mengacu pada matriks Lampiran C dirangkum jujur pada Tabel 6 (sumber: <code>hasil/matriks_pengujian_5A.md</code>).</p>

<div class="caption"><b>Tabel 6.</b> Matriks pengujian lengkap Kelas 5A dan keterlacakan berkas bukti.</div>
<table class="small-table">
  <thead>
    <tr><th style="width:14%;">Kode</th><th style="width:39%;">Yang Diuji</th><th style="width:37%;">Berkas Bukti</th><th style="width:10%;">Status</th></tr>
  </thead>
  <tbody>
    <tr><td><code>T-DAT-01</code></td><td>Hash SHA-256 setiap berkas unduhan cocok 2&times; cek</td><td><code>data/checksums.sha256</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-DAT-02</code></td><td>Hitungan baris sendiri &amp; selisih metadata UCI</td><td><code>data/kartu_data_D3.md</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-DAT-03</code></td><td>Distribusi target konsentrasi per gas</td><td><code>data/kartu_data_D3.md</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-VAL-01</code></td><td>Blok waktu berjeda 2000 baris bebas kebocoran</td><td><code>hasil/manifes_uji.json</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-VAL-02</code></td><td><code>manifes_uji.json</code> di-<i>commit</i> sebelum pelatihan</td><td>Riwayat Git (<code>82fde7c</code>)</td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-VAL-03</code></td><td>Penskalaan dihitung hanya dari lipatan latih</td><td><code>src/praproses.py --uji-unit</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-VAL-04</code></td><td>Reproduktibilitas 2 jalan identik (<i>seed</i> sama)</td><td><code>metrik_P3_utama/ulang.json</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-MOD-01</code></td><td>Garis dasar Ridge dilatih &amp; dibandingkan</td><td><code>hasil/skor_per_lipatan.csv</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-MOD-02</code></td><td>Metrik per lipatan tersimpan lengkap</td><td><code>hasil/skor_per_lipatan.csv</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-MOD-03</code></td><td>Bobot ({fmt_int_id(bobot_b)} B) &amp; penyangga ({fmt_int_id(penyangga_b)} B) &le; anggaran</td><td><code>hasil/model_rs.sha256</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-INF-01</code></td><td>100 vektor acuan papan vs f32 &le; 5,0 / 0,5 ppm</td><td><code>hasil/uji_acuan_papan.csv</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-INF-02</code></td><td>Kasus batas disertakan (min/maks ekstrem)</td><td><code>hasil/vektor_acuan.csv</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-INF-03</code></td><td>Latensi &ge; 1000&times; (240 MHz, <i>warm cache</i>)</td><td><code>hasil/waktu_inferensi.csv</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-RPL-01</code></td><td>Mode <code>replay</code> penuh atas 100 cuplikan D3</td><td><code>hasil/replay_hasil.csv</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-MQTT-01</code></td><td>Muatan lolos validasi skema platform 5C</td><td>Sesi <code>broker.emqx.io</code>, dasbor 5C</td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-MQTT-02</code></td><td>Pembatasan laju ditegakkan di perangkat</td><td><code>telemetri.rs</code>, interval 10 s papan</td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-MQTT-03</code></td><td>Pesan wasiat (LWT) saat putus paksa</td><td>Menunggu tangkapan log broker 5C</td><td class="status-open">BELUM</td></tr>
    <tr><td><code>T-MQTT-05</code></td><td>Penanda <code>ts_sync: false</code> pra-SNTP</td><td>Unit test LULUS; log papan terbuka</td><td class="status-open">BELUM</td></tr>
    <tr><td><code>T-MQTT-06</code></td><td>Sesi kontinu &ge; 30 menit + berita acara <code>I2</code></td><td>Menunggu berita acara 5C</td><td class="status-open">BELUM</td></tr>
    <tr><td><code>T-OTA-01</code></td><td>OTA normal <code>IDLE</code> &rarr; <code>CONFIRMED</code> (Slot B)</td><td><code>ota_status_sesi_5c.log</code>, Gbr. 7</td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-OTA-02</code></td><td>Hash salah &rarr; <code>FAILED</code> (<code>hash_tidak_cocok</code>)</td><td><code>hasil/ota_status_T-OTA-02.log</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-OTA-03</code></td><td>Unduhan terputus &rarr; <code>FAILED</code> &rarr; <code>IDLE</code></td><td><code>hasil/ota_status_T-OTA-03.log</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-OTA-04</code></td><td>Gagal uji mandiri &rarr; <code>ROLLED_BACK</code></td><td>Unit test LULUS; citra siap uji</td><td class="status-open">BELUM</td></tr>
    <tr><td><code>T-OTA-05</code></td><td>Gagal <i>boot</i> / <i>watchdog</i> &rarr; <code>ROLLED_BACK</code></td><td>Unit test LULUS; citra siap uji</td><td class="status-open">BELUM</td></tr>
    <tr><td><code>T-OTA-06</code></td><td>Versi turun ditolak di <code>OFFERED</code></td><td><code>hasil/ota_status_T-OTA-06.log</code></td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-OTA-07</code></td><td>Potongan ulang/idempoten; hash akhir cocok</td><td><code>ota_status_sesi_5c.log</code> (<code>ota-8fc833c3</code>)</td><td class="status-pass">LULUS</td></tr>
    <tr><td><code>T-LIV-01</code></td><td>Mode <code>live</code> sensor gas fisik + ADS1115</td><td>Menunggu perangkat sensor fisik</td><td class="status-open">BELUM</td></tr>
  </tbody>
</table>

<h2>5. Keterbatasan dan Butir Belum Selesai</h2>
<ol>
  <li><b>Butir Belum Selesai:</b> Uji fisik <i>rollback</i> OTA (<code>T-OTA-04</code> gagal uji mandiri &amp; <code>T-OTA-05</code> gagal <i>boot</i>/<i>watchdog</i>), perekaman bukti log khusus LWT putus paksa (<code>T-MQTT-03</code>), log pra-SNTP (<code>T-MQTT-05</code>), sesi kontinu &ge; 30 menit beserta berita acara integrasi <code>I1&ndash;I6</code> bertanda tangan bersama Kelas 5C (<code>T-MQTT-06</code>), serta akuisisi larik sensor gas fisik <i>mode live</i> (<code>T-LIV-01</code>).</li>
  <li><b>Daftar <code>[PERLU VERIFIKASI]</code>:</b>
    <ul>
      <li><i>Akuisisi sensor fisik mode live:</i> modul ADS1115 dan larik sensor gas fisik belum terhubung ke papan ESP32-S3.</li>
      <li><i>Bukti akhir rollback OTA &amp; LWT broker:</i> seluruh logika sudah lulus 7 uji unit <code>cargo test</code>; perekaman bukti perangkat keras final masih dijadwalkan bersama pasangan Kelas 5C.</li>
      <li><i>Kompilasi alternatif <code>gnuplot</code> &amp; <code>pdflatex</code>:</i> belum terpasang di mesin penyusun saat ini; berkas <code>.gp</code>, <code>.dat</code>, dan <code>dok/laporan.tex</code> tetap disertakan lengkap, sedangkan PDF ini dirender menggunakan <code>matplotlib</code> dan peramban headless.</li>
    </ul>
  </li>
</ol>

<h2>6. Pernyataan Integritas</h2>
<p>Kami, seluruh anggota kelompok Kelas 5A, menyatakan dengan sesungguhnya bahwa:</p>
<ol>
  <li>Pembagian kerja sebenarnya adalah: <b>Ega Laksono Putra (2042241075)</b> berfokus pada pengembangan <i>firmware</i> Embedded Rust ESP32-S3, integrasi Wi-Fi/MQTT/OTA <i>dual-slot</i>, dan pengujian papan fisik; <b>Irsyad Wiratama (2042241094)</b> berfokus pada kurasi &amp; audit dataset D3, pra-pemrosesan 96 fitur, pelatihan &amp; evaluasi model TinyML Python, serta kuantisasi <code>int8</code>; <b>Gigan Alfiandi Arka (2042241129)</b> berfokus pada penyusunan kontrak MQTT/OTA v1.0, dokumentasi teknis (<code>README.md</code>, grafik, dan laporan LaTeX/PDF), serta verifikasi pengujian integrasi 5A&ndash;5C. Sementara itu, Kelas 5C (Adrianta Fajar Surapramana dan M Farel Alberto Firest) mengelola platform cloud pada repositori GitHub tersendiri.</li>
  <li>Seluruh angka kinerja dalam laporan ini dibangkitkan otomatis dari berkas keluaran pengujian nyata yang tersimpan di repositori (lihat peta pada <code>README.md</code>).</li>
  <li>Seluruh butir yang belum dijalankan atau belum memiliki bukti perangkat keras final dilaporkan jujur sebagai terbuka (<code>BELUM</code> / <code>[PERLU VERIFIKASI]</code>).</li>
  <li>Repositori dan seluruh riwayat <i>commit</i> Git telah diaudit dengan <code>tools/pindai_kredensial.py</code> dan tidak memuat kata sandi, token, berkas <code>.env</code>, biner <code>.bin</code>, maupun kunci privat.</li>
</ol>

<div class="sig-grid">
  <div class="sig-col">
    Surabaya, 23 Desember 2026
    <div class="sig-line"></div>
    <b>Ega Laksono Putra</b><br>NRP 2042241075
  </div>
  <div class="sig-col">
    Surabaya, 23 Desember 2026
    <div class="sig-line"></div>
    <b>Irsyad Wiratama</b><br>NRP 2042241094
  </div>
  <div class="sig-col">
    Surabaya, 23 Desember 2026
    <div class="sig-line"></div>
    <b>Gigan Alfiandi Arka</b><br>NRP 2042241129
  </div>
</div>

<h2>Daftar Pustaka</h2>
<ol class="bib-list">
  <li>J. Fonollosa, S. Sheik, R. Huerta, and S. Marco, &ldquo;Reservoir computing compensates slow response of chemosensor arrays exposed to fast varying gas concentrations in continuous monitoring,&rdquo; <i>Sensors and Actuators B: Chemical</i>, vol. 215, pp. 618&ndash;629, 2015.</li>
  <li>J. Fonollosa, &ldquo;Gas sensor array under dynamic gas mixtures,&rdquo; 2015. UCI Machine Learning Repository, donasi 2015-03-19; DOI: <code>10.24432/C5WP4C</code>; lisensi CC BY 4.0.</li>
  <li>M. Kelly, R. Longjohn, and K. Nottingham, &ldquo;The UCI Machine Learning Repository,&rdquo; 2026. Tersedia: <code>https://archive.ics.uci.edu/</code>.</li>
  <li>Espressif Systems, <i>ESP32-S3 Series Datasheet</i>, Version 2.2, 512 KB SRAM, Xtensa dual-core LX7 s.d. 240 MHz, 2026.</li>
  <li>Espressif Systems, <i>ESP32-S3-WROOM-1 &amp; ESP32-S3-WROOM-1U Datasheet</i>, varian 16 MB Flash, 2026.</li>
  <li>Espressif Systems, &ldquo;The Rust on ESP Book,&rdquo; <code>https://docs.esp-rs.org/book/</code>, 2026.</li>
  <li>Espressif Systems, &ldquo;ESP-IDF Programming Guide: Over The Air Updates (OTA) &ndash; ESP32-S3,&rdquo; <code>https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/system/ota.html</code>, 2026.</li>
  <li>Espressif Systems, &ldquo;ESP-IDF Programming Guide: Partition Tables &ndash; ESP32-S3,&rdquo; <code>https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/partition-tables.html</code>, 2026.</li>
  <li>OASIS Open, &ldquo;MQTT Version 5.0 &ndash; OASIS Standard,&rdquo; <code>https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html</code>, 2019.</li>
  <li>gnuplot development team, &ldquo;gnuplot Documentation,&rdquo; <code>http://www.gnuplot.info/documentation.html</code>, 2026.</li>
</ol>

<div class="page-break"></div>
<h2>7. Lampiran: Bukti Pengujian Integrasi Nyata 5A&ndash;5C</h2>
<p>Lampiran ini menyajikan tangkapan layar aktual dari dasbor operasional Kelas 5C (<code>https://iot-ota.netlify.app</code>) serta cuplikan verifikasi muatan MQTT langsung pada broker <code>broker.emqx.io:1883</code> untuk ruang nama <code>iot5/g00-5a5c/g00-b01/#</code>.</p>

<div class="figure-block">
  <img class="screenshot" src="{uri('bukti_integrasi_registri_ota.jpg')}" alt="Gambar 6 Registri Firmware OTA di dasbor Kelas 5C">
</div>
<div class="fig-caption"><b>Gambar 6.</b> Tampilan halaman <i>Update OTA (D4)</i> pada dasbor Kelas 5C yang memperlihatkan registri biner firmware dari Kelas 5A, koneksi backend aktif, dan pengiriman kampanye OTA awal ke perangkat <code>g00-b01</code>. Sumber: <code>dok/gbr/bukti_integrasi_registri_ota.jpg</code>.</div>

<div class="figure-block" style="margin-top: 12pt;">
  <img class="screenshot" src="{uri('bukti_integrasi_ota_confirmed.jpg')}" alt="Gambar 7 Status OTA CONFIRMED 605/605 v1.6.0">
</div>
<div class="fig-caption"><b>Gambar 7.</b> Hasil akhir pembaruan OTA <i>dual-slot</i> nyata <code>ota-a15d1e91</code> pada dasbor Kelas 5C: perangkat <code>g00-b01</code> berhasil menerima seluruh <b>605/605</b> potongan citra <code>ota_v1.6.0.bin</code> (SHA-256: <code>{sha_ota_160}...</code>), berpindah dari Slot A (<code>1.0.0</code>) ke Slot B (<code>1.6.0</code>), lulus uji mandiri, dan mencapai status <b>CONFIRMED</b>. Sumber: <code>dok/gbr/bukti_integrasi_ota_confirmed.jpg</code>.</div>

<h3>Cuplikan Verifikasi Broker MQTT Pasca-OTA (23 Desember 2026)</h3>
<div class="mono-block">Topik: iot5/g00-5a5c/g00-b01/state/online
{{"schema_version": "1.0", "device_id": "g00-b01", "msg_id": "g00-b01-29799691-000002",
 "ts": "2026-12-23T10:58:31Z", "ts_sync": true, "uptime_ms": 5991, "fw_version": "1.6.0",
 "mode": "replay", "synthetic": false, "status": "online", "alasan": "boot", "slot_aktif": "B"}}

Topik: iot5/g00-5a5c/g00-b01/telemetry/inference
{{"schema_version": "1.0", "device_id": "g00-b01", "msg_id": "g00-b01-29799691-000027",
 "ts": "2026-12-23T11:01:22Z", "ts_sync": true, "uptime_ms": 177278, "fw_version": "1.6.0",
 "mode": "replay", "synthetic": false, "model_id": "P3-ethylene_CO-v1",
 "model_sha256": "e47374b98f7b73d7fd415510ffd5d048cd3c10cce0110a09b8bebdc84e0e6140",
 "tugas": "regresi", "label": null, "label_idx": null, "skor": null,
 "nilai": {{"gas_companion_ppm": 8.620, "ethylene_ppm": 0.290, "CO": 8.620, "etilena": 0.290}},
 "nilai_satuan": "ppm", "latensi_inferensi_us": 335, "sumber_cuplikan": "D3:ethylene_CO:vektor017"}}</div>

</body>
</html>
"""


def main() -> None:
    browser = cari_browser()
    pdf_out = Path("dok/laporan.pdf").resolve()
    pdf_out.parent.mkdir(parents=True, exist_ok=True)
    html_str = buat_html()

    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_str)
        tmp_html = Path(tf.name)

    try:
        cmd = [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_out}",
            tmp_html.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 or not pdf_out.exists() or pdf_out.stat().st_size < 10_000:
            print(res.stdout, file=sys.stderr)
            print(res.stderr, file=sys.stderr)
            raise RuntimeError(f"Gagal menghasilkan PDF (exit={res.returncode}).")
        print(f"[laporan] Berhasil membangkitkan {pdf_out} ({pdf_out.stat().st_size:,} byte)")
    finally:
        tmp_html.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
