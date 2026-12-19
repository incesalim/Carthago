/**
 * cron — just enough of GitHub Actions' five-field cron to answer two
 * questions about a scheduled workflow: when was it last due, and when is it
 * due next. All times are UTC, as GitHub evaluates them.
 *
 * Supported per field: `*`, numbers, `a-b` ranges, `a,b,c` lists and `/step`.
 * Day-of-month and day-of-week follow cron's rule: when both are restricted a
 * day matches if EITHER matches. No `L`, `W`, `#` or names — GitHub accepts
 * them, but no workflow here uses them, and the parser throws rather than
 * guessing if one ever appears.
 *
 * Pure and dependency-free: the admin page runs it in the Worker on every view.
 */

interface ParsedCron {
  minutes: number[];
  hours: number[];
  dom: Set<number>;
  months: Set<number>;
  dow: Set<number>;
  domAny: boolean;
  dowAny: boolean;
}

function field(spec: string, min: number, max: number): number[] {
  const out = new Set<number>();
  for (const part of spec.split(",")) {
    const [range, stepRaw] = part.split("/");
    const step = stepRaw ? Number(stepRaw) : 1;
    let lo: number;
    let hi: number;
    if (range === "*") {
      lo = min;
      hi = max;
    } else if (range.includes("-")) {
      [lo, hi] = range.split("-").map(Number);
    } else {
      lo = Number(range);
      hi = stepRaw ? max : lo;
    }
    if (![lo, hi, step].every(Number.isInteger) || lo < min || hi > max || lo > hi || step < 1) {
      throw new Error(`Unsupported cron field "${spec}"`);
    }
    for (let v = lo; v <= hi; v += step) out.add(v);
  }
  return [...out].sort((a, b) => a - b);
}

export function parseCron(expr: string): ParsedCron {
  const parts = expr.trim().split(/\s+/);
  if (parts.length !== 5) throw new Error(`Cron needs five fields: "${expr}"`);
  const [mi, h, dom, mon, dow] = parts;
  return {
    minutes: field(mi, 0, 59),
    hours: field(h, 0, 23),
    dom: new Set(field(dom, 1, 31)),
    months: new Set(field(mon, 1, 12)),
    // 7 is also Sunday in some crons; normalise to 0.
    dow: new Set(field(dow, 0, 7).map((d) => d % 7)),
    domAny: dom === "*",
    dowAny: dow === "*",
  };
}

function dayMatches(c: ParsedCron, d: Date): boolean {
  if (!c.months.has(d.getUTCMonth() + 1)) return false;
  const domOk = c.dom.has(d.getUTCDate());
  const dowOk = c.dow.has(d.getUTCDay());
  if (c.domAny && c.dowAny) return true;
  if (c.domAny) return dowOk;
  if (c.dowAny) return domOk;
  return domOk || dowOk;
}

const DAY = 86_400_000;
/** Far enough to cover a yearly schedule; schedules here are at most quarterly. */
const HORIZON_DAYS = 400;

/** Every firing time on one UTC day, ascending. */
function firings(c: ParsedCron, dayStart: number): number[] {
  const out: number[] = [];
  for (const h of c.hours) for (const m of c.minutes) out.push(dayStart + h * 3_600_000 + m * 60_000);
  return out;
}

/** The first time strictly after `after` at which any of the crons fires. */
export function nextRun(crons: string[], after: Date): Date | null {
  const parsed = crons.map(parseCron);
  const t = after.getTime();
  const start = Math.floor(t / DAY) * DAY;
  for (let i = 0; i <= HORIZON_DAYS; i++) {
    const dayStart = start + i * DAY;
    const day = new Date(dayStart);
    let best: number | null = null;
    for (const c of parsed) {
      if (!dayMatches(c, day)) continue;
      const hit = firings(c, dayStart).find((x) => x > t);
      if (hit != null && (best == null || hit < best)) best = hit;
    }
    if (best != null) return new Date(best);
  }
  return null;
}

/** The last time at or before `before` at which any of the crons fired. */
export function prevRun(crons: string[], before: Date): Date | null {
  const parsed = crons.map(parseCron);
  const t = before.getTime();
  const start = Math.floor(t / DAY) * DAY;
  for (let i = 0; i <= HORIZON_DAYS; i++) {
    const dayStart = start - i * DAY;
    const day = new Date(dayStart);
    let best: number | null = null;
    for (const c of parsed) {
      if (!dayMatches(c, day)) continue;
      const hits = firings(c, dayStart).filter((x) => x <= t);
      const hit = hits.at(-1);
      if (hit != null && (best == null || hit > best)) best = hit;
    }
    if (best != null) return new Date(best);
  }
  return null;
}
