"""The Turkish original of a bank's report, for the reader of statements and footnotes.

The reader knows the regulator's Turkish row names. The copy in R2 comes from
wherever the scraper found the report first, and for some banks that is the
bank's English translation (all of TSKB, some of AKBNK), a file whose tables
are pictures (some of FIBA), or nothing at all.
The regulator's registry (`bddk_registry_source.py`) holds what the bank filed,
in Turkish, for every bank and quarter; it is asked only when R2 cannot serve.
For the few filings it lists but does not deliver, `BANK_PAGES` names the
original on the bank's own site.
"""

from __future__ import annotations

import io
import re
import time
import zipfile
from pathlib import Path

import requests

_WORDS = {"tr": re.compile(r"\b(?:ve|ile|olarak|için)\b"), "en": re.compile(r"\b(?:the|and|of|for)\b")}

_HAYATK, _COLENDI = "https://hayatfinans.com.tr/getmedia/", "https://www.colendibank.com/docs/finansal-raporlar/"
_HALKB = "https://www.halkbank.com.tr/content/dam/corporate-website/tr/dokumanlar/yatirimci-iliskileri/finansal-tablolar-ve-bagimsiz-denetim-raporlari/"
_QNBFB = "https://www.qnb.com.tr/medium/document-file-"
BANK_PAGES = {  # the registry answers with an error page, holds a Word file, or does not list them (seen 2026-12-31)
    ("COLENDI", "2025Q3", "unconsolidated"): _COLENDI + "2025-09-30-konsolide-olmayan-bagimsiz-denetim-raporu.pdf",
    ("HALKB", "2026Q2", "unconsolidated"): _HALKB + "2026/T%C3%BCrkiye%20Halk%20Bankas%C4%B1%20A%C5%9E%20Konsolide%20Olmayan%20Rapor%2030.06.2026.pdf",
    ("HAYATK", "2023Q1", "unconsolidated"): _HAYATK + "48ee474a-465d-4032-94bf-09522d8cb68f/denetimraporu31mart2023-08-23-2023-15-43-43",
    ("HAYATK", "2023Q2", "unconsolidated"): _HAYATK + "e8f2ea35-6608-40d2-a203-4f67539442a5/30-06-2023-denetim-raporu-08-23-2023-15-44-6",
    ("HAYATK", "2025Q3", "unconsolidated"): _HAYATK + "6cde72af-873b-41bf-bd00-4ac645134614/HAYAT-FINANS-KATILIM-BANKASI-30-09-2025-BDDK-SOLO-TR",
    ("QNBFB", "2026Q2", "consolidated"): _QNBFB + "4666.vsf",
    ("QNBFB", "2026Q2", "unconsolidated"): _QNBFB + "4665.vsf",
}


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
    """(ticker, period, kind) → download link of every report in the regulator's registry since 2022, or on the bank's page."""
    from src.audit_reports import bddk_registry_source as registry

    links = {(b, p, k): url for b, p, k, url in registry.bddk_registry_targets({b: {} for b in banks})}
    if registry.BDDK_REGISTRY_FAILURES:
        raise RuntimeError(f"registry listing not read: {registry.BDDK_REGISTRY_FAILURES[0]}")
    return links | {k: url for k, url in BANK_PAGES.items() if k[0] in banks}


def download_filed(url: str, target: Path) -> None:
    """One filed report, taken out of the registry's zip, or as the bank publishes it."""
    from scripts.sync_audit_reports import UA, _report_member, _strip_java_header
    from src.scrapers._http import bddk_verify

    trusted = bddk_verify() if "bddk.org.tr" in url else True
    for attempt in range(4):
        try:
            answer = requests.get(url, headers=UA, timeout=(20, 120), verify=trusted)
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
        raise ValueError("the filed report is not a PDF")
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
    download_filed(registry_url, target)
    if not is_turkish(target):
        raise ValueError(f"{refused}, and the registry's copy has no Turkish text either")
    return f"{'bddk' if 'bddk.org.tr' in registry_url else 'bank'}:{registry_url.rsplit('/', 1)[-1]}"
