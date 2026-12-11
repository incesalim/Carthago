/**
 * Each bank group's share of the sector total, per period, from the weekly
 * bulletin's levels (state + domestic private + foreign deposit banks +
 * participation + development & investment = sector). A share is null when
 * either the group or the sector printed nothing that week — never 0.
 */
export interface LevelRow {
  period: string;
  bank_type_code: string;
  value: number | null;
}

export function groupShares(rows: LevelRow[], sectorCode = "10001"): LevelRow[] {
  const sector = new Map<string, number | null>();
  for (const r of rows) if (r.bank_type_code === sectorCode) sector.set(r.period, r.value);
  return rows
    .filter((r) => r.bank_type_code !== sectorCode && sector.has(r.period))
    .map((r) => {
      const total = sector.get(r.period);
      return {
        period: r.period,
        bank_type_code: r.bank_type_code,
        value: r.value == null || total == null || total === 0 ? null : (r.value / total) * 100,
      };
    });
}

/** A group's latest share and its change over `back` published periods. */
export function shareMove(
  shares: LevelRow[],
  code: string,
  back: number,
): { now: number; then: number; period: string } | null {
  const own = shares.filter((r) => r.bank_type_code === code && r.value != null).sort((a, b) => a.period.localeCompare(b.period));
  const last = own.at(-1);
  const prior = own.at(-1 - back);
  return last && prior ? { now: last.value!, then: prior.value!, period: last.period } : null;
}

/**
 * Drop groups that hold none of the total in any period (development and
 * investment banks take no deposits, so their deposit share is 0 every week):
 * a flat zero line and a "0.0%" row say nothing. A group with any non-zero
 * share stays, and so does a group whose rows are all null — that is missing
 * data, not an empty book, and the chart shows it as a gap.
 */
export function withoutEmptyGroups(shares: LevelRow[]): LevelRow[] {
  const held = new Set(shares.filter((s) => s.value != null && s.value !== 0).map((s) => s.bank_type_code));
  const zero = new Set(shares.filter((s) => s.value === 0).map((s) => s.bank_type_code));
  return shares.filter((s) => held.has(s.bank_type_code) || !zero.has(s.bank_type_code));
}
