"""BDDK Weekly Bulletin — JSON API scraper.

Hits `POST /BultenHaftalik/tr/Home/KiyaslamaJsonGetir` — returns 13 weekly
observations per call (one chart-id × one bank_type × one column). Walks
backwards through history by shifting the `tarih` (anchor date) parameter
in 13-week jumps.

Design notes:
- Bank-type codes used by the weekly API differ from monthly API. This
  scraper normalises to the MONTHLY code scheme on write so tables join
  cleanly (see `WEEKLY_TO_MONTHLY_CODE`).
- Response numbers are standard JSON floats (no Turkish thousand-dots or
  comma-decimals) — verified 2026-04-19.
- All values are in million TL.
- Dates return as D.MM.YYYY or DD.MM.YYYY strings; parser handles both.
- Sanity check per value: 0 < abs(v) < 1e10 (i.e. < 10 trillion M TL)
  to catch silent corruption. Out-of-range values are logged, not stored.
- The bulletin has ten tables. Seven were read until 2026-11-27; categories 8
  (securities held at banks, market value) and 9 (FX position) were added
  then. Category 10, the maturity split, has printed 0.0 for every cell since
  11.12.2020 and is left out of CATEGORY_NAMES. Not every table prints all
  three currency columns: `COLUMNS_BY_CATEGORY`.
"""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, Optional


from src.scrapers._http import bddk_verify, in_parallel, worker_session


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
URL = "https://www.bddk.org.tr/BultenHaftalik/tr/Home/KiyaslamaJsonGetir"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://www.bddk.org.tr/BultenHaftalik",
}
REQUEST_PAUSE = 0.5  # seconds between calls — be nice to BDDK

# Sutun (column) → currency label
SUTUN_TO_CURRENCY = {1: "TL", 2: "FX", 3: "TOTAL"}

# BDDK weekly-API bank codes → monthly-API bank codes (monthly is canonical).
# Same numeric range 10001-10010 but different semantics between the two APIs.
WEEKLY_TO_MONTHLY_CODE = {
    "10001": "10001",   # Sektör → Sector
    "10002": "10002",   # Mevduat → Deposit Banks
    "10003": "10007",   # Kalkınma ve Yatırım → Dev & Investment Banks
    "10004": "10006",   # Katılım → Participation Banks
    "10005": "10009",   # Kamu → Public Banks (all)
    "10006": "10010",   # Yabancı → Foreign Banks (all)
    "10007": "10008",   # Yerli Özel → Domestic Private (all)
    "10008": "10004",   # Mevduat - Kamu → State Deposit Banks
    "10009": "10005",   # Mevduat - Yabancı → Foreign Deposit Banks
    "10010": "10003",   # Mevduat - Yerli Özel → Private Deposit Banks
}

# Category id → category slug (for the weekly_series.category column)
CATEGORY_NAMES = {
    1: "krediler",              # Loans
    2: "takipteki_alacaklar",   # NPL
    3: "menkul_degerler",       # Securities
    4: "mevduat",               # Deposits
    5: "diger_bilanco",         # Other balance-sheet
    6: "bilanco_disi",          # Off-balance
    7: "yp_pozisyon_saklama",   # FX pos / custodial securities (nominal)
    8: "saklanan_menkul_degerler",  # Securities held at banks, market value
    9: "yp_pozisyonu",          # FX position, on and off balance sheet
}

# Which sutun (currency columns) each table actually prints. The default is all
# three (TL, FX, TOTAL). Category 9 has a single TOPLAM column: asked for sutun
# 1 or 2 it answers with a real title and a full series of 0.0, which is "this
# leg does not exist", not a disclosed zero — fetching it would have written
# two rows of invented zeros for every real one.
COLUMNS_BY_CATEGORY: dict[int, tuple[int, ...]] = {9: (3,)}
DEFAULT_COLUMNS = (1, 2, 3)


def columns_for(category: int) -> tuple[int, ...]:
    """The currency columns to fetch for a weekly-bulletin category."""
    return COLUMNS_BY_CATEGORY.get(int(category), DEFAULT_COLUMNS)

# Bank codes we actually need weekly (dashboard primary set, in MONTHLY scheme)
# 10001 Sector + 10003 Private Deposit + 10004 State Deposit + 10005 Foreign
# Deposit + 10006 Participation + 10007 Dev & Investment
PRIMARY_MONTHLY_CODES = ["10001", "10003", "10004", "10005", "10006", "10007"]
MONTHLY_TO_WEEKLY_CODE = {v: k for k, v in WEEKLY_TO_MONTHLY_CODE.items()}
PRIMARY_WEEKLY_CODES = [MONTHLY_TO_WEEKLY_CODE[c] for c in PRIMARY_MONTHLY_CODES]


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def parse_bddk_date(s: str) -> datetime.date:
    """Accept '16.01.2026' or '6.02.2026'."""
    parts = s.split(".")
    if len(parts) != 3:
        raise ValueError(f"Bad date: {s!r}")
    d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
    return datetime(y, m, d).date()


def to_api_date(d: datetime.date) -> str:
    """Format a Python date as BDDK expects: DD.MM.YYYY (zero-padded)."""
    return d.strftime("%d.%m.%Y")


def sanity_check(v: Optional[float]) -> bool:
    """True if value is None or in a plausible M TL range."""
    if v is None:
        return True
    return 0 <= abs(v) < 1e10  # under 10 trillion M TL


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS weekly_series (
    period_date    DATE    NOT NULL,
    category       TEXT    NOT NULL,
    item_id        TEXT    NOT NULL,
    item_name      TEXT    NOT NULL,
    bank_type_code TEXT    NOT NULL,
    currency       TEXT    NOT NULL,
    value          REAL,
    downloaded_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (period_date, item_id, bank_type_code, currency)
);
CREATE INDEX IF NOT EXISTS idx_weekly_by_item
    ON weekly_series(item_name, bank_type_code, currency, period_date);
CREATE INDEX IF NOT EXISTS idx_weekly_by_date
    ON weekly_series(period_date);
-- Serves the dashboard's weekly queries, which filter on
-- (category, item_id, currency, bank_type_code) — NOT item_name — and order
-- by period_date. Covering (value appended) so weeklySeries / weeklyGrowth in
-- web/app/lib/metrics.ts run as index-only range scans instead of full scans.
CREATE INDEX IF NOT EXISTS idx_weekly_cat_item_cur
    ON weekly_series(category, item_id, currency, bank_type_code, period_date, value);

CREATE TABLE IF NOT EXISTS raw_weekly_responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_date     DATE,
    item_id         TEXT,
    sutun           INTEGER,
    taraf_weekly    TEXT,
    parabirimi      TEXT,
    response_json   TEXT,
    downloaded_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()


# ---------------------------------------------------------------------------
# Scraper
# ---------------------------------------------------------------------------
class BDDKWeeklyAPIScraper:
    """One instance per backfill run. Holds a DB connection."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.conn: Optional[sqlite3.Connection] = None
        # Quick counters for summary
        self.stats = {
            "calls": 0, "empty": 0, "errors": 0,
            "rows_inserted": 0, "rows_unchanged": 0, "sanity_drops": 0,
        }

    def open(self) -> None:
        self.conn = sqlite3.connect(self.db_path)
        ensure_schema(self.conn)

    def close(self) -> None:
        if self.conn:
            self.conn.commit()
            self.conn.close()
            self.conn = None

    def heal_missing_totals(self) -> int:
        """Reconstruct TOTAL rows the BDDK API omits where both TL and FX legs
        exist. TOTAL ≡ TL + FX in the weekly bulletin (verified corpus-wide,
        0 violations at 0.01 tolerance); e.g. private-bank SME loans
        (1.0.11 / 10003) were published without the TOTAL column for
        2024-10-25 … 2025-01-17. Healed rows get a fresh downloaded_at so
        push_to_d1's incremental window picks them up. Returns rows inserted."""
        cur = self.conn.execute(
            """
            INSERT INTO weekly_series
                (period_date, category, item_id, item_name, bank_type_code, currency, value)
            SELECT tl.period_date, tl.category, tl.item_id, tl.item_name,
                   tl.bank_type_code, 'TOTAL', tl.value + fx.value
            FROM weekly_series AS tl
            JOIN weekly_series AS fx
              ON fx.period_date = tl.period_date
             AND fx.item_id = tl.item_id
             AND fx.bank_type_code = tl.bank_type_code
             AND fx.currency = 'FX'
            WHERE tl.currency = 'TL'
              AND tl.value IS NOT NULL
              AND fx.value IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM weekly_series AS t
                  WHERE t.period_date = tl.period_date
                    AND t.item_id = tl.item_id
                    AND t.bank_type_code = tl.bank_type_code
                    AND t.currency = 'TOTAL')
            """
        )
        self.conn.commit()
        return cur.rowcount

    # -------------------------------------------------------------------
    # Low-level API call
    # -------------------------------------------------------------------
    @staticmethod
    def fetch(chart_id: str, tarih: str, sutun: int, taraf_weekly: str) -> dict:
        """POST to BDDK with transient-error retry (exponential backoff)."""
        payload = {
            "dil": "tr",
            "tarih": tarih,
            "id": chart_id,
            "parabirimi": "TRY",
            "sutun": str(sutun),
            "tarafKodu": taraf_weekly,
            "gun": "90",
        }
        last_err = None
        delay = 2.0
        for attempt in range(5):
            try:
                r = worker_session().post(URL, data=payload, headers=HEADERS,
                                          verify=bddk_verify(), timeout=20)
                r.raise_for_status()
                return r.json()
            except Exception as e:
                last_err = e
                # Only retry on transient network errors / 5xx / timeouts.
                msg = str(e).lower()
                transient = ("timed out" in msg or "getaddrinfo" in msg
                             or "max retries exceeded" in msg
                             or "connection reset" in msg
                             or "503" in msg or "502" in msg or "500" in msg)
                if not transient or attempt == 4:
                    raise
                time.sleep(delay)
                delay *= 2          # 2s, 4s, 8s, 16s
        raise last_err

    # -------------------------------------------------------------------
    # One unit of work: one (chart, weekly-bank-code, sutun) at one anchor
    # -------------------------------------------------------------------
    def fetch_and_store(
        self,
        chart_id: str,
        category_slug: str,
        tarih: str,
        sutun: int,
        taraf_weekly: str,
    ) -> int:
        """Returns number of rows written."""
        self.stats["calls"] += 1
        try:
            data = self.fetch(chart_id, tarih, sutun, taraf_weekly)
        except Exception as e:
            self.stats["errors"] += 1
            print(f"  ERR {chart_id} sutun={sutun} taraf={taraf_weekly} @ {tarih}: {e}")
            return 0
        return self.store(data, chart_id, category_slug, tarih, sutun, taraf_weekly)

    def fetch_all(self, units: list[tuple], report_every: int = 500) -> None:
        """Fetch and store many units, each (chart, slug, tarih, sutun, taraf).

        A unit that still fails after `fetch`'s own retries is asked once more at
        the end. What fails then too raises: a week counts as done as soon as any
        of it is stored, so a series left out would stay out for good.
        """
        def fetch(chart_id, _slug, tarih, sutun, taraf):
            try:
                return self.fetch(chart_id, tarih, sutun, taraf)
            except Exception as e:
                return e

        t0 = time.time()
        for attempt in (1, 2):
            failed = []
            for n, (unit, data) in enumerate(zip(units, in_parallel(fetch, units)), 1):
                self.stats["calls"] += 1
                if isinstance(data, Exception):
                    print(f"  ERR {unit}: {data}", flush=True)
                    failed.append(unit)
                else:
                    self.store(data, *unit)
                if n % report_every == 0:
                    print(f"[{n:>5}/{len(units)}] {(time.time() - t0) / 60:.1f}m  "
                          f"rows={self.stats['rows_inserted']:,}", flush=True)
            if not failed:
                return
            units = failed
        self.stats["errors"] += len(units)
        raise RuntimeError(f"{len(units)} series could not be fetched, first: {units[0]}")

    def store(self, data: dict, chart_id: str, category_slug: str, tarih: str,
              sutun: int, taraf_weekly: str) -> int:
        """Store one reply. Returns number of rows written."""
        # Cache raw response
        try:
            self.conn.execute(
                "INSERT INTO raw_weekly_responses (anchor_date, item_id, sutun, taraf_weekly, parabirimi, response_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (tarih, chart_id, sutun, taraf_weekly, "TRY",
                 json.dumps(data, ensure_ascii=False)),
            )
        except Exception:
            pass  # non-fatal

        xs = data.get("XEkseni", [])
        ys = data.get("YEkseni", [])
        if not xs or not ys:
            self.stats["empty"] += 1
            return 0

        # Baslik looks like: "Toplam Krediler (2+10) (TRY) [Toplam] [Sektör]"
        # We want the bit before " (TRY)"
        baslik = data.get("Baslik", "")
        item_name = baslik.split(" (TRY)")[0].strip() if baslik else chart_id

        currency = SUTUN_TO_CURRENCY.get(sutun, f"sutun{sutun}")
        monthly_code = WEEKLY_TO_MONTHLY_CODE[taraf_weekly]

        # Write ONLY what changed. The weekly API has no incremental endpoint:
        # every run re-fetches the same trailing 13-week window (see
        # scripts/update_weekly.py), and INSERT OR REPLACE rewrote all of it.
        # `downloaded_at` is absent from the column list, so each rewrite took
        # DEFAULT CURRENT_TIMESTAMP — and push_to_d1 windows on that column, so
        # ~26,600 byte-identical rows looked "new" to D1 on every single run.
        # Only the newest of the 13 weeks is ever actually new.
        #
        # This is the EVDS bug (fixed 2026-07-27, ~17M rows/month of waste) in
        # the largest table in the database. Same fix: compare the stored tuple
        # first, so an unchanged row keeps its old `downloaded_at` and the push
        # window never sees it. A revision, a restatement or a new week still
        # writes, because the tuple differs.
        # See docs/OPERATIONS.md -> D1 write budget.
        existing = {
            r[0]: (r[1], r[2], r[3])
            for r in self.conn.execute(
                "SELECT period_date, category, item_name, value FROM weekly_series "
                "WHERE item_id = ? AND bank_type_code = ? AND currency = ?",
                (chart_id, monthly_code, currency),
            )
        }

        written = 0
        unchanged = 0
        for x, y in zip(xs, ys):
            try:
                dt = parse_bddk_date(x).isoformat()
            except Exception:
                continue
            v = float(y) if y is not None else None
            if not sanity_check(v):
                self.stats["sanity_drops"] += 1
                print(f"  SANITY drop {chart_id} @ {x}: value={y}")
                continue
            if existing.get(dt) == (category_slug, item_name, v):
                unchanged += 1
                continue
            self.conn.execute(
                "INSERT OR REPLACE INTO weekly_series "
                "(period_date, category, item_id, item_name, bank_type_code, currency, value) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (dt, category_slug, chart_id, item_name, monthly_code, currency, v),
            )
            written += 1
        self.conn.commit()
        self.stats["rows_inserted"] += written
        # Counted so the Actions log shows the saving: on a steady-state run this
        # should dwarf rows_inserted, and a run where it drops to ~0 means the
        # upstream restated the whole window (or the comparison broke).
        self.stats["rows_unchanged"] += unchanged
        return written

    # -------------------------------------------------------------------
    # Plan a backfill: anchor dates to cover [start .. end]
    # -------------------------------------------------------------------
    @staticmethod
    def plan_anchors(start: datetime.date, end: datetime.date) -> list[datetime.date]:
        """13-week anchors. The API returns 13 weeks ending at (or near) `tarih`."""
        anchors = []
        cur = end
        while cur >= start:
            anchors.append(cur)
            cur -= timedelta(weeks=13)
        return anchors

    # -------------------------------------------------------------------
    # Backfill loop
    # -------------------------------------------------------------------
    def backfill(
        self,
        catalogue: dict,               # {cat_int: [(chart_id, item_name), ...]}
        start: datetime.date,
        end: datetime.date,
        bank_codes_weekly: Iterable[str] = None,
        sutuns: Iterable[int] | None = None,
    ) -> None:
        """Walk 13-week anchors back through [start .. end].

        `sutuns` overrides the columns for every category; left None, each
        category gets the columns it prints (`columns_for`).
        """
        bank_codes_weekly = list(bank_codes_weekly or PRIMARY_WEEKLY_CODES)
        anchors = self.plan_anchors(start, end)
        all_items = [(cat, cid, name) for cat, items in catalogue.items()
                     for (cid, name) in items]
        per_item = [tuple(sutuns) if sutuns is not None else columns_for(cat)
                    for cat, _cid, _name in all_items]
        total_units = len(anchors) * len(bank_codes_weekly) * sum(len(c) for c in per_item)
        done = 0
        t_start = time.time()
        print(f"BACKFILL {total_units:,} API calls "
              f"({len(all_items)} items × {len(bank_codes_weekly)} banks × "
              f"{total_units // max(1, len(anchors) * len(bank_codes_weekly))} columns avg × "
              f"{len(anchors)} anchors)", flush=True)

        for anchor in anchors:
            tarih = to_api_date(anchor)
            for (cat, cid, _), cols in zip(all_items, per_item):
                category_slug = CATEGORY_NAMES.get(int(cat), f"cat{cat}")
                for taraf in bank_codes_weekly:
                    for sutun in cols:
                        self.fetch_and_store(cid, category_slug, tarih, sutun, taraf)
                        done += 1
                        time.sleep(REQUEST_PAUSE)
                        # progress report every 500 calls
                        if done % 500 == 0:
                            elapsed = time.time() - t_start
                            eta = elapsed * (total_units - done) / done
                            print(f"[{done:>6}/{total_units}] "
                                  f"elapsed={elapsed/60:>5.1f}m  "
                                  f"eta={eta/60:>5.1f}m  "
                                  f"rows={self.stats['rows_inserted']:,} "
                                  f"same={self.stats['rows_unchanged']:,} "
                                  f"empty={self.stats['empty']} "
                                  f"err={self.stats['errors']}", flush=True)

        elapsed = time.time() - t_start
        print(f"DONE  elapsed={elapsed/60:.1f}m  stats={self.stats}", flush=True)
