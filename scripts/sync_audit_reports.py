"""Cron-friendly audit-report sync: scrape new PDFs → R2 → extract → local DB.

After this runs, scripts/push_to_d1.py syncs the new bank_audit_* rows to D1.
Designed for the weekly GitHub Actions cron — no local PDF storage required;
PDFs live in R2, extraction happens on the runner's tmpfs.

Pipeline:
  1. Read data/banks/audit_report_urls.json for the canonical list of
     (ticker, period, kind, url) targets; add what IR-page discovery finds and
     what BDDK's own registry lists for partitions neither of those targets
     (src/audit_reports/discovery.py, src/audit_reports/bddk_registry_source.py).
  2. For each target: check if PDF already exists in R2 under
     <ticker_lower>/<TICKER>_<period>_<kind>.pdf. If not, fetch + upload.
  3. List R2 → find PDFs not yet in bank_audit_extractions (success=1).
  4. For each pending PDF: download to a temp file, run extractor, upsert
     into local SQLite (data/bddk_data.db).
  5. Done. Caller is expected to run push_to_d1.py next to sync to D1.

Idempotent end-to-end. Safe to re-run any time.

Env vars required:
  R2_ACCOUNT_ID R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY [R2_BUCKET]

Usage:
  python scripts/sync_audit_reports.py [--workers 16] [--no-scrape] [--no-extract]
  python scripts/sync_audit_reports.py --only-bank AKBNK   # one bank only
  python scripts/sync_audit_reports.py --only-bank AKBNK,GARAN
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path

import fitz  # PyMuPDF — front-matter text for the consolidation-basis guard
import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from src.audit_reports import r2_storage  # noqa: E402
from src.audit_reports.bddk_registry_source import (  # noqa: E402
    BDDK_REGISTRY_FAILURES, bddk_registry_targets, is_bddk_registry_url)
from src.audit_reports.discovery import DISCOVERY_FAILURES, discover_targets  # noqa: E402
from src.audit_reports.extractor import extract  # noqa: E402
from src.audit_reports.loader import upsert_report  # noqa: E402
from src.audit_reports.units import UnitContext  # noqa: E402
from src.audit_reports.schema import init_schema  # noqa: E402
from src.scrapers._http import bddk_verify  # noqa: E402


CONFIG = REPO_ROOT / "data" / "banks" / "audit_report_urls.json"
DB_PATH = REPO_ROOT / "data" / "bddk_data.db"

# The systemic-failure alarm's own exit code, distinct from 1 (a crash) so a
# caller can tell "the run finished and the numbers look wrong" from "the run
# died". The difference is load-bearing: the alarm fires AFTER extraction has
# written the local DB, so the caller must still upload the snapshot and push
# before failing the job. A crash must persist nothing. See the guard at the
# bottom of main().
EXIT_SYSTEMIC = 8

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Accept": "application/pdf,application/octet-stream,*/*",
}
# Banks whose CDN blocks bare requests — supply Referer to bypass.
#
# ⚠️ A Referer does NOT rescue VAKBN or ZIRAATK, and both were tried and removed
# on 2026-08-13. Their 2026Q2 files are the only four targets in the fleet that
# refuse this runner: without a Referer both answer `not-pdf:b'<!DOCTYP'` inside
# a second, and *with* one ZIRAATK returns a different reject page while VAKBN
# stops answering at all and burns the full 120s timeout — strictly worse, since
# a hanging target is what fed the systemic alarm that stalled this lane for six
# days. The same URLs with the exact headers above return the real 2.8 MB
# documents from a Turkish address, so the block is on who is asking, not what
# is asked for, and no header fixes that. Route those two through BdrUyg when it
# publishes the quarter (see AUDIT_BANK_CATALOG.md).
REFERERS = {
    "TSKB":   "https://www.tskb.com.tr/en/investor-relations/financial-information",
    "QNBFB":  "https://www.qnb.com.tr/en/investor-relations/financial-information",
    "PASHA":  "https://www.pashabank.com.tr/tr/yatirimci-iliskileri",
    "AKTIF":  "https://www.aktifbank.com.tr/hakkimizda/finansal-bilgiler/denetim-raporlari",
    "VAKIFK": "https://www.vakifkatilim.com.tr/",
    "DUNYAK": "https://dunyakatilim.com.tr/yatirimci-iliskileri",
}

def _restrict_to_latest_period(rows: list, t_idx: int = 0, p_idx: int = 1) -> list:
    """Keep only the rows for each ticker's most-recent period.

    Periods are formatted YYYYQN, so a plain lexicographic max is chronological
    ('2026Q1' > '2025Q4'). Used by --latest-period so a per-bank trigger only
    touches the newest published quarter, not the bank's full history."""
    latest: dict[str, str] = {}
    for r in rows:
        t, p = r[t_idx].upper(), r[p_idx].upper()
        if t not in latest or p > latest[t]:
            latest[t] = p
    return [r for r in rows if r[p_idx].upper() == latest[r[t_idx].upper()]]


# ---------------------------------------------------------------------------
# Step 1+2: scrape new PDFs into R2
# ---------------------------------------------------------------------------
def _strip_java_header(body: bytes) -> bytes:
    """Drop the 27-byte Java ObjectOutputStream header some CMS wrappers put in
    front of a PDF. The document behind it is intact."""
    if body[:4] == b"\xac\xed\x00\x05" and b"%PDF" in body[:64]:
        return body[body.find(b"%PDF"):]
    return body


def fetch_pdf_bytes(url: str, ticker: str) -> tuple[bytes | None, str]:
    """Fetch a URL → return (bytes, note). Handles VAKIFK wrapper + ZIP."""
    headers = dict(UA)
    if ticker in REFERERS:
        headers["Referer"] = REFERERS[ticker]
    # BDDK serves only the leaf cert (no GlobalSign intermediate); browsers chase
    # AIA, Python does not. Verify against certifi + the vendored intermediate —
    # full verification, not a bypass. Used by the BdrUyg-sourced banks (TAKAS).
    verify = bddk_verify() if "bddk.org.tr" in url else True
    # Transient resets are per-request, not per-host: on 2026-10-31
    # akbankinvestorrelations.com served AKBNK's consolidated PDF to a runner
    # ten seconds before resetting the unconsolidated one — twice, costing two
    # dispatches and a manual R2 rescue. One cheap retry heals that class.
    # Permanently runner-blocked hosts (denizbank, icbc) fail every attempt
    # regardless; they cost three tries, nothing more.
    r = None
    for attempt in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=120,
                             allow_redirects=True, verify=verify)
            break
        except requests.RequestException as e:
            if attempt == 2:
                return None, f"err:{type(e).__name__}"
            time.sleep(5 * (attempt + 1))
    if r is None:  # pragma: no cover — every loop path returns or breaks
        return None, "err:unreachable"
    if r.status_code != 200:
        return None, f"http:{r.status_code}"
    body = r.content
    # VAKIFK CMS bug: PDFs wrapped in 27-byte Java ObjectOutputStream header
    body = _strip_java_header(body)
    # ZIP-wrapped PDFs (some VAKBN solo files; every BdrUyg download)
    if body[:4] == b"PK\x03\x04":
        try:
            zf = zipfile.ZipFile(io.BytesIO(body))
        except zipfile.BadZipFile:
            return None, "bad-zip"
        pdf_names = [n for n in zf.namelist() if n.lower().endswith(".pdf")]
        if not pdf_names:
            return None, "no-pdf-in-zip"
        body = _report_member(zf, pdf_names)
    if not body.startswith(b"%PDF"):
        return None, f"not-pdf:{body[:8]!r}"
    return body, "ok"


def classify_report_basis(text: str) -> str | None:
    """Classify a BRSA report's consolidation basis from its (front-matter) text.

    Returns 'consolidated', 'unconsolidated', or None when it can't tell
    CONFIDENTLY (image-only cover, or genuinely mixed front matter). Callers must
    never act on None — the guard only blocks on a confident, opposite verdict.

    Keys on the DECLARATIVE title/auditor phrase — "Konsolide [Olmayan] Finansal …"
    / "[Un]consolidated Financial …" — NOT raw "konsolide" mentions: an
    unconsolidated report still names its consolidated group in the notes, so bare
    counts false-flag it (measured: it did, on PASHA/ODEA/TFKB). Two normalisations
    are load-bearing: Turkish uppercase İ (U+0130) lowercases to 'i' + a combining
    dot (U+0307), so an ALL-CAPS "KONSOLİDE OLMAYAN" title scores ZERO against
    "konsolide" until the dot is stripped; and a title split across lines only
    matches once whitespace is collapsed. The phrase discriminates by construction:
    "konsolide olmayan finansal" does NOT contain "konsolide finansal" (olmayan sits
    between the words), and "consolidated financial" ⊂ "unconsolidated financial"
    (subtracted)."""
    t = re.sub(r"\s+", " ", text.lower().replace("̇", ""))  # strip İ→i̇ combining dot
    unco = (t.count("konsolide olmayan finansal") + t.count("unconsolidated financial")
            + t.count("non-consolidated financial") + t.count("bank only financial"))
    conso = (t.count("konsolide finansal") + t.count("consolidated financial")
             - t.count("unconsolidated financial") - t.count("non-consolidated financial"))
    hi, lo, basis = ((conso, unco, "consolidated") if conso >= unco
                     else (unco, conso, "unconsolidated"))
    return basis if hi >= 2 and hi > lo else None


def report_basis_from_pdf(body: bytes, max_pages: int = 3) -> str | None:
    """Consolidation basis of a report PDF, read from its first `max_pages` pages —
    the cover + independent-auditor's-report header, which name the report's OWN
    basis. Kept deliberately SHALLOW (3 pages): a bank with subsidiaries references
    its separately-published *consolidated* group statements in the notes, so a
    wider window flips its UNCONSOLIDATED report to 'consolidated' (measured: TSKB
    pg1-3 unco=2/conso=0, but pg1-10 unco=6/conso=7). In pg1-3 the two bases
    separate cleanly. None if the PDF is unreadable or its cover is image-only."""
    try:
        with fitz.open(stream=body, filetype="pdf") as doc:
            text = " ".join(doc[i].get_text() for i in range(min(max_pages, len(doc))))
    except Exception:
        return None
    return classify_report_basis(text)


# --- is this object actually a report? ---------------------------------------
#
# A bank's IR page can serve a KAP *notification* — a dozen pages of cover sheet
# and "General Information" — in place of the filing. TSKB has served exactly
# that for 2026Q2 since 2026-08-01: 14 pages, no reporting-unit line, no BRSA
# section headings.
#
# On its own that is only a nuisance. The damage was `exists(key)` being treated
# as "acquired": once the cover sheet sat in R2, every later acquisition run
# skipped that partition, so the day the real report appeared nothing would have
# fetched it. An invalid object made the partition permanently pending.
#
# The thresholds are deliberately loose. This separates a ~14-page notification
# from a ~90-300-page filing; it is not a quality judgement, and the smallest
# genuine report in the corpus is comfortably clear of it.
_MIN_REPORT_PAGES = 40

# Every BRSA filing prints its reporting unit ("Bin/Milyon Türk Lirası") and
# carries the numbered Bölüm structure. A KAP notification has neither.
_REPORT_MARKERS = (
    r"B[İIi]R[İIi]NC[İIi]\s+B[ÖO]L[ÜU]M|[İIi]K[İIi]NC[İIi]\s+B[ÖO]L[ÜU]M"
    r"|BE[ŞS][İIi]NC[İIi]\s+B[ÖO]L[ÜU]M|SECTION\s+(?:ONE|TWO|FIVE)"
    r"|Bin\s+T[üu]rk\s+Liras[ıi]|Milyon\s+T[üu]rk\s+Liras[ıi]"
    r"|Thousand\s+(?:of\s+)?Turkish\s+Lira"
)
_REPORT_MARKER_RX = re.compile(_REPORT_MARKERS, re.I)

# How many leading pages `report_validity` reads looking for those markers.
#
# ⚠️ This was 6, and 6 is below the ANNUAL filings. A Q4 report prints the full
# independent auditor's report before the numbered Bölüm structure begins, so its
# first marker lands well past where a quarterly's does. Measured over 60 random
# Q4 filings from R2 (2026-08-12), first-marker page, 0-indexed:
#
#     page 1: 11   page 3: 2   page 5: 8   page 7: 4   page 9: 2
#     page 2: 18   page 4: 2   page 6: 9   page 8: 4   none: 0
#
# **19 of 60 — 32% of Q4 filings — sat beyond a 6-page window**, and a
# non-Q4 sample never exceeded page 4. Max observed anywhere is 9.
#
# The consequence was not a wrong number, it was permanent churn: a stored PDF
# judged not-a-report sends the scraper back to the bank's site on EVERY run
# (see the `replacing` branch in scrape_to_r2), so ~80 genuine filings were
# re-downloaded from R2 and re-fetched from source daily. Where the source was
# slow — AKTIF, COLENDI, VAKBN, EXIM — that surfaced as the [FAIL] timeouts
# that fired the systemic alarm and stalled the lane for six days.
#
# 16 is ~1.8x the observed tail. Widening is cheap (a text extract on ten more
# pages of a 130-page document) and bounded against false positives by the page
# floor below — see _KAP_COVER_RX. Verified by tests/test_report_validity.py.
_HEAD_PAGES = 16

# The KAP notification's own fingerprint, so a positive identification is
# possible rather than only an absence of evidence.
#
# ⚠️ Only ever consulted BELOW _MIN_REPORT_PAGES, and that ordering is the whole
# safety of it. "Kamuyu Aydınlatma Platformu" is an ordinary Turkish sentence —
# a bank that describes its own past disclosures prints it in the notes, and the
# 16-page window reaches those notes. ICBCT's 2026Q2 filings say it on page 8,
# recounting a 2015 share transfer, and both were refused as cover sheets:
# 91 real pages of statements, `basis` read correctly, thrown away by a phrase.
# The fingerprint tells apart two SHORT documents; it cannot tell anything about
# a long one, where the page floor and the marker check already decide.
_KAP_COVER_RX = re.compile(
    r"KAMUYU\s+AYDINLATMA\s+PLATFORMU|Monthly\s+Notification"
    r"|Bank\s+Financial\s+Report\b.{0,40}?Notification",
    re.I | re.S)


def report_validity(body: bytes) -> tuple[bool, str]:
    """(is_a_real_report, reason). Cheap, deterministic, fitz-only.

    Returns False for a KAP cover sheet, a truncated fragment, or anything
    whose text layer carries none of a filing's structural markers. The reason
    is carried through to the log so a skipped partition says WHY.
    """
    try:
        with fitz.open(stream=body, filetype="pdf") as doc:
            pages = len(doc)
            head = " ".join(doc[i].get_text()
                            for i in range(min(_HEAD_PAGES, pages)))
    except Exception as e:                                      # noqa: BLE001
        return False, f"unreadable:{type(e).__name__}"
    if pages < _MIN_REPORT_PAGES:
        # Short. The fingerprint's job is to say WHICH kind of short — a KAP
        # notification rather than a truncated download — so the log names the
        # cause. Both verdicts refuse; only the reason differs.
        if _KAP_COVER_RX.search(head):
            return False, f"kap-cover-sheet:{pages}pp"
        return False, f"too-short:{pages}pp"
    if not _REPORT_MARKER_RX.search(head):
        return False, f"no-report-markers:{pages}pp"
    return True, f"ok:{pages}pp"


# Documents a registry zip carries BESIDE the financial report, by filename.
# Neither is a filing: the interim activity report carries no statements, and
# the responsibility statement is the executives' one-page signed declaration.
_ZIP_COMPANIONS = ("faaliyet", "sorumluluk")


def _report_member(zf: zipfile.ZipFile, pdf_names: list[str]) -> bytes:
    """The financial report out of a zip's PDFs.

    Companions are set aside by name first, exactly as the activity report
    always was. What changed is 2026Q3: ANADOLU's zips gained a
    "Sorumluluk Beyanı" that sorts ahead of the report, and taking the first
    remaining PDF handed the whole bank a `too-short:1pp` refusal. With more
    than one candidate left, the one that IS a report wins — so the next
    companion nobody has named yet costs nothing either. If none validates,
    the first candidate is returned untouched and refused by the caller's own
    validity check, which is where the verdict and its reason belong.

    Each member is unwrapped first. Five of the registry's 2026Q3 zips —
    DUNYAK, EMLAK (both), EXIM, VAKIFK — hold their PDF behind the same
    27-byte Java header VAKIFK's own site uses, and the header was being
    stripped from the download, not from the file inside it.
    """
    reports = [n for n in pdf_names
               if not any(c in n.lower() for c in _ZIP_COMPANIONS)]
    pick = reports or pdf_names
    if len(pick) > 1:
        valid = []
        for name in pick:
            data = _strip_java_header(zf.read(name))
            if report_validity(data)[0]:
                valid.append((len(data), data))
        if valid:
            return max(valid, key=lambda t: t[0])[1]
    return _strip_java_header(zf.read(pick[0]))


def record_pdf_validity(db_path: Path,
                        verdicts: dict[tuple[str, str, str], str | None]) -> int:
    """Persist which R2 objects are not reports, and clear the ones that now are.

    Coverage needs the answer without downloading 1,061 PDFs per sync, and the
    flag has to CLEAR itself the moment a real report replaces a cover sheet —
    otherwise the fix trades one permanent state for another.
    """
    if not verdicts:
        return 0
    db_path.parent.mkdir(parents=True, exist_ok=True)
    changed = 0
    with sqlite3.connect(str(db_path)) as conn:
        init_schema(conn)
        for (b, p, k), reason in verdicts.items():
            if reason is None:
                cur = conn.execute(
                    "DELETE FROM bank_audit_invalid_pdfs WHERE bank_ticker=? "
                    "AND period=? AND kind=?", (b, p, k))
                changed += max(cur.rowcount, 0)
            else:
                previous = conn.execute(
                    "SELECT reason FROM bank_audit_invalid_pdfs "
                    "WHERE bank_ticker=? AND period=? AND kind=?", (b, p, k)
                ).fetchone()
                # A scheduled recheck of the same invalid object is evidence in
                # the log, not new production data. Keep checked_at stable so a
                # quiet earnings-window run writes neither SQLite nor D1/R2.
                if previous is None or previous[0] != reason:
                    conn.execute(
                        "INSERT OR REPLACE INTO bank_audit_invalid_pdfs "
                        "(bank_ticker, period, kind, reason, checked_at) "
                        "VALUES (?,?,?,?,CURRENT_TIMESTAMP)", (b, p, k, reason))
                    changed += 1
        conn.commit()
    return changed


def verify_basis_in_r2(workers: int = 16,
                       only: set[str] | None = None) -> list[tuple[str, str, str, str]]:
    """Sweep EXISTING R2 audit PDFs and report any whose front matter confidently
    declares the OPPOSITE basis to their key's `kind` — the wrong-PDF class the
    acquisition guard blocks going forward, applied retroactively to the archive.
    (The scrape guard only sees NEW fetches; existing keys are skipped, so a
    poisoned object already in R2 needs this sweep.) Returns the mismatches."""
    pdfs = r2_storage.list_audit_pdfs()
    if only:
        pdfs = [p for p in pdfs if p[0].upper() in only]

    def _check(p: tuple[str, str, str, str]):
        ticker, period, kind, key = p
        try:
            body = r2_storage.download_bytes(key)
        except Exception as e:  # noqa: BLE001
            return (ticker, period, kind, f"err:{type(e).__name__}")
        basis = report_basis_from_pdf(body)
        return (ticker, period, kind, basis) if basis is not None and basis != kind else None

    print(f"[verify-basis] scanning {len(pdfs)} R2 PDFs · {workers} parallel", flush=True)
    mism: list[tuple[str, str, str, str]] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for fut in as_completed(ex.submit(_check, p) for p in pdfs):
            r = fut.result()
            if r is None:
                continue
            mism.append(r)
            ticker, period, kind, det = r
            tag = "ERR" if det.startswith("err:") else "MISMATCH"
            print(f"  [{tag}] {ticker:<8} {period} {kind:<14} key=kind:{kind} "
                  f"pdf:{det}", flush=True)
    print(f"[verify-basis] {len(mism)} flagged of {len(pdfs)} scanned", flush=True)
    return mism


def scrape_to_r2(
    workers: int = 16, only: set[str] | None = None, latest_period: bool = False,
    db_path: Path | None = None,
) -> dict[str, int]:
    """Build the target list from three sources; upload any new PDFs to R2.

    The hand-maintained ``audit_report_urls.json`` first, then what IR-page
    discovery finds, then what BDDK's registry lists for the partitions neither
    of those names. Each source only adds ``(ticker, period, kind)`` keys no
    earlier source claimed, so precedence is the config, then the bank's own
    site, then the regulator's copy.

    If ``only`` is given (a set of upper-case tickers), restrict the scrape to
    just those banks. If ``latest_period`` is set, restrict each bank to its
    newest quarter only (across all kinds)."""
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    targets: list[tuple[str, str, str, str]] = []  # ticker, period, kind, url
    seen: set[tuple[str, str, str]] = set()  # (ticker, period, kind) — dedup
    # (ticker, period, url) the config already binds. A document cannot be two
    # consolidation bases, so a discovered target proposing a URL the config has
    # already placed under a different kind is a skeleton misread, not a find.
    claimed: set[tuple[str, str, str]] = set()
    for ticker, b in cfg["banks"].items():
        if only and ticker.upper() not in only:
            continue
        # Static, hand-maintained URLs.
        for kind, period_map in b.get("urls", {}).items():
            normalised = "unconsolidated" if kind == "unconsolidated_zip" else kind
            for period, url in period_map.items():
                key = (ticker.upper(), period.upper(), normalised)
                claimed.add((ticker.upper(), period.upper(), url))
                if key in seen:
                    continue
                seen.add(key)
                targets.append((ticker, period, normalised, url))
        # Auto-discovered URLs. Augments the config so new quarters are picked
        # up without a hand-edit; on failure it returns [] and we keep the static
        # targets above. Never adds a duplicate (ticker, period, kind).
        for period, kind, url in discover_targets(ticker, b):
            key = (ticker.upper(), period.upper(), kind)
            if key in seen:
                continue
            # ⚠️ Discovery assigns `kind` by matching a filename skeleton, which
            # is a guess whenever the bank drops the basis marker from the name.
            # VAKIFK's 2026Q2 is `vakif-katilim-bankasi_30_06_2026.pdf` where Q1
            # had `_tr_solo` / `_tr_konsolide`, so discovery offered the ONE
            # published document as `consolidated` while the config — and the
            # document's own front matter — say unconsolidated. The basis guard
            # refused it correctly, but as `[FAIL]`, every run, forever: it can
            # only clear when Vakıf Katılım publishes a consolidated report that
            # nothing here controls. A permanent failure is not free — it sits in
            # the systemic alarm's numerator, so three unrelated transient
            # failures on some future day would take the ratio to 100% and turn
            # the job red for nothing.
            if (ticker.upper(), period.upper(), url) in claimed:
                print(f"[discover] {ticker}: skipping {period} {kind} — the config "
                      f"already binds this URL to a different kind", flush=True)
                continue
            seen.add(key)
            targets.append((ticker, period, kind, url))
    # The registry fallback: one listing for the whole fleet, read once, naming
    # only the partitions no source above targets (see bddk_registry_source).
    # Fail-safe like discovery — an unreadable registry costs this fallback,
    # never the run — and carried out in BDDK_REGISTRY_FAILURES for the job summary.
    for ticker, period, kind, url in bddk_registry_targets(
            cfg["banks"], only=only, skip=set(seen)):
        if (ticker, period, kind) in seen:
            continue
        seen.add((ticker, period, kind))
        targets.append((ticker, period, kind, url))
    if latest_period:
        targets = _restrict_to_latest_period(targets)

    counts = {"new": 0, "replaced": 0, "skipped": 0, "pending": 0, "failed": 0}
    # (bank, period, kind) -> reason | None. None clears a previous refusal.
    verdicts: dict[tuple[str, str, str], str | None] = {}

    def _one(t: tuple[str, str, str, str]) -> tuple[str, str, str, str, int]:
        ticker, period, kind, url = t
        key = r2_storage.make_key(ticker, period, kind)
        # `exists(key)` is not "acquired" — the object has to BE a report.
        # A KAP cover sheet stored under the key used to make the partition
        # permanently pending: every later run skipped it on the strength of the
        # key existing, so the day the real filing appeared nothing fetched it.
        # Re-check the source instead, and replace the object when the real one
        # turns up.
        replacing = ""
        try:
            if r2_storage.exists(key):
                with tempfile.TemporaryDirectory() as td:
                    have = Path(td) / "have.pdf"
                    r2_storage.download_to(key, have)
                    ok, why = report_validity(have.read_bytes())
                if ok:
                    return ticker, period, kind, "skip", 0
                replacing = why
        except Exception as e:
            return ticker, period, kind, f"err:r2head:{e}", 0
        body, note = fetch_pdf_bytes(url, ticker)
        if body is None:
            if note == "no-pdf-in-zip" and is_bddk_registry_url(url):
                # A registry ROW is not a promise of a PDF: QNB files its copy
                # as .docx + .xls (2026Q3, both bases). Nothing here can read
                # that and nothing here controls when a PDF replaces it, so it
                # is that bank's "not published yet" — pending, looked at again
                # next run, outside the alarm's numerator. A config-bound zip
                # keeps the same note as a failure: there the URL is ours, and
                # a zip with no PDF in it is our mistake.
                note = f"not-a-report:{note}"
            return ticker, period, kind, note, 0
        # Never replace — or store — one invalid object with another. A source
        # still serving the notification leaves the partition pending, and the
        # next run looks again.
        ok, why = report_validity(body)
        if not ok:
            return ticker, period, kind, f"not-a-report:{why}", 0
        # Consolidation-basis guard: refuse to store a PDF whose OWN front matter
        # confidently declares the opposite basis to this key's `kind`. This is how
        # GARAN's poisoned "Unconsolidated" URL (serves the consolidated report) and
        # KUVEYT's mis-listed consolidated URL (the unconsolidated file) reached R2
        # under the wrong key. A confident-opposite verdict is a filing/URL error,
        # not ours — never overwrite a good key with it; flag for a human.
        basis = report_basis_from_pdf(body)
        if basis is not None and basis != kind:
            return ticker, period, kind, f"basis-mismatch:has-{basis}", 0
        try:
            r2_storage.upload_bytes(body, key)
        except Exception as e:
            return ticker, period, kind, f"err:r2put:{e}", 0
        return ticker, period, kind, ("replaced" if replacing else "ok"), len(body)

    if DISCOVERY_FAILURES:
        # Loud in the log, and echoed to stderr so the job summary carries it.
        # Each of these banks silently fell back to whatever static config holds
        # — which for a new quarter is usually nothing at all.
        names = ", ".join(t for t, _ in DISCOVERY_FAILURES)
        print(f"[discover] {len(DISCOVERY_FAILURES)} bank(s) fell back to static "
              f"config after a failed discovery: {names}", flush=True)
    if BDDK_REGISTRY_FAILURES:
        # One line, not one per bank: the registry is a single host, so when it
        # refuses it refuses for the whole fleet.
        print(f"[bddk-registry] listing unreadable — the registry fallback added "
              f"nothing this run: {BDDK_REGISTRY_FAILURES[-1]}", file=sys.stderr,
              flush=True)
    print(f"[scrape] {len(targets)} targets · {workers} parallel · uploading to R2")
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for fut in as_completed(ex.submit(_one, t) for t in targets):
            ticker, period, kind, note, size = fut.result()
            if note == "skip":
                counts["skipped"] += 1
            elif note in ("ok", "replaced"):
                counts["new"] += 1
                counts["replaced"] += note == "replaced"
                tag = "REPL" if note == "replaced" else "NEW "
                if counts["new"] % 10 == 1 or counts["new"] <= 10:
                    print(f"  [{tag}] {ticker:<8} {period} {kind:<14} {size/1024:.1f} KB")
                verdicts[(ticker, period, kind)] = None
            elif note.startswith("not-a-report:"):
                verdicts[(ticker, period, kind)] = note.split(":", 1)[1]
                # NOT a failure: the bank has not published yet. The partition
                # stays pending and the next run looks again.
                counts["pending"] += 1
                print(f"  [PEND] {ticker:<8} {period} {kind:<14} {note}", flush=True)
            else:
                counts["failed"] += 1
                print(f"  [FAIL] {ticker:<8} {period} {kind:<14} {note}", flush=True)
    print(f"[scrape] new={counts['new']} (replaced={counts['replaced']}) "
          f"skipped={counts['skipped']} pending={counts['pending']} "
          f"failed={counts['failed']}")
    if db_path is not None:
        record_pdf_validity(db_path, verdicts)
    return counts


# ---------------------------------------------------------------------------
# Step 3+4: extract pending PDFs from R2 → local DB
# ---------------------------------------------------------------------------
def list_r2_pdfs() -> list[tuple[str, str, str, str]]:
    """Thin alias preserved for callers that imported from this module."""
    return r2_storage.list_audit_pdfs()


def already_extracted(db_path: Path) -> set[tuple[str, str, str]]:
    if not db_path.exists():
        return set()
    with sqlite3.connect(str(db_path)) as conn:
        try:
            rows = conn.execute(
                "SELECT bank_ticker, period, kind FROM bank_audit_extractions WHERE success=1"
            ).fetchall()
            return set(rows)
        except sqlite3.OperationalError:
            return set()


def _worker_extract(args):
    """Worker process: pull PDF from R2, run extractor (BS/PL + credit-quality
    in one pass), return the report. Pickleable so it can cross the
    ProcessPool boundary."""
    ticker, period, kind, key, tmp_dir = args
    t0 = time.time()
    dest = Path(tmp_dir) / f"{ticker}_{period}_{kind}.pdf"
    try:
        r2_storage.download_to(key, dest)
    except Exception as e:
        return (ticker, period, kind, key, False, 0, 0, 0, 0, 0,
                time.time() - t0, f"r2get:{type(e).__name__}:{str(e)[:80]}",
                None, str(dest))
    # Do not extract an object that is not a report. A KAP cover sheet parses
    # without raising and yields a partition of near-empty statements, which
    # validates as "missing" rather than failing loudly — the quiet kind of
    # wrong. Acquisition now refuses to store one, but the archive already
    # holds some (TSKB 2026Q2), so the reader checks too.
    ok, why = report_validity(dest.read_bytes())
    if not ok:
        return (ticker, period, kind, key, False, 0, 0, 0, 0, 0,
                time.time() - t0, f"not-a-report:{why}", None, str(dest))
    # The P&L candidate gate checks identities at stored scale. An unreadable
    # unit still extracts at printed scale here; the parent refuses the
    # partition on the same read before anything is written.
    try:
        unit_scale = UnitContext.for_partition(period, str(dest)).factor
    except ValueError:
        unit_scale = 1
    try:
        rep = extract(str(dest), unit_scale=unit_scale)
    except Exception as e:
        return (ticker, period, kind, key, False, 0, 0, 0, 0, 0,
                time.time() - t0, f"extract:{type(e).__name__}:{str(e)[:80]}",
                None, str(dest))
    return (
        ticker, period, kind, key, True,
        len(rep.bs_assets), len(rep.bs_liabilities), len(rep.off_balance), len(rep.profit_loss),
        len(rep.credit_quality),
        time.time() - t0, "", rep, str(dest),
    )


def extract_from_r2(
    workers: int, db_path: Path = DB_PATH, only: set[str] | None = None,
    latest_period: bool = False, periods: set[str] | None = None,
    force: bool = False, overwrite_correct: bool = False,
) -> dict[str, int]:
    # `force` re-extracts already-done partitions; `overwrite_correct` additionally
    # lets the upsert overwrite statements whose stored data already validates.
    # Default (overwrite_correct=False) is non-destructive: re-extraction can fix
    # failing/missing statements but never replaces correct data with worse data.
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as conn:
        init_schema(conn)

    pdfs = list_r2_pdfs()
    if only:
        pdfs = [(t, p, k, key) for (t, p, k, key) in pdfs if t.upper() in only]
    if periods:
        want = {p.upper() for p in periods}
        pdfs = [(t, p, k, key) for (t, p, k, key) in pdfs if p.upper() in want]
    if latest_period:
        pdfs = _restrict_to_latest_period(pdfs)
    done = already_extracted(db_path)
    if force:
        # Re-extract even already-done partitions (upsert_report replaces them).
        # Targeted re-runs from the admin coverage matrix rely on this.
        todo = list(pdfs)
        print(f"[extract] {len(pdfs)} in R2 · force re-extract (ignoring {len(done)} already done)")
    else:
        todo = [(t, p, k, key) for (t, p, k, key) in pdfs if (t, p, k) not in done]
        print(f"[extract] {len(pdfs)} in R2 · {len(done)} already done · {len(todo)} to extract")
    if not todo:
        return {"ok": 0, "fail": 0, "not_a_report": 0,
                "validity_changed": 0}

    counts = {"ok": 0, "fail": 0, "not_a_report": 0}
    invalid: dict[tuple[str, str, str], str] = {}
    with tempfile.TemporaryDirectory(prefix="bddk_pdfs_") as tmp_dir:
        work = [(t, p, k, key, tmp_dir) for (t, p, k, key) in todo]
        with sqlite3.connect(str(db_path)) as conn, \
             ProcessPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(_worker_extract, w) for w in work]
            for fut in as_completed(futures):
                res = fut.result()
                (ticker, period, kind, key, succ,
                 bsa, bsl, obs, pl, cq,
                 secs, err, rep, path_str) = res
                if not succ:
                    if (err or "").startswith("not-a-report:"):
                        # Not an extraction failure: the object under this
                        # key is a notification, not a filing. Record it so
                        # coverage stops calling it pdf_present, and leave
                        # the partition pending for acquisition to replace.
                        counts["not_a_report"] += 1
                        invalid[(ticker, period, kind)] = err.split(":", 1)[1]
                        print(f"  [PEND] {ticker:<8} {period} {kind:<14} {err}",
                              flush=True)
                        continue
                    counts["fail"] += 1
                    print(f"  [FAIL] {ticker:<8} {period} {kind:<14} {err}", flush=True)
                    continue
                # `key` is the R2 KEY and `path_str` is the downloaded file. The
                # unit must be read from the FILE — a detector handed the key
                # would find no such path. Resolved here, before the writer
                # touches anything, so an unreadable unit aborts this partition
                # with its stored rows intact.
                try:
                    unit = UnitContext.for_partition(period, path_str)
                except ValueError as e:
                    counts["fail"] += 1
                    print(f"  [UNIT] {ticker:<8} {period} {kind:<14} {e}", flush=True)
                    continue
                # A store-time refusal — e.g. loans_by_sector's duplicate guard
                # on a filing whose prose pages parse as sector rows (KLNMA
                # 2025Q4 cons, 2026-09-18) — is THIS partition's failure, not
                # the fleet's. Extraction and unit failures are already
                # per-partition; the store step must be too, or one bad filing
                # blocks the spine rebuild, revalidation and push for every
                # other bank. Coverage then shows the partition failing, which
                # is the honest state, and the systemic alarm still fires if
                # failures pile up.
                try:
                    upsert_report(conn, ticker, period, kind, rep, key,
                                  force=overwrite_correct, unit=unit,
                                  source_pdf_path=path_str)
                except Exception as e:  # noqa: BLE001 — record, never abort the fleet
                    counts["fail"] += 1
                    print(f"  [FAIL] {ticker:<8} {period} {kind:<14} store: {e}",
                          flush=True)
                    continue
                invalid[(ticker, period, kind)] = None
                tag = "OK" if (bsa >= 20 and bsl >= 20 and pl >= 20) else "WARN"
                counts["ok"] += 1
                print(
                    f"  [{tag:<4}] {ticker:<8} {period} {kind:<14} "
                    f"BSA={bsa} BSL={bsl} OBS={obs} PL={pl} CQ={cq}  ({secs:.1f}s)",
                    flush=True,
                )
                # Delete the temp file as we go so disk doesn't fill up
                try:
                    Path(path_str).unlink()
                except OSError:
                    pass

    print(f"[extract] ok={counts['ok']} fail={counts['fail']} "
          f"not_a_report={counts['not_a_report']}")
    counts["validity_changed"] = record_pdf_validity(db_path, invalid)
    return counts


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=16, help="parallel HTTP / extraction workers")
    ap.add_argument("--no-scrape", action="store_true", help="skip the scrape step")
    ap.add_argument("--no-extract", action="store_true", help="skip the extract step")
    ap.add_argument("--only-bank", type=str, default="",
                    help="restrict scrape + extract to one or more tickers "
                         "(comma-separated, e.g. AKBNK or AKBNK,GARAN). "
                         "Default: all banks in audit_report_urls.json.")
    ap.add_argument("--latest-period", action="store_true",
                    help="restrict to each bank's newest quarter only (across "
                         "all kinds). Pair with --only-bank to grab just the "
                         "report a bank has freshly published.")
    ap.add_argument("--periods", type=str, default="",
                    help="restrict extraction to one or more quarters "
                         "(comma-separated 'YYYYQn', e.g. 2024Q4). Pair with "
                         "--only-bank + --force for a targeted re-extraction.")
    ap.add_argument("--force", action="store_true",
                    help="re-extract even partitions already in the DB (upsert "
                         "replaces them). Without this, done partitions are skipped.")
    ap.add_argument("--force-overwrite", action="store_true",
                    help="also overwrite statements whose stored data already PASSES "
                         "validation (default: re-extraction leaves correct data "
                         "untouched, only fixing failing/missing statements).")
    ap.add_argument("--new-count-file", type=str, default="",
                    help="write the count of newly-scraped PDFs to this file "
                         "(so acquire-audit.yml can notify when new reports land).")
    ap.add_argument("--result-file", type=str, default="",
                    help="write scrape/extract counts and a changed boolean as JSON")
    ap.add_argument("--db", type=str, default=str(DB_PATH),
                    help="SQLite DB to upsert extracted rows into (default "
                         "data/bddk_data.db). The standalone audit pipeline "
                         "passes data/bank_audit.db so audit data lives in its "
                         "own snapshot, decoupled from the BDDK-bulletin DB.")
    ap.add_argument("--fail-threshold", type=float, default=0.25,
                    help="Exit non-zero if the scrape/extract failure ratio "
                         "exceeds this on a non-trivial batch (>=4 items). "
                         "Catches systemic breakage (R2 down, extractor broken) "
                         "while ignoring the ~2%% known-partial baseline.")
    ap.add_argument("--verify-basis", action="store_true",
                    help="AUDIT MODE: scan every existing R2 audit PDF and report "
                         "any whose consolidation basis (read from its own front "
                         "matter) contradicts its key's kind — the wrong-PDF class. "
                         "Read-only; does no scrape/extract. Pair with --only-bank "
                         "to scope. Exits non-zero if any mismatch is found.")
    args = ap.parse_args()

    db_path = Path(args.db)

    only: set[str] | None = None
    if args.only_bank.strip():
        only = {t.strip().upper() for t in args.only_bank.split(",") if t.strip()}
        known = {t.upper() for t in json.loads(CONFIG.read_text(encoding="utf-8"))["banks"]}
        unknown = only - known
        if unknown:
            print(f"[warn] unknown ticker(s) not in audit_report_urls.json: "
                  f"{', '.join(sorted(unknown))}", file=sys.stderr)
        print(f"[filter] restricting to bank(s): {', '.join(sorted(only))}")

    if args.verify_basis:
        mism = verify_basis_in_r2(workers=args.workers, only=only)
        real = [m for m in mism if not m[3].startswith("err:")]
        if real:
            print(f"[verify-basis] FAIL: {len(real)} wrong-basis PDF(s) in R2 — "
                  "fix the URL in audit_report_urls.json, re-fetch, re-extract.",
                  file=sys.stderr)
        sys.exit(1 if real else 0)
    if args.latest_period:
        print("[filter] restricting to each bank's latest period only")

    periods: set[str] | None = None
    if args.periods.strip():
        periods = {p.strip().upper() for p in args.periods.split(",") if p.strip()}
        bad = sorted(p for p in periods
                     if not (len(p) == 6 and p[:4].isdigit() and p[4] == "Q" and p[5] in "1234"))
        if bad:
            sys.exit(f"[error] bad --periods value(s): {', '.join(bad)} (want YYYYQn, e.g. 2024Q4)")
        print(f"[filter] restricting to period(s): {', '.join(sorted(periods))}")
    if args.force:
        print("[filter] force re-extraction (already-done partitions included)")

    t0 = time.time()
    scrape_counts: dict[str, int] = {}
    extract_counts: dict[str, int] = {}
    if not args.no_scrape:
        scrape_counts = scrape_to_r2(db_path=db_path, 
            workers=args.workers, only=only, latest_period=args.latest_period)
    if args.new_count_file:
        Path(args.new_count_file).write_text(str(scrape_counts.get("new", 0)), encoding="utf-8")
    if not args.no_extract:
        # Extraction is CPU-bound (pdfplumber/fitz) — cap at min(workers, cpu_count)
        import os
        cpu_workers = min(args.workers, (os.cpu_count() or 4))
        extract_counts = extract_from_r2(
            workers=cpu_workers, db_path=db_path, only=only,
            latest_period=args.latest_period, periods=periods, force=args.force,
            overwrite_correct=args.force_overwrite)
    if args.result_file:
        changed = bool(
            scrape_counts.get("new", 0)
            or extract_counts.get("ok", 0)
            or extract_counts.get("validity_changed", 0)
        )
        Path(args.result_file).write_text(
            json.dumps({
                "changed": changed,
                "scrape": scrape_counts,
                "extract": extract_counts,
                # Carried out of the process so the workflow can raise a job
                # warning: a bank whose IR page refused us looks, from every
                # count above, exactly like a bank that has not filed.
                "discovery_failures": [
                    {"bank": t, "reason": r} for t, r in DISCOVERY_FAILURES],
                # Same channel for the registry fallback: an unreadable listing
                # is in no scrape count either.
                "bddk_registry_failures": list(BDDK_REGISTRY_FAILURES),
            }, sort_keys=True),
            encoding="utf-8",
        )
    print(f"\ntotal {time.time() - t0:.1f}s")

    # Systemic-failure guard: make the run exit non-zero (→ CI failure email +
    # webhook alert) when a non-trivial batch mostly failed. Tiny batches and the
    # known-partial baseline don't trip it.
    #
    # ⚠️ `pending` belongs in the scrape denominator, and leaving it out cost six
    # days of extraction (2026-08-08 → 08-12). A `not-a-report` verdict is a
    # SUCCESSFUL fetch — the PDF was downloaded and inspected, it simply is not a
    # filing yet. Counting only `failed + new` measures the ratio over the
    # handful of targets that resolved to a download, so once the corpus is
    # complete (`new` ≈ 0) four permanently-unreachable URLs are 100% of a
    # "batch" of four. Measured on the runs it broke:
    #
    #     Aug 10   new=0 pending=104 failed=5   ->  5/5 = 100%   fired
    #                                               5/109 = 4.6%  correct
    #     Aug 12   new=2 pending=104 failed=5   ->  5/7  = 71%   fired
    #                                               5/111 = 4.5%  correct
    #
    # A genuinely systemic break still fires: if the network or the config is
    # gone, nothing downloads, so `pending` and `new` are both 0 and the ratio is
    # 100% over whatever was attempted.
    problems = []
    sc_fail = scrape_counts.get("failed", 0)
    sc_total = (sc_fail + scrape_counts.get("new", 0)
                + scrape_counts.get("pending", 0))
    if sc_total >= 4 and sc_fail / sc_total > args.fail_threshold:
        problems.append(f"scrape {sc_fail}/{sc_total} failed")
    ex_fail = extract_counts.get("fail", 0)
    ex_total = ex_fail + extract_counts.get("ok", 0)
    if ex_total >= 4 and ex_fail / ex_total > args.fail_threshold:
        problems.append(f"extract {ex_fail}/{ex_total} failed")
    if problems:
        print(f"SYSTEMIC FAILURE: {'; '.join(problems)}", file=sys.stderr)
        # EXIT_SYSTEMIC, not 1. The alarm fires at the END of main(), after
        # extraction has already written the local DB — so a plain exit 1 fails
        # the workflow step and SKIPS the snapshot upload and the D1 push,
        # destroying work that succeeded. That is what turned four dead bank URLs
        # into six days of re-extracting and discarding the same eight
        # partitions. The caller distinguishes this code from a crash: persist
        # first, then fail the job. A real crash still exits 1 and must not
        # persist anything.
        sys.exit(EXIT_SYSTEMIC)


if __name__ == "__main__":
    main()
