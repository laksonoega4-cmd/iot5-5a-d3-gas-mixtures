"""
tools/tangkap_serial_papan.py — Menangkap keluaran serial papan fisik ESP32-S3 (COM14, 115200 baud)
dan mengekstrak secara otomatis:
  1. hasil/uji_acuan_papan.csv    (100 vektor acuan di ESP32-S3 fisik — T-INF-01)
  2. hasil/waktu_inferensi.csv    (1000 pengulangan waktu inferensi 240 MHz — T-INF-03)
  3. hasil/replay_hasil.csv       (Mode replay 100 cuplikan berlabel D3 — T-RPL-01)
  4. hasil/log_serial_papan.log   (Rekaman mentah lengkap sesi serial)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import serial


def main() -> None:
    parser = argparse.ArgumentParser(description="Tangkap log serial uji papan ESP32-S3")
    parser.add_argument("--port", default="COM14")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--timeout-total-s", type=float, default=60.0)
    args = parser.parse_args()

    print(f"[serial] Membuka {args.port} @ {args.baud} baud (menunggu output papan ESP32-S3) ...")
    ser = serial.Serial(args.port, args.baud, timeout=1.0)
    # Reset papan via DTR/RTS (pola standar CH340 ESP32-S3) agar uji dimulai dari awal
    ser.dtr = False
    ser.rts = True
    time.sleep(0.1)
    ser.rts = False
    time.sleep(0.1)

    semua_baris: list[str] = []
    blok_aktif: str | None = None
    data_blok: dict[str, list[str]] = {
        "UJI_ACUAN": [],
        "WAKTU_INFERENSI": [],
        "REPLAY_HASIL": [],
    }

    t_mulai = time.monotonic()
    selesai = False
    try:
        while (time.monotonic() - t_mulai) < args.timeout_total_s:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            semua_baris.append(line)

            if line == "===BEGIN_UJI_ACUAN===":
                blok_aktif = "UJI_ACUAN"
                data_blok["UJI_ACUAN"].clear()
                continue
            if line == "===END_UJI_ACUAN===":
                blok_aktif = None
                print(f"[serial] Selesai menangkap UJI_ACUAN ({len(data_blok['UJI_ACUAN'])} baris)")
                continue
            if line == "===BEGIN_WAKTU_INFERENSI===":
                blok_aktif = "WAKTU_INFERENSI"
                data_blok["WAKTU_INFERENSI"].clear()
                continue
            if line == "===END_WAKTU_INFERENSI===":
                blok_aktif = None
                print(f"[serial] Selesai menangkap WAKTU_INFERENSI ({len(data_blok['WAKTU_INFERENSI'])} baris)")
                continue
            if line == "===BEGIN_REPLAY_HASIL===":
                blok_aktif = "REPLAY_HASIL"
                data_blok["REPLAY_HASIL"].clear()
                continue
            if line == "===END_REPLAY_HASIL===":
                blok_aktif = None
                print(f"[serial] Selesai menangkap REPLAY_HASIL ({len(data_blok['REPLAY_HASIL'])} baris)")
                continue
            if line == "===SELESAI_UJI_PAPAN_ESP32S3===":
                selesai = True
                print("[serial] Penanda selesai diterima dari ESP32-S3!")
                break

            if blok_aktif is not None:
                if not line.startswith("[papan_"):
                    data_blok[blok_aktif].append(line)
            else:
                if line.startswith("[papan") or line.startswith("==="):
                    print(line)
    finally:
        ser.close()

    Path("hasil").mkdir(parents=True, exist_ok=True)
    Path("hasil/log_serial_papan.log").write_text("\n".join(semua_baris) + "\n", encoding="utf-8")

    if data_blok["UJI_ACUAN"]:
        Path("hasil/uji_acuan_papan.csv").write_text("\n".join(data_blok["UJI_ACUAN"]) + "\n", encoding="utf-8")
    if data_blok["WAKTU_INFERENSI"]:
        Path("hasil/waktu_inferensi.csv").write_text("\n".join(data_blok["WAKTU_INFERENSI"]) + "\n", encoding="utf-8")
    if data_blok["REPLAY_HASIL"]:
        Path("hasil/replay_hasil.csv").write_text("\n".join(data_blok["REPLAY_HASIL"]) + "\n", encoding="utf-8")

    if not selesai:
        print("[serial] PERINGATAN: penanda selesai tidak diterima sebelum timeout.", file=sys.stderr)
        raise SystemExit(1)
    print("[serial] Berhasil menulis hasil/uji_acuan_papan.csv, hasil/waktu_inferensi.csv, dan hasil/replay_hasil.csv")


if __name__ == "__main__":
    main()
