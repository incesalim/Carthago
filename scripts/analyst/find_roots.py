#!/usr/bin/env python
"""What is behind each bank's largest changes, and what moved unnoticed, from the reports alone (no model).

    python scripts/analyst/find_roots.py --tables data/bank_report_tables.db --base data/analyst_base.db --period 2026Q3
    python scripts/analyst/find_roots.py ... --banks GARAN,VAKBN --pdfs /tmp/pdfs

Writes one Markdown page and one JSON file per run to --out. PDFs come from
--pdfs if they are there, else from R2, else from BDDK's registry (Turkish
originals); a bank without one keeps its tables.
Reads only; touches no model, no D1. See docs/ANALYST_ROOTS.md.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analyst.base.read import ordinal, period_of  # noqa: E402
from src.analyst.roots.report import bank_file, render, render_events  # noqa: E402
from src.analyst.roots.scan import scan  # noqa: E402
from src.analyst.roots.tables import Reports  # noqa: E402
from src.analyst.roots.text import read_pdf  # noqa: E402


PATIENCE = 300  # seconds all of BDDK's downloads together may take: the site can answer very slowly
waited = 0.0
LINKS: dict[str, dict] = {}  # bank -> its filings in BDDK's registry


def filed(bank: str, period: str, kind: str, at: Path) -> bool:
    """The Turkish original from BDDK's registry, for the banks whose copy in R2 is the English translation."""
    from src.audit_reports.turkish_filing import download_filed, registry_links

    global waited
    if waited > PATIENCE:
        return False
    start = time.monotonic()
    try:
        if bank not in LINKS:
            LINKS[bank] = registry_links([bank])
        if link := LINKS[bank].get((bank, period, kind)):
            download_filed(link, at)
            return True
    except Exception as e:  # noqa: BLE001 - the registry is a second chance, not a condition
        print(f"  {at.name}: registry {type(e).__name__}")
    finally:
        waited += time.monotonic() - start
    return False


def text_of(bank: str, period: str, kind: str, pdfs: Path) -> list[list[str]] | None:
    """The report's text blocks per page, or None if there is no Turkish copy at hand."""
    from src.audit_reports.turkish_filing import is_turkish

    at = pdfs / f"{bank}_{period}_{kind}.pdf"
    if not at.exists():
        from src.audit_reports import r2_storage

        at.parent.mkdir(parents=True, exist_ok=True)
        try:
            if r2_storage.exists(key := f"{bank.lower()}/{at.name}"):
                r2_storage.download_to(key, at)
        except Exception as e:  # noqa: BLE001 - no credentials, no network: the tables are still worth reading
            print(f"  {at.name}: {type(e).__name__}")
            return None
        if (not at.exists() or not is_turkish(at)) and not filed(bank, period, kind, at):
            return None
    return read_pdf(at) if is_turkish(at) else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", type=Path, required=True)
    ap.add_argument("--base", type=Path, required=True, help="built from the same tables by build_base.py")
    ap.add_argument("--period", required=True)
    ap.add_argument("--kind", choices=["unconsolidated", "consolidated"], default="unconsolidated")
    ap.add_argument("--banks", default="", help="comma-separated; empty for all that filed")
    ap.add_argument("--pdfs", type=Path, default=Path("data/filing_pdfs"))
    ap.add_argument("--out", type=Path, default=Path("data/research"))
    args = ap.parse_args()
    for f in (args.tables, args.base):
        if not f.exists():
            raise SystemExit(f"{f} is not there")
    con, base = sqlite3.connect(args.tables), sqlite3.connect(args.base)
    filed = [b for b, in con.execute("SELECT DISTINCT bank_ticker FROM report_filings WHERE period = ? AND kind = ? ORDER BY 1", (args.period, args.kind))]
    asked = [b.strip().upper() for b in args.banks.split(",") if b.strip()]
    if missing := set(asked) - set(filed):
        raise SystemExit(f"no {args.period} report in the tables for {', '.join(sorted(missing))}")
    n = ordinal(args.period)
    must: dict[str, set[str]] = {}
    for b, t in base.execute("SELECT bank_ticker, topic FROM base_agenda WHERE period = ? AND kind = ? AND must = 1", (args.period, args.kind)):
        must.setdefault(b, set()).add(t)
    odd = scan(con, args.kind, n, must)
    reports, files = Reports(con), []
    for bank in asked or filed:
        now = text_of(bank, args.period, args.kind, args.pdfs)
        # the last quarter, the year end and the same quarter of last year: reports differ in length by quarter
        earlier = sorted({n - 1, n - n % 4 - 1, n - 4}) if now else []
        before = {period_of(m): text for m in earlier if (text := text_of(bank, period_of(m), args.kind, args.pdfs))}
        files.append(bank_file(reports, base, bank, args.kind, args.period, odd, now, before))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"roots_{args.period}.md").write_text("\n".join(render(f) for f in files), encoding="utf-8")
    (args.out / f"roots_{args.period}.json").write_text(json.dumps([asdict(f) for f in files], ensure_ascii=False, indent=1), encoding="utf-8")
    (args.out / f"events_{args.period}.md").write_text(render_events(files), encoding="utf-8")
    # counts only: this may run where the log is public
    status = Counter(t.status for f in files for t in f.topics if t.must)
    print(f"{len(files)} banks, {sum(f.text for f in files)} with text; topics to answer for: {sum(status.values())} ({', '.join(f'{k} {v}' for k, v in sorted(status.items()))}); "
          f"odd rows {sum(len(f.odd) for f in files)}; new sentences {sum(len(f.new) for f in files)}")
    kinds = Counter(e.kind for f in files for e in f.events)
    news = Counter(e.kind for f in files for e in f.events if e.new)
    print(f"events: {sum(kinds.values())}, {sum(news.values())} not in an earlier report; " + ", ".join(f"{k} {news[k]} of {n}" for k, n in kinds.most_common()))


if __name__ == "__main__":
    main()
