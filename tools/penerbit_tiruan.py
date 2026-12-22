"""
tools/penerbit_tiruan.py — Penerbit tiruan Kelas 5A (Milestone M2) untuk menguji platform Kelas 5C
(Adrianta Fajar Surapramana & M Farel Alberto Firest) sebelum papan ESP32-S3 fisik siap.

Seluruh muatan WAJIB memuat `"synthetic": true` (Bagian 1.5) agar platform 5C mengecualikannya
dari statistik laporan akhir. Kredensial hanya dibaca dari variabel lingkungan.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from datetime import datetime, timezone

try:
    import paho.mqtt.client as mqtt
except ImportError:
    mqtt = None  # Diperbolehkan untuk --dry-run tanpa paho-mqtt


def buat_id_pesan(device_id: str, urut: int) -> str:
    return f"{device_id}-syn-{urut:09d}"


def ts_utc_sekarang() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def bangun_muatan_dasar(
    device_id: str,
    urut: int,
    uptime_ms: int,
    fw_version: str = "0.1.0-mock",
    mode: str = "replay",
) -> dict:
    return {
        "schema_version": "1.0",
        "device_id": device_id,
        "msg_id": buat_id_pesan(device_id, urut),
        "ts": ts_utc_sekarang(),
        "ts_sync": True,
        "uptime_ms": uptime_ms,
        "fw_version": fw_version,
        "mode": mode,
        "synthetic": True,
    }


def bangun_inferensi_p3(
    device_id: str,
    urut: int,
    uptime_ms: int,
    co_ppm: float,
    et_ppm: float,
    model_sha256: str = "0" * 64,
) -> dict:
    p = bangun_muatan_dasar(device_id, urut, uptime_ms, mode="replay")
    p.update({
        "model_id": "P3-ethylene_CO-v1",
        "model_sha256": model_sha256,
        "tugas": "regresi",
        "label": None,
        "label_idx": None,
        "skor": None,
        "nilai": {
            "gas_companion_ppm": round(co_ppm, 3),
            "ethylene_ppm": round(et_ppm, 3),
            "CO": round(co_ppm, 3),
            "etilena": round(et_ppm, 3),
        },
        "nilai_satuan": "ppm",
        "latensi_inferensi_us": 420,
        "sumber_cuplikan": f"D3:ethylene_CO:sintetis_{urut:05d}",
    })
    return p


def bangun_raw(device_id: str, urut: int, uptime_ms: int) -> dict:
    p = bangun_muatan_dasar(device_id, urut, uptime_ms, mode="live")
    p.update({
        "kanal": [f"s{i:02d}" for i in range(16)],
        "nilai_adc": [12000 + i * 15 for i in range(16)],
        "nilai_satuan": "LSB",
        "resistansi_kohm": [round(15.0 + i * 0.2, 3) for i in range(16)],
        "suhu_c": None,
        "kelembapan_rh": None,
        "catatan": "Data tiruan sintetis M2 untuk pengujian ingestion Kelas 5C.",
    })
    return p


def bangun_health(device_id: str, urut: int, uptime_ms: int) -> dict:
    p = bangun_muatan_dasar(device_id, urut, uptime_ms, mode="live")
    p.update({
        "heap_bebas_byte": 182400,
        "rssi_dbm": -56,
        "reconnect_count": 0,
        "publish_gagal_count": 0,
        "reset_reason": "power_on",
        "slot_aktif": "A",
    })
    return p


def bangun_alarm(device_id: str, urut: int, uptime_ms: int, nilai_ppm: float, ambang_ppm: float) -> dict:
    p = bangun_muatan_dasar(device_id, urut, uptime_ms, mode="replay")
    p.update({
        "jenis": "konsentrasi_tinggi",
        "tingkat": "peringatan",
        "nilai_pemicu": round(nilai_ppm, 3),
        "ambang": round(ambang_ppm, 3),
        "pesan": "Simulasi ambang konsentrasi CO terlampaui (sintetis).",
    })
    return p


def bangun_state_online(device_id: str, urut: int, uptime_ms: int, status: str, alasan: str) -> dict:
    p = bangun_muatan_dasar(device_id, urut, uptime_ms, mode="live")
    p.update({
        "status": status,
        "alasan": alasan,
        "slot_aktif": "A",
    })
    return p


def bangun_ota_status(device_id: str, urut: int, uptime_ms: int) -> dict:
    p = bangun_muatan_dasar(device_id, urut, uptime_ms, mode="live")
    p.update({
        "campaign_id": "ota-mock-01",
        "state": "IDLE",
        "state_sebelumnya": "IDLE",
        "alasan": None,
        "chunk_diterima": 0,
        "chunk_total": 0,
        "fw_version_berjalan": "0.1.0-mock",
        "fw_version_sasaran": "0.1.0-mock",
        "slot_aktif": "A",
        "slot_sasaran": "B",
    })
    return p


def main() -> None:
    parser = argparse.ArgumentParser(description="Penerbit tiruan MQTT Kelas 5A (P3/D3)")
    parser.add_argument("--dry-run", action="store_true", help="Cetak contoh semua muatan JSON tanpa konek broker")
    parser.add_argument("--jumlah", type=int, default=5, help="Jumlah siklus pesan uji")
    parser.add_argument("--interval-s", type=float, default=1.0, help="Jeda antar pesan (detik)")
    parser.add_argument("--uji-duplikat", action="store_true", help="Kirim ulang 1 msg_id identik untuk uji deduplikasi 5C")
    args = parser.parse_args()

    tenant = os.environ.get("IOT5_TENANT", "d3-5a5c")
    device_id = os.environ.get("IOT5_DEVICE_ID", "d3-5a-b01")
    prefix = f"iot5/{tenant}/{device_id}"

    if args.dry_run:
        contoh = {
            f"{prefix}/state/online": bangun_state_online(device_id, 1, 100, "online", "boot"),
            f"{prefix}/telemetry/inference": bangun_inferensi_p3(device_id, 2, 1100, 120.5, 4.25),
            f"{prefix}/telemetry/raw": bangun_raw(device_id, 3, 1200),
            f"{prefix}/telemetry/health": bangun_health(device_id, 4, 1300),
            f"{prefix}/event/alarm": bangun_alarm(device_id, 5, 1400, 320.0, 300.0),
            f"{prefix}/ota/status": bangun_ota_status(device_id, 6, 1500),
        }
        print(json.dumps(contoh, indent=2))
        return

    if mqtt is None:
        raise RuntimeError("Pustaka paho-mqtt belum terpasang. Jalankan: pip install paho-mqtt")

    host = os.environ.get("MQTT_BROKER_HOST", "localhost")
    port = int(os.environ.get("MQTT_BROKER_PORT", "1883"))
    user = os.environ.get("MQTT_USERNAME", "")
    password = os.environ.get("MQTT_PASSWORD", "")
    use_tls = os.environ.get("MQTT_TLS_ENABLED", "false").lower() == "true"

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"{device_id}-mock-{uuid.uuid4().hex[:6]}",
    )
    if user:
        client.username_pw_set(user, password)
    if use_tls:
        client.tls_set()

    will_payload = json.dumps(bangun_state_online(device_id, 0, 0, "offline", "will"))
    client.will_set(f"{prefix}/state/online", payload=will_payload, qos=1, retain=True)

    client.connect(host, port, keepalive=30)
    client.loop_start()
    t0 = time.monotonic()

    try:
        seq = 1
        client.publish(
            f"{prefix}/state/online",
            json.dumps(bangun_state_online(device_id, seq, 10, "online", "boot")),
            qos=1,
            retain=True,
        )
        for i in range(args.jumlah):
            up_ms = int((time.monotonic() - t0) * 1000)
            seq += 1
            inf = bangun_inferensi_p3(device_id, seq, up_ms, 50.0 + i * 70.0, 2.0 + i * 2.5)
            payload_inf = json.dumps(inf)
            client.publish(f"{prefix}/telemetry/inference", payload_inf, qos=1)
            if args.uji_duplikat and i == 0:
                client.publish(f"{prefix}/telemetry/inference", payload_inf, qos=1)
            if inf["nilai"]["CO"] > 300.0:
                seq += 1
                client.publish(
                    f"{prefix}/event/alarm",
                    json.dumps(bangun_alarm(device_id, seq, up_ms, inf["nilai"]["CO"], 300.0)),
                    qos=1,
                )
            seq += 1
            client.publish(f"{prefix}/telemetry/raw", json.dumps(bangun_raw(device_id, seq, up_ms)), qos=0)
            time.sleep(args.interval_s)

        seq += 1
        up_ms = int((time.monotonic() - t0) * 1000)
        client.publish(f"{prefix}/telemetry/health", json.dumps(bangun_health(device_id, seq, up_ms)), qos=1)
        seq += 1
        client.publish(
            f"{prefix}/state/online",
            json.dumps(bangun_state_online(device_id, seq, up_ms, "offline", "shutdown")),
            qos=1,
            retain=True,
        )
    finally:
        time.sleep(0.5)
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
