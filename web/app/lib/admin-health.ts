/**
 * Admin health — read-only D1 queries that answer "is the data fresh and did
 * the scrapers work?". Each source reports its latest data period, when it was
 * last ingested, a row count, and a freshness status derived from the expected
 * refresh cadence. (Audit extraction / structural-validation detail lives in the
 * coverage matrix — see app/lib/coverage.ts — not here.)
 *
 * Every query is wrapped so a missing table/column (e.g. evds_series isn't in
 * web/migrations) degrades to "unknown" instead of breaking the page.
 */
import { getDB } from "./db";
import { nextMonthlyBulletinDue } from "./ahead";

export type FreshnessStatus = "fresh" | "late" | "stale" | "unknown";

export interface SourceHealth {
  key: string;
  label: string;
  /** Human period of the freshest data point (informational). */
  latestPeriod: string | null;
  /** ISO-ish timestamp of the most recent ingest. */
  lastRefresh: string | null;
  rowCount: number | null;
  /** Hours since lastRefresh. */
  ageHours: number | null;
  /** Expected refresh cadence in hours (drives the status colour). */
  cadenceHours: number;
  status: FreshnessStatus;
  note?: string;
}

export interface HealthReport {
  sources: SourceHealth[];
}

type DB = Awaited<ReturnType<typeof getDB>>;

/** Run a single-row query, returning null on any error (missing table/column). */
async function safeFirst<T>(db: DB, sql: string): Promise<T | null> {
  try {
    return await db.prepare(sql).first<T>();
  } catch {
    return null;
  }
}

/** Parse a D1 timestamp ("YYYY-MM-DD HH:MM:SS" / ISO) as UTC → hours since now. */
function hoursSince(ts: string | null | undefined): number | null {
  if (!ts) return null;
  const norm = ts.includes("T") ? ts : ts.replace(" ", "T");
  const ms = Date.parse(norm.endsWith("Z") || /[+-]\d\d:?\d\d$/.test(norm) ? norm : `${norm}Z`);
  if (Number.isNaN(ms)) return null;
  return (Date.now() - ms) / 3_600_000;
}

function statusFor(ageHours: number | null, cadenceHours: number): FreshnessStatus {
  if (ageHours == null) return "unknown";
  if (ageHours <= cadenceHours * 1.5) return "fresh";
  if (ageHours <= cadenceHours * 3) return "late";
  return "stale";
}

const DAY = 24;
const WEEK = 24 * 7;
const MONTH = 24 * 31;
/** Days past the expected release before a missing month reads "stale". */
const MONTHLY_OVERDUE_GRACE_DAYS = 14;

/**
 * The BDDK monthly bulletin publishes ~once a month with a 4–11 week lag, and the
 * non-destructive upsert never rewrites an unchanged month — so `downloaded_at`
 * freezes the day a month lands, and an age-vs-cadence check reads "stale" for
 * the weeks BETWEEN releases even though we hold the latest data that exists.
 *
 * So freshness here is schedule-aware, not age-based: while we hold the latest
 * month due by now (per nextMonthlyBulletinDue), we're fresh; only once the NEXT
 * month is genuinely overdue does it go late → stale.
 */
function monthlyStatus(latestPeriod: string | null): FreshnessStatus {
  if (!latestPeriod) return "unknown";
  const due = nextMonthlyBulletinDue(latestPeriod);
  if (!due) return "unknown";
  const overdueDays = (Date.now() - Date.parse(`${due.date}T00:00:00Z`)) / 86_400_000;
  if (overdueDays < 0) return "fresh"; // the next month isn't due yet
  if (overdueDays <= MONTHLY_OVERDUE_GRACE_DAYS) return "late";
  return "stale";
}

async function monthlySource(db: DB): Promise<SourceHealth> {
  const agg = await safeFirst<{ last_refresh: string | null; n: number }>(
    db,
    "SELECT MAX(downloaded_at) AS last_refresh, COUNT(*) AS n FROM balance_sheet",
  );
  const period = await safeFirst<{ year: number; month: number }>(
    db,
    "SELECT year, month FROM balance_sheet ORDER BY year DESC, month DESC LIMIT 1",
  );
  const fails = await safeFirst<{ n: number }>(
    db,
    "SELECT COUNT(*) AS n FROM download_log WHERE status IS NOT NULL AND status <> 'success'",
  );
  // The daily health check probes BDDK and records the verdict here (ground
  // truth); the Worker can't probe per request. Trust it while it's still about
  // the month we currently hold — otherwise the data advanced since the last
  // check, so fall back to the schedule estimate.
  const recorded = await safeFirst<{
    status: string;
    note: string | null;
    checked_at: string | null;
    latest_period: string | null;
  }>(
    db,
    "SELECT status, note, checked_at, latest_period FROM source_freshness WHERE source = 'bddk_monthly'",
  );

  const latestPeriod = period
    ? `${period.year}-${String(period.month).padStart(2, "0")}`
    : null;
  const probed =
    recorded &&
    recorded.latest_period === latestPeriod &&
    ["fresh", "late", "stale", "unknown"].includes(recorded.status)
      ? recorded
      : null;

  let status: FreshnessStatus;
  const noteParts: string[] = [];
  if (probed) {
    status = probed.status as FreshnessStatus;
    if (probed.note) noteParts.push(probed.note);
    const probedAge = hoursSince(probed.checked_at);
    if (probedAge != null) noteParts.push(`probed ${probedAge < 36 ? "today" : `${Math.round(probedAge / 24)}d ago`}`);
  } else {
    // No usable probe result yet → the schedule estimate (still schedule-aware,
    // never the old age-based check).
    status = monthlyStatus(latestPeriod);
    const due = latestPeriod ? nextMonthlyBulletinDue(latestPeriod) : null;
    if (due && status === "fresh") noteParts.push(`next (${due.record}) due ~${due.date}`);
  }
  if (fails && fails.n > 0) noteParts.push(`${fails.n} non-success rows in download_log`);

  return {
    key: "monthly",
    label: "Monthly bulletin",
    latestPeriod,
    lastRefresh: agg?.last_refresh ?? null,
    rowCount: agg?.n ?? null,
    ageHours: hoursSince(agg?.last_refresh),
    cadenceHours: MONTH,
    status,
    note: noteParts.length ? noteParts.join(" · ") : undefined,
  };
}

async function simpleSource(
  db: DB,
  opts: {
    key: string;
    label: string;
    table: string;
    periodCol: string;
    refreshCol: string;
    cadenceHours: number;
  },
): Promise<SourceHealth> {
  const { key, label, table, periodCol, refreshCol, cadenceHours } = opts;
  const agg = await safeFirst<{ latest: string | null; last_refresh: string | null; n: number }>(
    db,
    `SELECT MAX(${periodCol}) AS latest, MAX(${refreshCol}) AS last_refresh, COUNT(*) AS n FROM ${table}`,
  );
  // EVDS-style tables may lack a refresh column; fall back to the period.
  const lastRefresh = agg?.last_refresh ?? agg?.latest ?? null;
  const ageHours = hoursSince(lastRefresh);
  return {
    key,
    label,
    latestPeriod: agg?.latest ?? null,
    lastRefresh,
    rowCount: agg?.n ?? null,
    ageHours,
    cadenceHours,
    status: statusFor(ageHours, cadenceHours),
  };
}

async function evdsSource(db: DB): Promise<SourceHealth> {
  // evds_series isn't in web/migrations; query period_date only (no guaranteed
  // refresh column) and fall back gracefully.
  const withRefresh = await safeFirst<{ latest: string | null; last_refresh: string | null; n: number }>(
    db,
    "SELECT MAX(period_date) AS latest, MAX(downloaded_at) AS last_refresh, COUNT(*) AS n FROM evds_series",
  );
  const agg =
    withRefresh ??
    (await safeFirst<{ latest: string | null; n: number }>(
      db,
      "SELECT MAX(period_date) AS latest, COUNT(*) AS n FROM evds_series",
    ));
  const latest = agg?.latest ?? null;
  const lastRefresh = (agg as { last_refresh?: string | null })?.last_refresh ?? latest;
  // Age comes from the DATA date, not from downloaded_at. Since 2026-07-27 the
  // EVDS scraper only writes rows whose value CHANGED (it used to re-stamp all
  // ~53k rows daily, which cost ~17M rows written/month in D1 for identical
  // data), so downloaded_at now means "when the data last moved". Judging
  // freshness on it would paint the panel amber every quiet weekend. period_date
  // advances on every TCMB business-day publication and also catches a genuine
  // publishing break, which downloaded_at never could. Same reasoning and the
  // same threshold as scripts/healthcheck.py; lastRefresh is display only.
  const ageHours = hoursSince(latest);
  return {
    key: "evds",
    label: "EVDS (rates / FX)",
    latestPeriod: latest,
    lastRefresh,
    rowCount: agg?.n ?? null,
    ageHours,
    // TCMB publishes on business days, so a normal Fri→Mon gap is ~72h. At the
    // 1.5x "fresh" multiplier a 3-day cadence tolerates that plus a holiday.
    cadenceHours: 3 * DAY,
    status: statusFor(ageHours, 3 * DAY),
  };
}

async function auditSource(db: DB): Promise<SourceHealth> {
  const agg = await safeFirst<{
    latest: string | null;
    last_refresh: string | null;
    n: number;
    failed: number;
  }>(
    db,
    "SELECT MAX(period) AS latest, MAX(extracted_at) AS last_refresh, COUNT(*) AS n, " +
      "SUM(CASE WHEN success=0 THEN 1 ELSE 0 END) AS failed FROM bank_audit_extractions",
  );
  // success records core BS/P&L extraction, not every lane's validation and not
  // full-document completeness. Name that scope explicitly in the vitals band.
  const n = agg?.n ?? 0;
  const status: FreshnessStatus =
    n === 0 ? "unknown" : (agg?.failed ?? 0) > 0 ? "late" : "fresh";
  return {
    key: "audit",
    label: "Audit core statements",
    latestPeriod: agg?.latest ?? null,
    lastRefresh: agg?.last_refresh ?? null,
    rowCount: n,
    ageHours: hoursSince(agg?.last_refresh),
    cadenceHours: WEEK,
    status,
    note: `${n.toLocaleString("en-US")} filings${(agg?.failed ?? 0) > 0 ? ` · ${agg?.failed} failed core extraction` : ""}`,
  };
}

export async function getHealthReport(): Promise<HealthReport> {
  const db = await getDB();
  const [monthly, weekly, evds, audit, news, newsFeed, regulation] = await Promise.all([
    monthlySource(db),
    simpleSource(db, {
      key: "weekly",
      label: "Weekly bulletin",
      table: "weekly_series",
      periodCol: "period_date",
      refreshCol: "downloaded_at",
      // 9 days, not WEEK. downloaded_at changed meaning on 2026-08-04: the
      // weekly scraper stopped re-stamping BDDK's unchanged trailing 13-week
      // window (~26,600 rows a run, ~1.5M D1 writes/month), so this column now
      // marks when a new week LANDED rather than when the cron last ran. BDDK's
      // real cadence is 7 days but 17 of 341 gaps since 2019-11 ran longer, to a
      // maximum of 11 (public holidays). At the 1.5x fresh multiplier a 9-day
      // cadence tolerates 13.5 days, so a holiday gap stays green and two
      // consecutive missed weeks still go amber. Same reasoning and the same
      // shape as the EVDS note above; see scripts/healthcheck.py THRESHOLDS.
      cadenceHours: 9 * DAY,
    }),
    evdsSource(db),
    auditSource(db),
    simpleSource(db, {
      key: "news",
      label: "News",
      table: "news_items",
      periodCol: "published_at",
      refreshCol: "fetched_at",
      // 3 days, not one: since the press feeds moved to news_feed
      // (2026-12-24) this table holds official documents only, and a weekend
      // can pass without one. Unchanged rows are not re-stamped.
      cadenceHours: 3 * DAY,
    }),
    simpleSource(db, {
      key: "news_feed",
      label: "News feed",
      table: "news_feed_sources",
      // checked_at moves on every run, whether or not there was news.
      periodCol: "checked_at",
      refreshCol: "checked_at",
      cadenceHours: DAY,
    }),
    simpleSource(db, {
      key: "regulation",
      label: "Regulation briefings",
      table: "regulation_briefings",
      periodCol: "generated_at",
      refreshCol: "fetched_at",
      cadenceHours: WEEK,
    }),
  ]);

  return { sources: [monthly, weekly, evds, audit, news, newsFeed, regulation] };
}
