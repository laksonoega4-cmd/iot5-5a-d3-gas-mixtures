"""
tools/pindai_kredensial.py — Pemindai keamanan sebelum mengemas arsip (Tabel F.2).
Memeriksa seluruh berkas kerja dan riwayat commit Git terhadap pola kredensial, token, dan kunci privat.
"""

from __future__ import annotations

import argparse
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
    if p.suffix.lower() in {".zip", ".npz", ".exe", ".dll", ".rlib", ".rmeta", ".pdf", ".bin", ".png", ".jpg", ".jpeg"}:
        return False
    return True


def baris_aman(potongan: str, konteks: str) -> bool:
    return (
        "option_env!" in konteks
        or "os.environ.get" in konteks
        or "UNCONFIGURED" in potongan
        or "re.compile" in konteks
        or "Some(cfg.mqtt_pass)" in konteks
        or "cfg.wifi_pass" in konteks
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Pemindai keamanan berkas kerja dan riwayat Git.")
    parser.add_argument(
        "--hanya-git",
        action="store_true",
        help="Pindai hanya berkas yang terlacak Git (mengabaikan berkas lokal seperti .env).",
    )
    args = parser.parse_args()

    temuan: list[str] = []
    if args.hanya_git and Path(".git").exists():
        ls = subprocess.run(
            ["git", "ls-files"],
            capture_output=True,
            text=True,
            errors="ignore",
            check=False,
        )
        daftar_berkas = [Path(line.strip()) for line in ls.stdout.splitlines() if line.strip()]
    else:
        daftar_berkas = [p for p in Path(".").rglob("*") if p.is_file()]

    for p in daftar_berkas:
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
