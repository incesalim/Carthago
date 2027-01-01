"""D1 access for the headline feed: parametrised statements over the HTTP API.

No pipeline snapshot and no wrangler: an hourly job that pulls a 114 MB file to
add ten lines would spend its whole run on the download. The write rule of the
repo holds here through the statements themselves: a line that is already
stored with the same content matches the ON CONFLICT … WHERE clause as "nothing
to do", and D1 bills zero rows for it.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

from src.news.feed.model import FeedLine

ROOT = Path(__file__).resolve().parents[3]

# published_at is not compared: a source that nudges a timestamp by a minute
# must not re-bill the row. The headline and the link are what a reader sees.
UPSERT_SQL = """
INSERT INTO news_feed (source, external_id, published_at, has_time, outlet,
                       title, title_en, url, bank_tickers)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (source, external_id) DO UPDATE SET
  title = excluded.title, title_en = excluded.title_en, url = excluded.url,
  bank_tickers = excluded.bank_tickers, fetched_at = CURRENT_TIMESTAMP
WHERE news_feed.title IS NOT excluded.title
   OR news_feed.title_en IS NOT excluded.title_en
   OR news_feed.url IS NOT excluded.url
   OR news_feed.bank_tickers IS NOT excluded.bank_tickers
""".strip()

SOURCE_SQL = """
INSERT INTO news_feed_sources (feed, label, checked_at, ok_at, failures, last_error)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT (feed) DO UPDATE SET
  label = excluded.label, checked_at = excluded.checked_at, ok_at = excluded.ok_at,
  failures = excluded.failures, last_error = excluded.last_error
""".strip()


def line_params(line: FeedLine) -> list:
    return [line.source, line.external_id, line.published_at, int(line.has_time),
            line.outlet, line.title, line.title_en, line.url,
            ",".join(line.bank_tickers) or None]


def _database_id() -> str:
    config = (ROOT / "web" / "wrangler.jsonc").read_text(encoding="utf-8")
    return re.search(r'"database_id"\s*:\s*"([^"]+)"', config)[1]


class D1:
    """Minimal D1 HTTP client. Raises on any failed statement."""

    def __init__(self) -> None:
        account = os.environ["R2_ACCOUNT_ID"]
        self._url = (f"https://api.cloudflare.com/client/v4/accounts/{account}"
                     f"/d1/database/{_database_id()}/query")
        self._auth = "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"]

    def _post(self, body: dict) -> list[dict]:
        req = urllib.request.Request(
            self._url, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Authorization": self._auth, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=45) as r:
            payload = json.load(r)
        if not payload.get("success") or not all(p.get("success") for p in payload["result"]):
            raise RuntimeError(f"D1 statement failed: {payload.get('errors')}")
        return payload["result"]

    def query(self, sql: str, params: list | None = None) -> list[dict]:
        return self._post({"sql": sql, "params": params or []})[0]["results"]

    def run_many(self, sql: str, rows: list[list]) -> int:
        """Run one statement per row, batched. Returns billed rows written."""
        written = 0
        for i in range(0, len(rows), 50):
            batch = [{"sql": sql, "params": p} for p in rows[i:i + 50]]
            for res in self._post({"batch": batch}):
                written += int(res.get("meta", {}).get("rows_written") or 0)
        return written
