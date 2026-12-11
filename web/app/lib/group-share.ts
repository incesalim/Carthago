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

