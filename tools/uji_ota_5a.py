"""
tools/uji_ota_5a.py — Pemantau MQTT (M5) & Simulator Server OTA Kelas 5C (M6)
untuk memverifikasi 9 medan wajib JSON, 9 subtopik MQTT, dan 10 keadaan `ota/status`
pada papan ESP32-S3 nyata (T-OTA-01 s.d. T-OTA-07).

Kredensial hanya dibaca dari variabel lingkungan atau `firmware/.env` (tidak pernah
di-hardcode ke skrip).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import sys
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path

try:
    import paho.mqtt.client as mqtt
except ImportError:
    mqtt = None

MEDAN_WAJIB_9 = (
    "schema_version",
    "device_id",
    "msg_id",
    "ts",
    "ts_sync",
    "uptime_ms",
    "fw_version",
    "mode",
    "synthetic",
)

KEADAAN_OTA_10 = {
    "IDLE",
    "OFFERED",
    "DOWNLOADING",
    "VERIFYING",
    "READY_TO_BOOT",
    "REBOOTING",
    "SELF_TEST",
    "CONFIRMED",
    "FAILED",
    "ROLLED_BACK",
}


def muat_env_lokal(path_env: Path) -> None:
    if not path_env.exists():
        return
    for baris in path_env.read_text(encoding="utf-8").splitlines():
        t = baris.strip()
        if not t or t.startswith("#") or "=" not in t:
            continue
        k, v = t.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


def parse_broker_uri(uri: str) -> tuple[str, int, bool]:
    if not uri:
        return (
            os.environ.get("MQTT_BROKER_HOST", "localhost"),
            int(os.environ.get("MQTT_BROKER_PORT", "1883")),
            os.environ.get("MQTT_TLS_ENABLED", "false").lower() == "true",
        )
    parsed = urllib.parse.urlparse(uri)
    tls = parsed.scheme in ("mqtts", "ssl", "tls")
    host = parsed.hostname or "localhost"
    port = parsed.port or (8883 if tls else 1883)
    return host, port, tls


def validasi_9_medan(payload: dict, expected_device_id: str) -> list[str]:
    galat: list[str] = []
    for k in MEDAN_WAJIB_9:
        if k not in payload:
            galat.append(f"medan_hilang:{k}")
    if payload.get("schema_version") != "1.0":
        galat.append(f"versi_tidak_dikenal:{payload.get('schema_version')}")
    if payload.get("device_id") != expected_device_id:
        galat.append(f"id_tidak_cocok:{payload.get('device_id')}")
    return galat


def ts_utc_sekarang() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def buat_klien_mqtt(device_id: str) -> "mqtt.Client":
    if mqtt is None:
        raise RuntimeError("paho-mqtt belum terpasang. Jalankan: pip install paho-mqtt")
    host, port, tls = parse_broker_uri(os.environ.get("MQTT_BROKER_URI", ""))
    user = os.environ.get("MQTT_USERNAME", "")
    password = os.environ.get("MQTT_PASSWORD", "")

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"uji-ota-5a-{device_id}-{uuid.uuid4().hex[:6]}",
    )
    if user:
        client.username_pw_set(user, password)
    if tls:
        client.tls_set()
    print(f"[mqtt] Menghubungkan ke {host}:{port} (tls={tls})...")
    client.connect(host, port, keepalive=30)
    return client


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    muat_env_lokal(root / "firmware" / ".env")

    parser = argparse.ArgumentParser(description="Pemantau MQTT (M5) & Uji OTA 5A (M6)")
    parser.add_argument("--pantau", action="store_true", help="Pantau semua topik 5A dan validasi 9 medan wajib")
    parser.add_argument("--durasi-s", type=int, default=60, help="Durasi pemantauan (detik, 0=tak terbatas)")
    parser.add_argument("--kirim-ota", action="store_true", help="Kirim ota/offer + ota/chunk seperti server OTA 5C")
    parser.add_argument("--bin", type=Path, help="Path citra aplikasi .bin ESP32-S3 (hasil espflash save-image)")
    parser.add_argument(
        "--skenario",
        default="T-OTA-01",
        choices=["T-OTA-01", "T-OTA-02", "T-OTA-03", "T-OTA-04", "T-OTA-05", "T-OTA-06", "T-OTA-07"],
        help="Skenario uji OTA sesuai kontrak M6",
    )
    parser.add_argument("--fw-version", default="0.2.0", help="Versi sasaran pada ota/offer")
    parser.add_argument("--fw-version-code", type=int, default=2, help="Kode versi bilangan bulat pada ota/offer")
    parser.add_argument("--chunk-size", type=int, default=1024, help="Ukuran potongan byte (baku 1024)")
    parser.add_argument("--jeda-chunk-ms", type=int, default=100, help="Jeda antar potongan ms (baku 100ms = 10/s <= 20/s)")
    parser.add_argument("--timeout-unduh-s", type=int, default=180, help="Timeout unduh pada manifes (detik)")
    parser.add_argument("--timeout-selftest-s", type=int, default=45, help="Timeout self-test pada manifes (detik)")
    parser.add_argument("--log-status", type=Path, help="Simpan seluruh transisi ota/status ke berkas log")
    args = parser.parse_args()

    tenant = os.environ.get("IOT5_TENANT", "d3-5a5c")
    device_id = os.environ.get("IOT5_DEVICE_ID", "d3-5a-b01")
    prefix = f"iot5/{tenant}/{device_id}"

    log_fh = None
    if args.log_status:
        args.log_status.parent.mkdir(parents=True, exist_ok=True)
        log_fh = args.log_status.open("w", encoding="utf-8")

    ack_event = threading.Event()
    ack_terakhir: dict = {}
    ack_diterima_set: set[int] = set()
    downloading_event = threading.Event()
    status_terlihat: list[str] = []
    selesai_event = threading.Event()

    def on_connect(client, _userdata, _flags, reason_code, _properties):
        print(f"[mqtt] Terhubung (rc={reason_code}). Berlangganan {prefix}/#")
        client.subscribe(f"{prefix}/#", qos=1)

    def on_message(_client, _userdata, msg):
        subtopik = msg.topic.replace(f"{prefix}/", "", 1)
        teks = msg.payload.decode("utf-8", errors="replace")
        try:
            data = json.loads(teks)
        except json.JSONDecodeError:
            print(f"[WARN] {subtopik}: bukan JSON sah ({len(msg.payload)} byte)")
            return

        if subtopik not in ("ota/offer", "ota/chunk"):
            galat = validasi_9_medan(data, device_id)
            tanda = "OK-9" if not galat else f"GALAT({','.join(galat)})"
        else:
            tanda = "5C->5A"

        if subtopik == "ota/status":
            if data.get("slot_aktif") not in ("A", "B"):
                return
            st = data.get("state", "?")
            alasan = data.get("alasan")
            prev = data.get("state_sebelumnya", "?")
            sah = "SAH" if st in KEADAAN_OTA_10 else "TIDAK-BAKU"
            status_terlihat.append(st)
            print(
                f"[OTA-STATUS|{tanda}|{sah}] {prev} -> {st} "
                f"(alasan={alasan}, chunk={data.get('chunk_diterima')}/{data.get('chunk_total')}, "
                f"fw={data.get('fw_version_berjalan')}->{data.get('fw_version_sasaran')}, "
                f"slot={data.get('slot_aktif')}->{data.get('slot_sasaran')})"
            )
            if log_fh:
                log_fh.write(teks + "\n")
                log_fh.flush()
            if st == "DOWNLOADING":
                downloading_event.set()
            if st in ("CONFIRMED", "FAILED", "ROLLED_BACK"):
                selesai_event.set()
        elif subtopik == "ota/ack":
            ack_terakhir.clear()
            ack_terakhir.update(data)
            if data.get("diterima") is True and isinstance(data.get("seq"), int):
                ack_diterima_set.add(data["seq"])
            ack_event.set()
        elif args.pantau:
            ringkas = teks if len(teks) <= 180 else teks[:180] + "..."
            print(f"[{subtopik}|{tanda}|qos={msg.qos}|ret={msg.retain}] {ringkas}")

    client = buat_klien_mqtt(device_id)
    client.on_connect = on_connect
    client.on_message = on_message
    client.loop_start()
    time.sleep(1.0)

    try:
        if args.kirim_ota:
            if not args.bin or not args.bin.exists():
                raise FileNotFoundError("Argumen --bin wajib menunjuk ke berkas .bin hasil espflash save-image.")
            raw = args.bin.read_bytes()
            if len(raw) < 16 or raw[0] != 0xE9:
                print(
                    "[PERINGATAN] Byte pertama berkas bukan 0xE9! Pastikan berkas dibuat dengan "
                    "`espflash save-image --chip esp32s3 ...`, bukan berkas ELF mentah."
                )

            sha_asli = hashlib.sha256(raw).hexdigest()
            fw_sha = sha_asli
            fw_ver = args.fw_version
            fw_code = args.fw_version_code
            timeout_unduh = args.timeout_unduh_s
            if args.skenario == "T-OTA-02":
                fw_sha = "0" * 64  # Sengaja salah untuk menguji hash_tidak_cocok
            elif args.skenario == "T-OTA-03":
                timeout_unduh = min(timeout_unduh, 20)  # Agar cepat teruji unduh_tidak_lengkap
            elif args.skenario == "T-OTA-06":
                fw_ver = "0.0.9"
                fw_code = 1  # <= versi berjalan -> ditolak versi_turun

            chunk_size = args.chunk_size
            total_chunks = math.ceil(len(raw) / chunk_size)
            campaign_id = f"ota-{args.skenario.lower()}-{int(time.time())}"

            manifes = {
                "schema_version": "1.0",
                "campaign_id": campaign_id,
                "device_id": device_id,
                "ts": ts_utc_sekarang(),
                "fw_version": fw_ver,
                "fw_version_code": fw_code,
                "fw_sha256": fw_sha,
                "fw_size_byte": len(raw),
                "chunk_size_byte": chunk_size,
                "chunk_count": total_chunks,
                "chunk_encoding": "base64",
                "min_fw_version_code": 1,
                "allow_downgrade": False,
                "timeout_unduh_s": timeout_unduh,
                "timeout_self_test_s": args.timeout_selftest_s,
            }
            print(f"[OTA] Menerbitkan ota/offer skenario {args.skenario}: {len(raw)} B, {total_chunks} chunk, sha256={fw_sha[:16]}...")
            client.publish(f"{prefix}/ota/offer", json.dumps(manifes), qos=1)

            if args.skenario == "T-OTA-06":
                selesai_event.wait(timeout=15)
                time.sleep(2.0)
            else:
                print("[OTA] Menunggu ESP32-S3 selesai menghapus slot pasif & mengirim status DOWNLOADING...")
                if not downloading_event.wait(timeout=45):
                    print("[OTA] PERINGATAN: belum menerima DOWNLOADING dalam 45s, tetap melanjutkan pengiriman.")
                urutan = list(range(total_chunks))
                if args.skenario == "T-OTA-03":
                    urutan = urutan[: min(10, max(1, total_chunks // 3))]
                    print(f"[OTA|T-OTA-03] Sengaja memutus pengiriman setelah {len(urutan)}/{total_chunks} chunk...")
                elif args.skenario == "T-OTA-07" and total_chunks >= 4:
                    # Tukar urutan 2 potongan dan kirim duplikat
                    urutan[1], urutan[2] = urutan[2], urutan[1]
                    urutan.insert(3, urutan[1])
                    print("[OTA|T-OTA-07] Mengirim potongan tidak berurutan + duplikat (uji idempotensi)...")

                def kirim_satu_chunk(seq_k: int) -> None:
                    potongan = raw[seq_k * chunk_size : (seq_k + 1) * chunk_size]
                    csha = hashlib.sha256(potongan).hexdigest()
                    b64 = base64.b64encode(potongan).decode("ascii")
                    payload_chunk = {
                        "schema_version": "1.0",
                        "campaign_id": campaign_id,
                        "device_id": device_id,
                        "seq": seq_k,
                        "total": total_chunks,
                        "data": b64,
                        "chunk_sha256": csha,
                    }
                    client.publish(f"{prefix}/ota/chunk", json.dumps(payload_chunk), qos=1)

                # Pengiriman berpipa (pipelined <= 20/s sesuai kontrak) agar cepat lewat broker internet
                for idx, seq in enumerate(urutan):
                    if selesai_event.is_set():
                        print("[OTA] Status terminal diterima, menghentikan pengiriman potongan.")
                        break
                    kirim_satu_chunk(seq)
                    if (idx + 1) % 50 == 0 or (idx + 1) == len(urutan):
                        print(
                            f"[OTA] Terkirim {idx + 1}/{len(urutan)} potongan "
                            f"(seq={seq}, ack_unik={len(ack_diterima_set)}/{total_chunks})"
                        )
                    time.sleep(args.jeda_chunk_ms / 1000.0)

                # Untuk skenario unduhan penuh, kirim ulang potongan yang belum ter-ACK (maks 10 putaran)
                if args.skenario != "T-OTA-03":
                    for putaran in range(10):
                        if selesai_event.is_set():
                            break
                        time.sleep(2.5)
                        hilang = [s for s in range(total_chunks) if s not in ack_diterima_set]
                        if not hilang or selesai_event.is_set():
                            break
                        print(f"[OTA] Putaran ulang {putaran + 1}/10: mengirim ulang {len(hilang)} potongan belum ter-ACK...")
                        for seq_h in hilang:
                            if selesai_event.is_set():
                                break
                            kirim_satu_chunk(seq_h)
                            time.sleep(max(0.15, args.jeda_chunk_ms / 1000.0))

                tunggu = max(60, args.timeout_selftest_s + 20)
                print(f"[OTA] Menunggu hasil akhir (CONFIRMED / FAILED / ROLLED_BACK) hingga {tunggu}s...")
                selesai_event.wait(timeout=tunggu)
                time.sleep(2.5)

            print(f"[OTA] Ringkasan transisi terlihat: {' -> '.join(status_terlihat)}")
        else:
            print(f"[pantau] Memantau topik {prefix}/# selama {args.durasi_s}s...")
            if args.durasi_s <= 0:
                while True:
                    time.sleep(1.0)
            else:
                time.sleep(args.durasi_s)
    except KeyboardInterrupt:
        print("\n[selesai] Dihentikan oleh pengguna.")
    finally:
        client.loop_stop()
        client.disconnect()
        if log_fh:
            log_fh.close()


if __name__ == "__main__":
    main()
