"""Daily data-freshness health check against D1 → alert via notify() when a
source is stale, audit extractions are failing, or a bank has published a
quarter the audit lane never acquired (see `filing_gap_problem`).

Run in CI with CLOUDFLARE_API_TOKEN (for wrangler) and the Telegram/Discord
secrets set. Exits 0 even when it alerts — the webhook *is* the alert, so we
don't also spam GitHub failure emails. Prints a summary either way.

  python scripts/healthcheck.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notify import notify  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT))  # so the lazy BDDK-probe import resolves
# Stdlib-only by design, so this stays importable in the minimal-deps job.
from src.d1_usage import (  # noqa: E402
    D1_MONTHLY_ALLOWANCE,
    cycle_rows_written,
    cycle_start,
)

# (key, label, max_age_hours). Age-based staleness for the sources that publish
# on a steady cadence. The MONTHLY bulletin is NOT here — it publishes ~once a
# month with a variable 4–11 week lag, and the non-destructive upsert freezes
# `downloaded_at` the day a month lands, so an age check reads "stale" for the
# weeks between releases even when we hold the latest data. It gets a
# schedule-aware check instead (see monthly_problem). Audit is excluded from
# staleness (banks publish quarterly) — it's covered by the failure count and,
# for the quarter that never arrived at all, by filing_gap_problem.
THRESHOLDS = [
    # 13 days, not the 8 it was until 2026-08-04. `weekly` is checked on
    # MAX(downloaded_at), and that column changed MEANING on that date: the
    # weekly scraper used to re-stamp all ~26,600 rows of BDDK's trailing
    # 13-week window on every run, so the check really asked "did the cron run".
    # Now that only changed rows are written, it asks the better question —
    # "did a new week actually land" — and so it must tolerate BDDK's real
    # publication cadence instead of the cron's. Measured over 341 gaps since
    # 2019-11: 307 are exactly 7 days, but 17 exceed a week (twelve 8-day, one
    # 9, three 10, one 11 — public holidays). 8 days would have cried wolf
    # ~2.5x a year. 13 still fires on two consecutive missed weeks.
    ("weekly", "Weekly bulletin", 312),
    # Checked on the latest DATA date, like TEFAS below and for the same reason:
    # since 2026-07-27 the EVDS scraper only writes rows whose value CHANGED, so
    # `downloaded_at` now means "when the data last moved", not "when the cron
    # last ran". (It re-fetched each series' full history every day and rewrote
    # it identically — ~17M rows/month to D1, all waste.) `MAX(period_date)`
    # advances on every TCMB business-day publication, so it also catches a
    # genuine publishing break, which `downloaded_at` never could. 120h survives
    # a normal long weekend.
    ("evds", "EVDS rates/FX", 120),
    # 120h, not the 48h it carried while press feeds landed here: since
    # 2026-12-24 news_items holds official documents only and unchanged rows are
    # not re-stamped, so a long weekend without a filing is normal.
    ("news", "News", 120),
    # The /news headline lane stamps checked_at on every run, news or not. The
    # thinnest stretch is the weekend, one run a day.
    ("news_feed", "News feed", 36),
    # Checked on the latest DATA date (not downloaded_at, which refreshes even
    # when TEFAS publishes nothing) so publishing breaks are caught. 240h, not
    # the 120h it carried until 2026-11-27. That limit was written for a daily
    # fetch, but since the 2026-08-07 cadence change only the Saturday
    # `refresh-data` run fetches TEFAS (both daily workflows pass
    # `--skip-tefas`). A Friday data date is 8.1d old when the next Saturday
    # run starts, so a 5-day limit fired every Wed–Fri — 6.7d on 2026-11-26 —
    # whatever the pipeline did. 10 days fires on the Monday after a missed
    # Saturday run, and on nothing else.
    ("tefas", "TEFAS funds", 240),
]
AUDIT_FAILED_ALERT = 25  # baseline known-partial extractions is ~20

# Warn at 80% of the D1 write allowance, not at 100%.
#
# July 2026 ran 18.1M rows past the 50M included and nobody saw it until the
# invoice: the crons were watched, the bill was not. Three campaign days did it
# (12.4M + 15.4M + 9.4M), so the useful moment to hear about it is while there is
# still headroom to spend deliberately — at 100% the only choices left are stop
# or pay. `push_to_d1` enforces; this one tells you before it has to.
D1_SPEND_WARN_FRACTION = 0.80

# Days past the expected monthly release before a missing month is worth an
# alert (mirrors MONTHLY_OVERDUE_GRACE_DAYS in web/app/lib/admin-health.ts).
MONTHLY_OVERDUE_GRACE_DAYS = 14

SQL = (
    "SELECT "
    "(SELECT PRINTF('%04d-%02d', year, month) FROM balance_sheet "
    " ORDER BY year DESC, month DESC LIMIT 1) AS monthly_period,"
    "(SELECT MAX(downloaded_at) FROM weekly_series) AS weekly,"
    "(SELECT MAX(period_date) FROM evds_series) AS evds,"
    "(SELECT MAX(fetched_at) FROM news_items) AS news,"
    "(SELECT MAX(checked_at) FROM news_feed_sources) AS news_feed,"
    "(SELECT MAX(date) FROM tefas_manager_daily) AS tefas,"
    "(SELECT MAX(extracted_at) FROM bank_audit_extractions) AS audit,"
    "(SELECT COUNT(*) FROM bank_audit_extractions WHERE success=0) AS audit_failed"
)


def next_monthly_due(period: str) -> date | None:
    """When the NEXT monthly bulletin is due, given the latest month held.

    Mirrors nextMonthlyBulletinDue() in web/app/lib/ahead.ts: month M lands ~the
    12th of month M+2, so the month AFTER `period` (M+1) is due ~day 12 of M+3.
    """
    if not period or len(period) < 7:
        return None
    y, m = int(period[:4]), int(period[5:7])
    pub_month = m + 3  # (m + 1) published ~day 12 of +2 months
    pub_year = y
    while pub_month > 12:
        pub_month -= 12
        pub_year += 1
    return date(pub_year, pub_month, 12)


def _next_month(period: str) -> tuple[int, int]:
    y, m = int(period[:4]), int(period[5:7])
    return (y + 1, 1) if m == 12 else (y, m + 1)


def monthly_freshness(period: str | None, probe=None) -> dict:
    """Monthly freshness by ASKING BDDK, not by guessing a date.

    BDDK publishes no calendar, so the authoritative question is "has BDDK
    published the next month yet?" — the same one-request probe the extractor
    uses (src/scrapers/bddk_probe). If BDDK has published it and D1 doesn't have
    it → the extractor missed a release (stale). If BDDK hasn't → we hold the
    latest data that exists → fresh. Only when BDDK can't be reached do we fall
    back to the schedule estimate (next_monthly_due). `probe` is injectable.

    Returns {status: fresh|stale|unknown, latest_period, next_period, note} —
    consumed both by the alert (below) and the /admin panel (via source_freshness).
    """
    if not period:
        return {"status": "unknown", "latest_period": None, "next_period": None,
                "note": "no monthly data in D1"}
    ny, nm = _next_month(period)
    next_period = f"{ny}-{nm:02d}"

    if probe is None:
        try:
            from src.scrapers.bddk_probe import monthly_is_published as probe
        except Exception:
            probe = None
    published: bool | None = None
    if probe is not None:
        try:
            published = probe(ny, nm)
        except Exception as e:
            print(f"monthly probe unreachable ({e}); using schedule backstop", file=sys.stderr)
            published = None

    if published is True:
        status = "stale"
        note = f"{next_period} is published by BDDK but not in D1 — the extractor missed a release"
    elif published is False:
        status = "fresh"
        note = f"{next_period} not yet published by BDDK"
    else:
        # Backstop only: BDDK unreachable — lean on the schedule estimate.
        due = next_monthly_due(period)
        overdue = due and (date.today() - due).days > MONTHLY_OVERDUE_GRACE_DAYS
        status = "stale" if overdue else "fresh"
        note = (
            f"next was due ~{due.isoformat()} and BDDK could not be probed"
            if overdue
            else f"next (~{next_period}) not due yet; BDDK not probed"
        )
    return {"status": status, "latest_period": period, "next_period": next_period, "note": note}


def monthly_problem(period: str | None, probe=None) -> str | None:
    """The alert line (None = nothing to alert), derived from monthly_freshness."""
    f = monthly_freshness(period, probe)
    if f["latest_period"] is None:
        return "Monthly bulletin: no data"
    return f"Monthly bulletin: {f['note']}" if f["status"] == "stale" else None


def execute_d1(sql: str) -> bool:
    """Run one write statement on remote D1. Non-fatal: the table may not exist
    yet (pre-deploy), or D1 hiccupted — a monitoring write must not take the
    health check (or a push that stamps a marker) down with it."""
    cmd = ["npx", "--yes", "wrangler", "d1", "execute", "bddk-data", "--remote", "--command", sql]
    res = subprocess.run(
        cmd, cwd=str(WEB), capture_output=True, text=True, shell=os.name == "nt"
    )
    if res.returncode != 0:
        print(f"could not write to D1: {res.stderr[-300:]}", file=sys.stderr)
        return False
    return True


def write_freshness(source: str, f: dict) -> None:
    """Persist the freshness verdict to remote D1 (source_freshness) for /admin."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def lit(v) -> str:
        return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"

    execute_d1(
        "INSERT OR REPLACE INTO source_freshness "
        "(source, checked_at, status, latest_period, note) VALUES "
        f"({lit(source)}, {lit(now)}, {lit(f['status'])}, "
        f"{lit(f['latest_period'])}, {lit(f['note'])})"
    )


# --- the coverage spine --------------------------------------------------------
#
# push_to_d1 stamps source_freshness ('audit_spine') every time a push ships the
# spine tables. Two failure modes are invisible without it: a lane REGISTERED in
# code but never synced to D1 (risk_profile, 2026-09-16 — the admin matrix simply
# omitted it), and a refresh-audit lane that has stopped running so the spine is
# quietly frozen. The panel shows the marker; this check ALERTS on it.

SPINE_STALE_DAYS = 10  # refresh-audit runs most days in filing windows.

# Between filing windows refresh-audit has no schedule at all (after Nov 30 the
# next run is Jan 20), so a bare 10-day limit fired every day of the quiet
# season from 2026-12-10. The limit now runs from the workflow's last
# SCHEDULED day, read from its own cron lines, not from today.
REFRESH_AUDIT_WORKFLOW = ROOT / ".github" / "workflows" / "refresh-audit.yml"


def _cron_field(field: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in field.split(","):
        if part == "*":
            out.update(range(lo, hi + 1))
        elif "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def days_since_last_scheduled_audit(today: date | None = None,
                                    workflow_text: str | None = None) -> int:
    """Whole days from refresh-audit's most recent scheduled day to `today`
    (0 inside a filing window). Day-of-month + month fields only, which is all
    that workflow's crons use; anything unparsable counts as 0 (strict)."""
    import re
    from datetime import timedelta
    today = today or datetime.now(timezone.utc).date()
    try:
        text = workflow_text if workflow_text is not None else REFRESH_AUDIT_WORKFLOW.read_text(encoding="utf-8")
        specs = []
        for m in re.finditer(r'cron:\s*"([^"]+)"', text):
            f = m.group(1).split()
            if len(f) == 5 and not text[max(0, m.start() - 40):m.start()].rstrip().endswith("#"):
                specs.append((_cron_field(f[2], 1, 31), _cron_field(f[3], 1, 12)))
        if not specs:
            return 0
        for back in range(0, 400):
            d = today - timedelta(days=back)
            if any(d.day in dom and d.month in mon for dom, mon in specs):
                return back
    except Exception:  # noqa: BLE001 — fall back to the strict limit
        pass
    return 0


def audit_spine_problem(rows: list[dict] | None = None,
                        registry_lanes: int | None = None,
                        quiet_days: int | None = None) -> str | None:
    """The alert line (None = healthy) for the coverage spine marker.

    `rows`/`registry_lanes` are injectable for tests; the default path reads
    remote D1 once and imports the registry the pipeline itself uses."""
    try:
        if rows is None:
            rows = query_d1_rows(
                "SELECT (SELECT checked_at FROM source_freshness WHERE source = 'audit_spine') "
                "AS checked_at, (SELECT latest_period FROM source_freshness "
                "WHERE source = 'audit_spine') AS lanes_declared, "
                "(SELECT COUNT(*) FROM bank_audit_statement_types) AS lanes_in_d1")
        if registry_lanes is None:
            from src.audit_reports import registry
            registry_lanes = len(registry.REGISTRY)
        m = rows[0] if rows else {}
        if not m.get("checked_at"):
            return "Coverage spine: no sync marker — sync_audit_expected has never pushed"
        d1 = int(m.get("lanes_in_d1") or 0)
        declared = int(m.get("lanes_declared") or 0)
        if d1 < registry_lanes or declared < registry_lanes:
            return (f"Coverage spine: registry declares {registry_lanes} lanes, "
                    f"D1 holds {d1} (last sync shipped {declared}) — spine sync pending")
        age = hours_since(m.get("checked_at"))
        if quiet_days is None:
            quiet_days = days_since_last_scheduled_audit()
        limit = SPINE_STALE_DAYS + quiet_days
        if age is not None and age > limit * 24:
            return f"Coverage spine: last sync {age / 24:.1f}d ago (limit {limit}d)"
    except Exception as exc:  # noqa: BLE001 — additive monitoring never blocks the rest
        print(f"spine check skipped: {exc}", file=sys.stderr)
    return None


def write_coverage_trend() -> None:
    """One snapshot row per run into coverage_trend (migration 0055).

    The admin panel renders error/missing as deltas over days, not just
    point-in-time counts — 'are we getting cleaner?' was unanswerable before
    this. Direct wrangler write, deliberately outside SYNC_TABLES (the 0028
    source_freshness precedent). Non-fatal."""
    try:
        counts = {r["status"]: int(r["n"]) for r in query_d1_rows(
            "SELECT status, COUNT(*) AS n FROM bank_audit_coverage GROUP BY status")}
        lanes = int(query_d1_rows(
            "SELECT COUNT(DISTINCT statement_type) AS lanes FROM bank_audit_coverage"
        )[0]["lanes"])
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        vals = [str(counts.get(s, 0)) for s in ("ok", "manual", "error", "missing", "not_expected")]
        execute_d1(
            "INSERT INTO coverage_trend "
            "(checked_at, ok, manual, error, missing, not_expected, lanes) VALUES "
            f"('{now}', {', '.join(vals)}, {lanes})")
    except Exception as exc:  # noqa: BLE001
        print(f"coverage trend skipped: {exc}", file=sys.stderr)


def hours_since(ts: str | None) -> float | None:
    if not ts:
        return None
    norm = ts if "T" in ts else ts.replace(" ", "T")
    iso = norm.replace("Z", "") + "+00:00" if not norm.endswith("+00:00") else norm
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - dt).total_seconds() / 3600


def query_d1(sql: str = SQL) -> dict:
    rows = query_d1_rows(sql)
    if not rows:
        raise RuntimeError("query returned no rows")
    return rows[0]


def query_d1_rows(sql: str) -> list[dict]:
    """Every row of a read-only query. `query_d1` is the one-row case.

    The statement is flattened to one line first. `wrangler d1 execute
    --command` does not survive an embedded newline: measured on Windows
    2026-08-16 it failed every attempt, twice with `exit 1` and twice with a
    libuv assertion (`UV_HANDLE_CLOSING`, exit 3221226505). The module's own
    SQL constant is newline-free by construction, which is why nothing had hit
    this before; a readable triple-quoted query is the natural way to write the
    next one.
    """
    cmd = [
        "npx", "--yes", "wrangler", "d1", "execute", "bddk-data",
        "--remote", "--json", "--command", " ".join(sql.split()),
    ]
    res = subprocess.run(
        cmd, cwd=str(WEB), capture_output=True, text=True, shell=os.name == "nt"
    )
    if res.returncode != 0:
        raise RuntimeError(f"wrangler exit {res.returncode}: {res.stderr[-500:]}")
    data = json.loads(res.stdout)
    return (data[0] if isinstance(data, list) else data)["results"]


# --- the filing-season gap ---------------------------------------------------
#
# Every other check here asks whether data we HAVE has gone stale. None of them
# can see data we never acquired, and that is the failure this lane actually
# has: on 2026-08-16, thirteen banks had published 2026Q2 — İş Bankası ten days
# earlier — and the audit pipeline held nothing for any of them. Each daily run
# reported `new=0 changed=False` and exited green, which is also exactly what a
# quarter in which nobody filed looks like.
#
# The signal was already in the database. `bank_earnings` carries a KAP
# `results_filing` per (bank, period); `bank_audit_extractions` carries what we
# extracted. The gap between them is the alert, and no calendar is needed: the
# period tracked is simply the newest one anyone has filed.
#
# Grace, because a KAP filing genuinely precedes the bank's own IR page — TEB
# filed on 07-23 and the PDF appeared on 07-26. Alerting on the filing day would
# fire on every bank every quarter and get muted.
FILING_GAP_GRACE_DAYS = 4

# Amber is "worth a look"; this is "the quarter is incomplete and nothing is on
# its way". 2026Q3 was amber for three weeks — 17 banks on 11-16, the oldest 20
# days, under the same heading as "TEFAS funds: stale" — and every run exited
# green while 24 banks, 46% of the sector's assets, had no acquisition target
# at all. Inside a filing window refresh-audit runs daily, so a filing this old
# is not waiting for a cron: the acquisition path has failed on it.
FILING_GAP_RED_DAYS = 10

FILING_GAP_SQL = """
SELECT e.ticker AS ticker, e.period AS period,
       MIN(substr(e.event_date, 1, 10)) AS filed_on
FROM bank_earnings e
WHERE e.kind = 'results_filing'
  AND e.period = (SELECT MAX(period) FROM bank_earnings WHERE kind='results_filing')
  AND NOT EXISTS (
        SELECT 1 FROM bank_audit_extractions x
        WHERE x.bank_ticker = e.ticker AND x.period = e.period AND x.success = 1)
GROUP BY e.ticker, e.period
ORDER BY filed_on, ticker
"""

# The registry carries the reporting period, not the day the regulator received
# the report, so a registry-only row is aged from the quarter's first KAP
# filing — the earliest evidence that the quarter's filings have begun.
FIRST_FILED_SQL = (
    "SELECT period, MIN(substr(event_date, 1, 10)) AS filed_on "
    "FROM bank_earnings WHERE kind = 'results_filing' GROUP BY period")


def registry_gap_rows(kap_rows: list[dict]) -> list[dict]:
    """Gap rows for the filings BDDK's own registry lists that the lane holds.

    KAP's results filings are a proxy for "published": three of the 38 banks
    never file there, and through 2026Q3 the KAP diff could name only the
    banks that do — 17 on 11-16, against 24 reports the regulator held. The
    registry (BdrUyg) is complete by construction: one row per report the
    regulator received. Only its newest period is read, and only for banks the
    KAP half did not already name.

    Silent when the listing is unreadable — the KAP half still runs, and
    refresh-audit warns on its own unreadable listing.
    """
    try:
        from src.audit_reports import document_origin_listing as listing
        body, _ = listing.fetch_listing()
        names = json.loads(listing.NAMES_PATH.read_text(encoding="utf-8"))["banks"]
        by_name = {listing._literal(name): ticker for ticker, name in names.items()}
        newest, tickers = None, set()
        for _ordinal, texts, _links in listing._listed_rows(body):
            if len(texts) != 5 or not texts[1].isdigit() or texts[2] not in ("3", "6", "9", "12"):
                continue
            ticker = by_name.get(texts[0])
            if ticker is None:
                continue
            period = f"{texts[1]}Q{int(texts[2]) // 3}"
            if newest is None or period > newest:
                newest, tickers = period, {ticker}
            elif period == newest:
                tickers.add(ticker)
        if newest is None:
            return []
        held = {r["ticker"] for r in query_d1_rows(
            "SELECT DISTINCT bank_ticker AS ticker FROM bank_audit_extractions "
            f"WHERE success = 1 AND period = '{newest}'")}
        named = {(r.get("ticker"), r.get("period")) for r in kap_rows}
        first = {r["period"]: r["filed_on"] for r in query_d1_rows(FIRST_FILED_SQL)}
        return [{"ticker": t, "period": newest, "filed_on": first.get(newest),
                 "source": "registry"}
                for t in sorted(tickers - held) if (t, newest) not in named]
    except Exception as e:                                   # noqa: BLE001
        print(f"registry filing-gap check unavailable: {e}", file=sys.stderr)
        return []


def load_filing_gap_rows() -> list[dict]:
    """Every filing a source says exists that the lane holds no extraction of.

    Never raises — a check that takes the health-check down teaches you to
    ignore the health check.
    """
    try:
        rows = query_d1_rows(FILING_GAP_SQL)
    except Exception as e:                                   # noqa: BLE001
        print(f"filing-gap check unavailable: {e}", file=sys.stderr)
        return []
    return rows + registry_gap_rows(rows)


def _aged_gaps(rows: list[dict], today: date) -> list[tuple[str, int | None, str]]:
    """(ticker, age in days or None, source) for every overdue filing, oldest
    first.

    A KAP row with no usable date is dropped. A registry row keeps its place
    undated: the regulator holds a report we do not, and that is worth a line
    even when nothing dates it — it just can never be the red one.
    """
    aged = []
    for r in rows:
        try:
            age = (today - date.fromisoformat(r.get("filed_on"))).days
        except (TypeError, ValueError):
            if r.get("source") != "registry":
                continue
            age = None
        if age is not None and age < FILING_GAP_GRACE_DAYS:
            continue
        aged.append((r.get("ticker"), age, r.get("source", "kap")))
    aged.sort(key=lambda t: -(t[1] if t[1] is not None else -1))
    return aged


def filing_gap_problem(rows: list[dict] | None = None,
                       today: date | None = None) -> str | None:
    """Alert text for banks that published the quarter but are not in the lane.

    Silent when nothing is overdue. Never raises on a query failure — a check
    that takes the health-check down teaches you to ignore the health check.
    """
    if rows is None:
        rows = load_filing_gap_rows()
    today = today or datetime.now(timezone.utc).date()
    overdue = _aged_gaps(rows, today)
    if not overdue:
        return None
    period = rows[0].get("period", "?")

    def _named(t: str, a: int | None, s: str) -> str:
        if a is None:
            return f"{t} (undated, {s})"
        return f"{t} ({a}d, {s})" if s == "registry" else f"{t} ({a}d)"

    listed = ", ".join(_named(t, a, s) for t, a, s in overdue)
    return (f"{period} published but not acquired: {len(overdue)} bank(s) — "
            f"{listed}")


def filing_gap_red(rows: list[dict] | None = None,
                   today: date | None = None) -> bool:
    """True once any filing has waited FILING_GAP_RED_DAYS unheld."""
    if rows is None:
        rows = load_filing_gap_rows()
    today = today or datetime.now(timezone.utc).date()
    return any(a is not None and a >= FILING_GAP_RED_DAYS
               for _t, a, _s in _aged_gaps(rows, today))


def d1_spend_problem(used: int | None = None) -> str | None:
    """Alert text when this cycle's D1 writes cross the warn line, else None.

    Silent when the reading is unavailable (no credentials, no network): a spend
    alert that fires on its own blindness gets muted, and a muted alert is worse
    than none. The push guard is the enforcing half and does not depend on this.
    """
    if used is None:
        acct = os.environ.get("CF_ACCOUNT_TAG") or os.environ.get("R2_ACCOUNT_ID")
        tok = os.environ.get("CLOUDFLARE_API_TOKEN")
        if not (acct and tok):
            return None
        used = cycle_rows_written(acct, tok)
    if used is None:
        return None
    pct = used / D1_MONTHLY_ALLOWANCE
    if pct < D1_SPEND_WARN_FRACTION:
        return None
    cycle = cycle_start(date.today())
    if used <= D1_MONTHLY_ALLOWANCE:
        return (f"D1 writes {used:,} of {D1_MONTHLY_ALLOWANCE:,} this cycle "
                f"({pct:.0%}, since {cycle}) — headroom is nearly gone")
    over = used - D1_MONTHLY_ALLOWANCE
    return (f"D1 writes {used:,} this cycle (since {cycle}) — {over:,} OVER the "
            f"{D1_MONTHLY_ALLOWANCE:,} allowance, ~${over / 1e6:.2f} so far; "
            f"campaign pushes are being refused until it rolls over")


# --- the hourly news trigger -----------------------------------------------------

NEWS_TRIGGER_HOURS = 3


def news_trigger_problem(checked_at: str | None, now: datetime | None = None) -> str | None:
    """The news feed's hourly runs are started by the web Worker's cron trigger.
    If that stops, the workflow's own daily run keeps the 36h limit green while
    the page falls most of a day behind, so ask on a weekday inside the hourly
    window (05:35-17:35 UTC) whether a run happened in the last few hours."""
    now = now or datetime.now(timezone.utc)
    if not checked_at or now.weekday() > 4 or not 9 <= now.hour < 18:
        return None
    age = (now - datetime.fromisoformat(checked_at)).total_seconds() / 3600
    if age <= NEWS_TRIGGER_HOURS:
        return None
    return (f"News feed: last run {age:.0f}h ago on a weekday; the web Worker's hourly "
            "trigger is not starting refresh-news-feed.yml (GITHUB_DISPATCH_TOKEN expired?)")


OWNERSHIP_REGISTRY = WEB / "app" / "lib" / "ownership-registry.json"
# A fund held for its own investors: /ownership shows it under "other".
_INDEX_FUND = re.compile(r"PORTFOY .*\bFONU$")


def _fold_holder(name: str) -> str:
    """Capitals without diacritics; mirrors foldName in ownership-companies.ts."""
    text = unicodedata.normalize("NFKD", name.replace("ı", "i"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).upper().split())


def ownership_problem(rows: list[dict] | None = None, registry: dict | None = None) -> str | None:
    """Name the KAP shareholders /ownership cannot attribute to an owner yet.

    KAP is re-read every Saturday, so a new owner arrives by itself. The page
    shows it under its filed name in the neutral colour; who it belongs to
    (state, domestic, foreign, which group) needs one line in the registry.
    """
    if registry is None:
        registry = json.loads(OWNERSHIP_REGISTRY.read_text(encoding="utf-8"))
    if rows is None:
        try:
            rows = query_d1_rows(
                "SELECT bank_ticker, holder, ratio_pct FROM kap_ownership "
                "WHERE item = 'shareholder' AND ratio_pct >= 1"
            )
        except Exception as e:  # noqa: BLE001 - a failed read is not an unknown owner
            print(f"ownership check skipped: {e}", file=sys.stderr)
            return None
    known = tuple(registry["holders"]) + tuple(registry["splits"])
    unknown = []
    for row in rows:
        fold = _fold_holder(row.get("holder") or "")
        aggregate = re.match(r"(DIGER|TOPLAM|GENEL TOPLAM|HALKA ACIK|OTHER|TOTAL|PUBLIC|FREE FLOAT)\b", fold)
        if not fold or aggregate or _INDEX_FUND.search(fold) or f"{fold} ".startswith(known):
            continue
        unknown.append(f"{row['bank_ticker']} {row['holder']} ({row['ratio_pct']:g}%)")
    if not unknown:
        return None
    return ("Ownership page: new shareholder not in ownership-registry.json: "
            + "; ".join(sorted(unknown)[:5]) + (f" and {len(unknown) - 5} more" if len(unknown) > 5 else ""))


def main() -> int:
    try:
        row = query_d1()
    except Exception as e:
        notify(f"⚠️ BDDK health-check could not query D1: {e}")
        print(f"health-check error: {e}", file=sys.stderr)
        return 0

    problems: list[str] = []
    # The one tier that fails the run. Every other line here is a freshness or
    # budget warning; this is data absent outright, and on 2026Q3 it sat for
    # three weeks in the amber list where it was indistinguishable from them.
    critical: list[str] = []

    # Monthly bulletin — ask BDDK (one probe), record the verdict for /admin, and
    # alert only if a published month is missing.
    mf = monthly_freshness(row.get("monthly_period"))
    write_freshness("bddk_monthly", mf)
    if mf["latest_period"] is None:
        problems.append("Monthly bulletin: no data")
    elif mf["status"] == "stale":
        problems.append(f"Monthly bulletin: {mf['note']}")

    for key, label, max_age in THRESHOLDS:
        age = hours_since(row.get(key))
        if age is None:
            problems.append(f"{label}: no data")
        elif age > max_age:
            problems.append(f"{label}: stale ({age / 24:.1f}d old, limit {max_age // 24}d)")

    trigger = news_trigger_problem(row.get("news_feed"))
    if trigger:
        problems.append(trigger)

    failed = row.get("audit_failed") or 0
    if failed > AUDIT_FAILED_ALERT:
        problems.append(f"Audit extractions failing: {failed} (baseline ~20)")

    gap_rows = load_filing_gap_rows()
    gap = filing_gap_problem(gap_rows)
    if gap:
        (critical if filing_gap_red(gap_rows) else problems).append(gap)

    owner = ownership_problem()
    if owner:
        problems.append(owner)

    spend = d1_spend_problem()
    if spend:
        problems.append(spend)

    spine = audit_spine_problem()
    if spine:
        problems.append(spine)

    # Snapshot regardless of verdicts — the trend needs the quiet days too.
    write_coverage_trend()

    if critical or problems:
        # Red leads the message and fails the run, so it is also red in Actions.
        # The steps after this one all run on `if: always()`.
        level = "🔴" if critical else "🟡"
        msg = f"{level} BDDK data health:\n- " + "\n- ".join(critical + problems)
        notify(msg)
        print(msg)
    else:
        print("✅ all sources fresh; audit extractions nominal")
    return 1 if critical else 0


if __name__ == "__main__":
    sys.exit(main())
