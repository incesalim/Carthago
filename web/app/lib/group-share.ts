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


const DAY = 86_400_000;

/**
 * Each group's share against the same week a year earlier, in percentage
 * points: the week 357–371 days back, nearest to 364, matched by date so the
 * 2023 hole in the weekly bulletin never pairs a week with the wrong base. No
 * base, no point (null), never a neighbour.
 */
export function shareChange(shares: LevelRow[]): LevelRow[] {
  const by = new Map<string, LevelRow[]>();
  for (const r of shares) {
    if (r.value == null) continue;
    const list = by.get(r.bank_type_code) ?? [];
    list.push(r);
    by.set(r.bank_type_code, list);
  }
  const out: LevelRow[] = [];
  for (const [code, list] of by) {
    list.sort((a, b) => a.period.localeCompare(b.period));
    const t = list.map((r) => Date.parse(`${r.period.slice(0, 10)}T00:00:00Z`));
    let j = 0;
    for (let i = 0; i < list.length; i++) {
      while (j < i && (t[i] - t[j]) / DAY > 371) j++;
      let best = -1, gap = Infinity;
      for (let k = j; k < i; k++) {
        const d = (t[i] - t[k]) / DAY;
        if (d < 357) break;
        if (Math.abs(d - 364) < gap) { best = k; gap = Math.abs(d - 364); }
      }
      if (best >= 0) out.push({ period: list[i].period, bank_type_code: code, value: (list[i].value as number) - (list[best].value as number) });
    }
  }
  return out.sort((a, b) => a.period.localeCompare(b.period) || a.bank_type_code.localeCompare(b.bank_type_code));
}
