"""Translate the Turkish TCMB/BDDK titles that have no English title yet.

Runs in refresh-news-daily.yml after sync_news.py (which has already stored
TCMB's own English titles where TCMB published one). What is left — every BDDK
title, and the few TCMB releases with no English version — goes to the LLM
once, in batches; each translation is kept only if it carries exactly the
original's numbers (src/news/translate.py).

Never fails the run: a translation that is missing costs the English page a
Turkish headline, not data. A batch that errors is reported (and alerted with
--alert) and retried on the next run, since it is still pending.

Usage:
  python scripts/translate_news_titles.py               # translate what's pending
  python scripts/translate_news_titles.py --dry-run     # list what's pending
  python scripts/translate_news_titles.py --limit 50
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from notify import notify  # noqa: E402
from src.news import translate  # noqa: E402
from src.news.schema import init_schema  # noqa: E402

DB_PATH = REPO_ROOT / "data" / "bddk_data.db"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="Cap on titles per run")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--alert", action="store_true", help="Alert when a batch fails")
    args = ap.parse_args()

    with sqlite3.connect(str(DB_PATH)) as conn:
        init_schema(conn)
        todo = translate.pending(conn, args.limit)
        print(f"[translate] {len(todo)} title(s) without an English title")
        if args.dry_run or not todo:
            for src, ext, title in todo[:20]:
                print(f"  {src}:{ext}  {title[:100]}")
            return 0

        stored = rejected = failed = 0
        for i in range(0, len(todo), translate.BATCH):
            batch = todo[i:i + translate.BATCH]
            try:
                out, model = translate.translate_batch([t for _, _, t in batch])
            except Exception as e:  # noqa: BLE001 — a failed batch stays pending
                failed += len(batch)
                print(f"[translate] batch {i // translate.BATCH + 1} FAILED: "
                      f"{type(e).__name__}: {e}", flush=True)
                continue
            rows = []
            for (src, ext, title), en in zip(batch, out):
                if en is None:
                    rejected += 1
                    print(f"[translate] rejected (numbers differ or empty): {src}:{ext} {title[:80]}")
                    continue
                rows.append((src, ext, en, title, model))
            stored += translate.store(conn, rows)
        print(f"[translate] stored {stored}, rejected {rejected}, failed {failed}")
        if failed and args.alert:
            notify(f"⚠️ News title translation: {failed} title(s) failed this run "
                   f"(stored {stored}); they stay in Turkish on the English page "
                   "until the next run translates them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
