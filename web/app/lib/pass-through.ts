/**
 * Policy-rate pass-through: how much of the central bank's move since the
 * current cycle began has reached bank deposit and loan rates. Everything is
 * computed from the series; the cycle is found, never typed in.
 *
 * Cycle: the policy rate moves in steps. The current cycle starts at the first
 * step in the direction of the latest step, after the last step the other way
 * (or at the first step on record). The base is the rate just before it.
 */
export interface Pt {
  period: string; // ISO date
  value: number;
}

export interface Cycle {
  /** Last observation before the cycle's first move. */
  base: Pt;
  /** Latest observation. */
  latest: Pt;
  /** +1 tightening, −1 easing. */
  direction: 1 | -1;
  /** Number of policy moves in the cycle. */
  moves: number;
}

const EPS = 1e-6;

export function policyCycle(policy: Pt[]): Cycle | null {
  const s = [...policy].sort((a, b) => a.period.localeCompare(b.period));
  const steps: { i: number; sign: 1 | -1 }[] = [];
  for (let i = 1; i < s.length; i++) {
    const d = s[i].value - s[i - 1].value;
    if (Math.abs(d) > EPS) steps.push({ i, sign: d > 0 ? 1 : -1 });
  }
  const last = steps.at(-1);
  if (!last) return null;
  let k = steps.length - 1;
  while (k > 0 && steps[k - 1].sign === last.sign) k--;
  return { base: s[steps[k].i - 1], latest: s[s.length - 1], direction: last.sign, moves: steps.length - k };
}

/** The value on or before `date` (series sorted ascending), or null. */
export function valueAt(series: Pt[], date: string): number | null {
  let v: number | null = null;
  for (const p of series) {
    if (p.period > date) break;
    v = p.value;
  }
  return v;
}

export interface PassThrough {
  key: string;
  /** Bank rate change since the cycle's base, pp. */
  delta: number;
  /** Share of the policy move passed through, %. */
  ratio: number;
  latest: Pt;
}

/** Each bank rate's change since the base against the policy rate's. */
export function passThrough(cycle: Cycle, rates: Record<string, Pt[]>): PassThrough[] {
  const policyMove = cycle.latest.value - cycle.base.value;
  if (Math.abs(policyMove) < EPS) return [];
  const out: PassThrough[] = [];
  for (const [key, raw] of Object.entries(rates)) {
    const s = [...raw].sort((a, b) => a.period.localeCompare(b.period));
    const before = valueAt(s, cycle.base.period);
    const latest = s.at(-1);
    if (before == null || !latest) continue;
    const delta = latest.value - before;
    out.push({ key, delta, ratio: (delta / policyMove) * 100, latest });
  }
  return out;
}

/** Change since the base, pp, on the weekly survey's dates, policy included. */
export function sinceBase(
  cycle: Cycle,
  policy: Pt[],
  rates: Record<string, Pt[]>,
  policyKey = "POLICY",
): { period: string; bank_type_code: string; value: number | null }[] {
  const sortedPolicy = [...policy].sort((a, b) => a.period.localeCompare(b.period));
  const rows: { period: string; bank_type_code: string; value: number | null }[] = [];
  const dates = new Set<string>();
  for (const [key, raw] of Object.entries(rates)) {
    const s = [...raw].sort((a, b) => a.period.localeCompare(b.period));
    const before = valueAt(s, cycle.base.period);
    if (before == null) continue;
    for (const p of s) {
      if (p.period < cycle.base.period) continue;
      rows.push({ period: p.period, bank_type_code: key, value: p.value - before });
      dates.add(p.period);
    }
  }
  for (const d of [...dates].sort()) {
    const v = valueAt(sortedPolicy, d);
    rows.push({ period: d, bank_type_code: policyKey, value: v == null ? null : v - cycle.base.value });
  }
  return rows.sort((a, b) => a.period.localeCompare(b.period) || a.bank_type_code.localeCompare(b.bank_type_code));
}
