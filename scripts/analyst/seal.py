#!/usr/bin/env python
"""Research output, readable only with the project's own key.

The repository is public, and so are the job log and the artifacts of every run.
A run therefore writes its findings into files, packs them, and encrypts the
pack for `data/analyst_eval/reader.pem`. The private key is not in the
repository, not in a GitHub secret and not on the runner.

    python scripts/analyst/seal.py data/research --out data/research.sealed   # also prints it
    python scripts/analyst/seal.py --open job.log --key reader.key --out out/ # from a log or a .sealed file
"""

from __future__ import annotations

import argparse
import base64
import io
import re
import subprocess
import tarfile
from pathlib import Path

CERTIFICATE = Path(__file__).resolve().parents[2] / "data" / "analyst_eval" / "reader.pem"
BEGIN, END = "-----BEGIN SEALED RESEARCH-----", "-----END SEALED RESEARCH-----"


def seal(folder: Path, certificate: Path = CERTIFICATE) -> str:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as tar:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            tar.add(path, arcname=str(path.relative_to(folder)))
    done = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes-256-cbc", "-outform", "DER", str(certificate)], input=buffer.getvalue(), capture_output=True, check=True)
    text = base64.b64encode(done.stdout).decode()
    return "\n".join([BEGIN, *(text[i : i + 2000] for i in range(0, len(text), 2000)), END])


def unseal(text: str, key: Path, out: Path, certificate: Path = CERTIFICATE) -> int:
    """Every pack found in `text`; a job log puts a timestamp before each line."""
    found = 0
    for block in re.findall(f"{BEGIN}(.*?){END}", text, re.S):
        lines = (re.sub(r"^\S*\d{4}-\d\d-\d\dT[\d:.]+Z\s*", "", line.replace("\ufeff", "")).strip() for line in block.splitlines())
        raw = base64.b64decode("".join(line for line in lines if re.fullmatch(r"[A-Za-z0-9+/=]+", line)))
        plain = subprocess.run(["openssl", "cms", "-decrypt", "-binary", "-inform", "DER", "-inkey", str(key), "-recip", str(certificate)], input=raw, capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(plain), mode="r:xz") as tar:
            tar.extractall(out, filter="data")
        found += 1
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path, nargs="?")
    ap.add_argument("--open", type=Path, help="a job log or a .sealed file to read")
    ap.add_argument("--key", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.open:
        if not a.key:
            ap.error("--open needs --key")
        a.out.mkdir(parents=True, exist_ok=True)
        print(f"{unseal(a.open.read_text(encoding='utf-8', errors='replace'), a.key, a.out)} packs opened into {a.out}")
        return
    if not a.folder or not a.folder.is_dir():
        ap.error("a folder to seal is needed")
    text = seal(a.folder)
    a.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
