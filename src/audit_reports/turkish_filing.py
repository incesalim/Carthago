"""The Turkish original of a bank's report, for the reader of statements and footnotes.

The reader knows the regulator's Turkish row names. The copy in R2 comes from
wherever the scraper found the report first, and for some banks that is the
bank's English translation (all of TSKB, some of AKBNK), or nothing at all.
The regulator's registry (`bddk_registry_source.py`) holds what the bank filed,
in Turkish, for every bank and quarter; it is asked only when R2 cannot serve.
"""

from __future__ import annotations

import io
import re
import time
import zipfile
from pathlib import Path

import requests

_WORDS = {"tr": re.compile(r"\b(?:ve|ile|olarak|için)\b"), "en": re.compile(r"\b(?:the|and|of|for)\b")}


def is_turkish(pdf: Path) -> bool:
    """False for an English translation and for a scan without a text layer."""
    import fitz  # PyMuPDF

    seen = {"tr": 0, "en": 0}
    with fitz.open(pdf) as doc:
        for page in doc:
            text = page.get_text().lower()
            for language, words in _WORDS.items():
                seen[language] += len(words.findall(text))
    return seen["tr"] >= 50 and seen["tr"] > seen["en"]


def registry_links(banks: list[str]) -> dict[tuple[str, str, str], str]:
    """(ticker, period, kind) → download link of every report in the regulator's registry since 2022."""
    from src.audit_reports import bddk_registry_source as registry

    links = {(b, p, k): url for b, p, k, url in registry.bddk_registry_targets({b: {} for b in banks})}
    if registry.BDDK_REGISTRY_FAILURES:
        raise RuntimeError(f"registry listing not read: {registry.BDDK_REGISTRY_FAILURES[0]}")
    return links


def download_from_registry(url: str, target: Path) -> None:
    """One filed report, taken out of the registry's zip."""
    from scripts.sync_audit_reports import UA, _report_member, _strip_java_header
    from src.scrapers._http import bddk_verify

    for attempt in range(4):
        try:
            answer = requests.get(url, headers=UA, timeout=120, verify=bddk_verify())
            answer.raise_for_status()
            break
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(5 * 2**attempt)
    body = _strip_java_header(answer.content)
    for _ in range(3):  # a zip may hold another zip
        if not body.startswith(b"PK"):
            break
        with zipfile.ZipFile(io.BytesIO(body)) as bundle:
            names = [n for n in bundle.namelist() if n.lower().endswith(".pdf")]
            zips = [n for n in bundle.namelist() if n.lower().endswith(".zip")]
            if names:
                body = _report_member(bundle, names)
            elif len(zips) == 1:
                body = bundle.read(zips[0])
            else:
                raise ValueError("the registry's zip holds no PDF")
    if not body.startswith(b"%PDF"):
        raise ValueError("the registry's file is not a PDF")
    target.write_bytes(body)


def fetch_turkish(r2_key: str | None, registry_url: str | None, target: Path) -> str:
    """Put the Turkish report at `target`; returns where it came from."""
    from src.audit_reports import r2_storage

    refused = "not in R2"
    if r2_key:
        r2_storage.download_to(r2_key, target)
        if is_turkish(target):
            return f"r2:{r2_key}"
        refused = "the copy in R2 is not a Turkish text"
    if not registry_url:
        raise ValueError(f"{refused}, and the registry does not list the filing")
    download_from_registry(registry_url, target)
    if not is_turkish(target):
        raise ValueError(f"{refused}, and the registry's copy has no Turkish text either")
    return f"bddk:{registry_url.rsplit('/', 1)[-1]}"
