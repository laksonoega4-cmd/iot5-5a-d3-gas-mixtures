"""
tools/pindai_kredensial.py — Pemindai keamanan sebelum mengemas arsip (Tabel F.2).
Memeriksa seluruh berkas kerja dan riwayat commit Git terhadap pola kredensial, token, dan kunci privat.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

POLA_RAHASIA = [
    ("PEM Private Key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Non-empty Password", re.compile(r"(?i)(wifi_password|mqtt_password|password|kata_sandi)[ \t]*[:=][ \t]*['\"]?[^\s'\"#]{3,}")),
    ("Token/API Key", re.compile(r"(?i)(api_key|secret_key|bearer[ \t]+[a-z0-9\-_\.]{12,}|ghp_[a-zA-Z0-9]{20,})")),
]


def boleh_pindai(p: Path) -> bool:
    bagian = set(p.parts)
    if bagian & {".git", ".venv", "target", "raw", "interim"}:
        return False
    if p.suffix.lower() in {".zip", ".npz", ".exe", ".dll", ".rlib", ".rmeta", ".pdf"}:
        return False
    return True


def baris_aman(potongan: str, konteks: str) -> bool:
    return (
        "option_env!" in konteks
        or "os.environ.get" in konteks
        or "UNCONFIGURED" in potongan
        or "re.compile" in konteks
        or "Some(cfg.mqtt_pass)" in konteks
    )


def main() -> None:
    temuan: list[str] = []
    for p in Path(".").rglob("*"):
        if not p.is_file() or not boleh_pindai(p):
            continue
        if p.suffix.lower() == ".pem":
            temuan.append(f"Berkas .pem terlarang ditemukan: {p}")
            continue
        if p.name == "pindai_kredensial.py":
            continue
        teks = p.read_text(encoding="utf-8", errors="ignore")
        for nama_pola, rgx in POLA_RAHASIA:
            for m in rgx.finditer(teks):
                potongan = m.group(0)
                konteks = teks[max(0, m.start() - 30) : m.end() + 40]
                if baris_aman(potongan, konteks) or "contoh" in p.name:
                    continue
                temuan.append(f"[Berkas] {p}: {nama_pola} -> {potongan[:40]}")

    if Path(".git").exists():
        log = subprocess.run(
            ["git", "log", "-p", "--all"],
            capture_output=True,
            text=True,
            errors="ignore",
            check=False,
        )
        for nama_pola, rgx in POLA_RAHASIA:
            for m in rgx.finditer(log.stdout):
                potongan = m.group(0)
                konteks = log.stdout[max(0, m.start() - 40) : m.end() + 40]
                if baris_aman(potongan, konteks):
                    continue
                temuan.append(f"[Riwayat Git] {nama_pola} -> {potongan[:40]}")

    if temuan:
        print("TEMUAN KEAMANAN:")
        for t in temuan:
            print(" -", t)
        raise SystemExit(1)
    print("[keamanan] Pemindaian berkas & riwayat commit BERSIH: 0 temuan.")


if __name__ == "__main__":
    main()
