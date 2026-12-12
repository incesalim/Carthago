/**
 * Room to grow — how much more risk each bank's capital can carry before its
 * total capital ratio falls to BDDK's 12% target, and whether the past year's
 * capital growth kept up with its risk-weighted assets (SERVER fetch + pure math).
 *
 * The 12% is the target ratio BDDK uses to gate permissions and dividends; the
 * legal floor is 8% plus buffers. The per-bank buffer fields in
 * bank_audit_capital are too thin to build a bank-specific requirement (one
 * quarter, D-SIB surcharges missing), so the room is measured against the one
 * line every bank is held to in practice and the page says so.
 *
 *   room (₺)          = total capital ÷ 12% − RWA
 *   room (% of RWA)   = CAR ÷ 12 − 1
 *   CAR moves with    (1 + capital growth) ÷ (1 + RWA growth)
 *   quarters to 12%   = ln(CAR ÷ 12) ÷ (ln((1 + gRWA) ÷ (1 + gCap)) ÷ 4)
 *                       — only where RWA outgrew capital; "if both kept the
 *                       past year's pace", never a forecast.
 *
 * Growth is year on year against the same quarter a year earlier, from the
 * same validated table. Amounts are thousand TL as filed.
 */
import { cachedAll } from "./db";
import { peersOnly } from "./bank_names";
import { passesValidationSql } from "./validation-gate";
import { auditRatioLatestPeriod } from "./audit-ratios";
import { CAR_TARGET } from "./capital-thresholds";

export interface RoomInput {
  bank_ticker: string;
  capital: number | null;
  rwa: number | null;
  capitalPrior: number | null;
  rwaPrior: number | null;
}

export interface RoomRow {
  bank_ticker: string;
  car: number;
  /** ₺ thousand of extra RWA the capital carries at the target; negative = short. */
  room: number;
  /** Extra RWA as a share of today's, %. */
  roomPct: number;
  capitalGrowth: number | null;
  rwaGrowth: number | null;
  /** Quarters until CAR reaches the target at the window's pace; 0 if already below; null if the ratio is rising or growth is unknown. */
  quartersToTarget: number | null;
}

export interface RoomSummary {
  period: string;
  priorPeriod: string;
  rows: RoomRow[];
  /** Banks with both periods — the field the sector figures sum over. */
  n: number;
  sector: {
    car: number;
    room: number;
    roomPct: number;
    capitalGrowth: number;
    rwaGrowth: number;
    quartersToTarget: number | null;
  } | null;
  /** Banks whose RWA grew faster than their capital over the window. */
  outgrowing: number;
  /** Banks below the target now. */
  below: number;
}

/** Quarters the growth window spans. */
export const WINDOW_QUARTERS = 2;

export function shiftQuarter(period: string, by: number): string {
  const m = /^(\d{4})Q([1-4])$/.exec(period);
  if (!m) return period;
  const idx = Number(m[1]) * 4 + Number(m[2]) - 1 + by;
  return `${Math.floor(idx / 4)}Q${(idx % 4) + 1}`;
}

export function quartersToTarget(car: number, capitalGrowth: number | null, rwaGrowth: number | null, target = CAR_TARGET, window = WINDOW_QUARTERS): number | null {
  if (car <= target) return 0;
  if (capitalGrowth == null || rwaGrowth == null) return null;
  const perWindow = Math.log((1 + rwaGrowth / 100) / (1 + capitalGrowth / 100));
  if (!(perWindow > 0)) return null;
  return Math.log(car / target) / (perWindow / window);
}

function growth(now: number | null, then: number | null): number | null {
  return now != null && then != null && then > 0 ? (now / then - 1) * 100 : null;
}

export function roomRow(r: RoomInput, target = CAR_TARGET): RoomRow | null {
  if (r.capital == null || r.rwa == null || r.rwa <= 0 || r.capital <= 0) return null;
  const car = (r.capital / r.rwa) * 100;
  const capitalGrowth = growth(r.capital, r.capitalPrior);
  const rwaGrowth = growth(r.rwa, r.rwaPrior);
  return {
    bank_ticker: r.bank_ticker,
    car,
    room: r.capital / (target / 100) - r.rwa,
    roomPct: (car / target - 1) * 100,
    capitalGrowth,
    rwaGrowth,
    quartersToTarget: quartersToTarget(car, capitalGrowth, rwaGrowth, target),
  };
}

export function summarize(period: string, inputs: RoomInput[], target = CAR_TARGET): RoomSummary {
  const rows = inputs.map((r) => roomRow(r, target)).filter((r): r is RoomRow => r != null);
  // Tightest first: below the target, then the fewest quarters left, then the least room.
  const key = (r: RoomRow) => (r.quartersToTarget ?? Number.POSITIVE_INFINITY);
  rows.sort((a, b) => key(a) - key(b) || a.roomPct - b.roomPct);

  const both = inputs.filter((r) => r.capital != null && r.rwa != null && r.capitalPrior != null && r.rwaPrior != null
    && r.rwa > 0 && r.rwaPrior! > 0 && r.capital > 0 && r.capitalPrior! > 0);
  let sector: RoomSummary["sector"] = null;
  if (both.length > 0) {
    const cap = both.reduce((s, r) => s + r.capital!, 0);
    const rwa = both.reduce((s, r) => s + r.rwa!, 0);
    const capP = both.reduce((s, r) => s + r.capitalPrior!, 0);
    const rwaP = both.reduce((s, r) => s + r.rwaPrior!, 0);
    const car = (cap / rwa) * 100;
    const capitalGrowth = (cap / capP - 1) * 100;
    const rwaGrowth = (rwa / rwaP - 1) * 100;
    sector = {
      car,
      room: cap / (target / 100) - rwa,
      roomPct: (car / target - 1) * 100,
      capitalGrowth,
      rwaGrowth,
      quartersToTarget: quartersToTarget(car, capitalGrowth, rwaGrowth, target),
    };
  }
  return {
    period,
    priorPeriod: shiftQuarter(period, -WINDOW_QUARTERS),
    rows,
    n: both.length,
    sector,
    outgrowing: rows.filter((r) => r.capitalGrowth != null && r.rwaGrowth != null && r.rwaGrowth > r.capitalGrowth).length,
    below: rows.filter((r) => r.car < target).length,
  };
}

interface CapPair {
  bank_ticker: string;
  period: string;
  total_capital: number | null;
  total_rwa: number | null;
}

/** Latest audited quarter's room for every bank, with growth over the last two quarters. */
export async function capitalRoom(kind = "unconsolidated"): Promise<RoomSummary | null> {
  const period = await auditRatioLatestPeriod(kind);
  if (period == null) return null;
  const prior = shiftQuarter(period, -WINDOW_QUARTERS);
  const rows = await cachedAll<CapPair>(
    `SELECT bank_ticker, period, total_capital, total_rwa
       FROM bank_audit_capital c
      WHERE c.kind = ? AND c.period_type = 'current' AND c.period IN (?, ?)${passesValidationSql("c", "capital")}`,
    [kind, period, prior],
  );
  const now = new Map<string, CapPair>();
  const then = new Map<string, CapPair>();
  for (const r of peersOnly(rows)) (r.period === period ? now : then).set(r.bank_ticker, r);
  const inputs: RoomInput[] = [...now.values()].map((r) => ({
    bank_ticker: r.bank_ticker,
    capital: r.total_capital,
    rwa: r.total_rwa,
    capitalPrior: then.get(r.bank_ticker)?.total_capital ?? null,
    rwaPrior: then.get(r.bank_ticker)?.total_rwa ?? null,
  }));
  if (inputs.length === 0) return null;
  return summarize(period, inputs);
}
