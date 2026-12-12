"""Replace the stored R2 PDF of named audit partitions with their configured source.

`sync_audit_reports.scrape_to_r2` never replaces a stored PDF that is a valid
report, so correcting `data/banks/audit_report_urls.json` does not by itself
change what R2 holds. This is the one deliberate path for that: a reviewed URL
change (recorded under the bank's `_source_url_history`) is fetched and stored
in place of the old object, for exact partitions only.

Each candidate must:
  * come from a URL with a `_source_url_history` entry for that kind/period;
  * be a real report (`report_validity`) of the key's basis;
  * fully extract and validate in a scratch database, passing every
    statement the stored partition currently fails.

A statement the candidate fails but the stored partition passes is reported
and left to the re-extract's `--require-passing` gate, which keeps the stored
rows. The old object is copied to `superseded/<key>.<sha12>` (not a `.pdf`
suffix, so no lister mistakes it for a filing) before it is overwritten.

  python scripts/replace_audit_source.py --partitions TSKB:2022Q1:consolidated
  python scripts/replace_audit_source.py --partitions ... --dry-run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.stdout.reconfigure(encoding="utf-8")

from src.audit_reports import r2_storage  # noqa: E402

CONFIG = REPO / "data" / "banks" / "audit_report_urls.json"


def reviewed_url(config: dict, ticker: str, period: str, kind: str) -> str:
    """The configured URL, only when its change was reviewed and recorded."""
    bank = config["banks"].get(ticker) or {}
    url = ((bank.get("urls") or {}).get(kind) or {}).get(period)
    history = ((bank.get("_source_url_history") or {}).get(kind) or {}).get(period)
    if not url:
        raise ValueError(f"{ticker} {period} {kind}: no configured URL")
    if not history or history.get("previous_url") in (None, url):
        raise ValueError(f"{ticker} {period} {kind}: no reviewed _source_url_history entry")
    return url


def candidate_results(pdf: Path, ticker: str, period: str, kind: str) -> dict[str, tuple[int, int]]:
    """{statement: (passed, failed)} for a full load + revalidate in a scratch db."""
    from scripts.revalidate_audit_db import revalidate_partition
    from src.audit_reports import loader, schema

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "candidate.db"
        with sqlite3.connect(db) as conn:
            schema.init_schema(conn)
        loader.load_pdf(db, ticker, period, kind, pdf)
        with sqlite3.connect(db) as conn:
            results = revalidate_partition(conn, ticker, period, kind)
    return {name: (r.passed, r.failed) for name, r in results.items()}


def stored_failing(db: Path, ticker: str, period: str, kind: str) -> set[str]:
    """Statements the stored partition does not pass (failures recorded)."""
    with sqlite3.connect(db) as conn:
        rows = conn.execute(
            "SELECT statement FROM bank_audit_validation WHERE bank_ticker=? AND period=? "
            "AND kind=? AND checks_failed > 0", (ticker, period, kind)).fetchall()
    return {r[0] for r in rows}


def check_candidate(body: bytes, kind: str) -> None:
    from scripts.sync_audit_reports import report_basis_from_pdf, report_validity

    ok, why = report_validity(body)
    if not ok:
        raise ValueError(f"not a report: {why}")
    basis = report_basis_from_pdf(body)
    if basis is not None and basis != kind:
        raise ValueError(f"basis mismatch: candidate is {basis}")


def gate(candidate: dict[str, tuple[int, int]], failing_now: set[str]) -> tuple[list[str], list[str]]:
    """(unfixed, regressed): stored failures the candidate does not fix, and
    statements the candidate fails that the stored partition passes."""
    cand_failing = {name for name, (_p, failed) in candidate.items() if failed}
    unfixed = sorted(name for name in failing_now
                     if name in cand_failing or candidate.get(name, (0, 0))[0] == 0)
    regressed = sorted(cand_failing - failing_now)
    return unfixed, regressed


def main() -> int:
    from scripts.reextract_statement import parse_partitions
    from scripts.sync_audit_reports import fetch_pdf_bytes

    ap = argparse.ArgumentParser()
    ap.add_argument("--partitions", required=True, help="BANK:YYYYQn:kind, comma-separated")
    ap.add_argument("--dry-run", action="store_true", help="fetch and gate only; write nothing")
    ap.add_argument("--no-pull", action="store_true",
                    help="use the local data/bank_audit.db instead of pulling the snapshot")
    args = ap.parse_args()
    try:
        partitions = sorted(parse_partitions(args.partitions))
    except ValueError as exc:
        ap.error(str(exc))
    if not partitions:
        ap.error("--partitions is required")

    from scripts.audit_d1 import DB, pull_snapshot
    if not args.no_pull:
        pull_snapshot(guard=True)
    config = json.loads(CONFIG.read_text(encoding="utf-8"))

    refused = 0
    for ticker, period, kind in partitions:
        tag = f"{ticker} {period} {kind}"
        key = r2_storage.make_key(ticker, period, kind)
        try:
            url = reviewed_url(config, ticker, period, kind)
            body, note = fetch_pdf_bytes(url, ticker)
            if body is None:
                raise ValueError(f"fetch failed: {note}")
            check_candidate(body, kind)
            new_sha = hashlib.sha256(body).hexdigest()
            old = r2_storage.download_bytes(key) if r2_storage.exists(key) else None
            if old is not None and hashlib.sha256(old).hexdigest() == new_sha:
                print(f"[replace] {tag}: unchanged ({new_sha[:12]})")
                continue
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / f"{ticker}_{period}_{kind}.pdf"
                pdf.write_bytes(body)
                candidate = candidate_results(pdf, ticker, period, kind)
            unfixed, regressed = gate(candidate, stored_failing(DB, ticker, period, kind))
            summary = ", ".join(f"{n} {p}/{f}" for n, (p, f) in sorted(candidate.items()))
            print(f"[replace] {tag}: candidate {summary}")
            if unfixed:
                raise ValueError(f"candidate does not fix {unfixed}")
            if regressed:
                print(f"[replace] {tag}: candidate fails {regressed}; the stored rows of "
                      "those statements are kept by the re-extract's --require-passing gate")
            if args.dry_run:
                print(f"[replace] {tag}: would replace {key} with {new_sha[:12]} (dry run)")
                continue
            if old is not None:
                old_sha = hashlib.sha256(old).hexdigest()
                backup = f"superseded/{key}.{old_sha[:12]}"
                r2_storage.upload_bytes(old, backup, content_type="application/octet-stream")
                print(f"[replace] {tag}: previous object kept at {backup}")
            r2_storage.upload_bytes(body, key)
            print(f"[replace] {tag}: replaced {key} with {new_sha[:12]} from {url}")
        except Exception as exc:  # noqa: BLE001 — every refusal is reported, then fails the run
            refused += 1
            print(f"[replace] {tag}: REFUSED — {exc}", file=sys.stderr, flush=True)
    if refused:
        print(f"[replace] {refused} partition(s) refused", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    raise SystemExit(main())
