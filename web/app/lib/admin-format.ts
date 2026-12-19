/**
 * Turkey-time formatting for the admin pages. The operator reads clock times in
 * Turkey (UTC+3, no daylight saving since 2016); GitHub and Cloudflare report
 * UTC. Everything shown on /admin goes through here so the two never mix.
 */
const TR_OFFSET_MS = 3 * 3_600_000;
const WD = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MO = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function tr(d: Date) {
  const t = new Date(d.getTime() + TR_OFFSET_MS);
  return {
    y: t.getUTCFullYear(),
    m: t.getUTCMonth(),
    d: t.getUTCDate(),
    wd: t.getUTCDay(),
    hm: `${String(t.getUTCHours()).padStart(2, "0")}:${String(t.getUTCMinutes()).padStart(2, "0")}`,
    day: Math.floor((d.getTime() + TR_OFFSET_MS) / 86_400_000),
  };
}

/** "today, 22:36" · "yesterday, 13:54" · "18 Dec, 22:58" · "2 Dec 2025, 03:45". */
export function trWhen(iso: string | null | undefined, now = new Date()): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const a = tr(d);
  const n = tr(now);
  if (a.day === n.day) return `today, ${a.hm}`;
  if (a.day === n.day - 1) return `yesterday, ${a.hm}`;
  const year = a.y === n.y ? "" : ` ${a.y}`;
  return `${a.d} ${MO[a.m]}${year}, ${a.hm}`;
}

/** Forward-looking: "Sun 20 Dec, 09:00" (weekday helps with near dates). */
export function trDue(iso: string | null | undefined, now = new Date()): string {
  if (!iso) return "—";
  const d = new Date(iso);
  const a = tr(d);
  const n = tr(now);
  if (a.day === n.day) return `today, ${a.hm}`;
  if (a.day === n.day + 1) return `tomorrow, ${a.hm}`;
  const year = a.y === n.y ? "" : ` ${a.y}`;
  return `${WD[a.wd]} ${a.d} ${MO[a.m]}${year}, ${a.hm}`;
}

/** Date only: "25 Oct" / "25 Oct 2025". */
export function trDate(iso: string | null | undefined, now = new Date()): string {
  if (!iso) return "—";
  const a = tr(new Date(iso));
  const n = tr(now);
  return a.y === n.y ? `${a.d} ${MO[a.m]}` : `${a.d} ${MO[a.m]} ${a.y}`;
}

/** "Sat 19 Dec" for a plain YYYY-MM-DD (no time zone shift: it is a date). */
export function plainDate(ymd: string, withWeekday = true): string {
  const d = new Date(`${ymd}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return ymd;
  return `${withWeekday ? `${WD[d.getUTCDay()]} ` : ""}${d.getUTCDate()} ${MO[d.getUTCMonth()]}`;
}

/** "4 h 28 m" / "19 h" / "2 d". */
export function hoursLabel(h: number): string {
  if (h >= 48) return `${Math.round(h / 24)} d`;
  const whole = Math.floor(h);
  const m = Math.round((h - whole) * 60);
  if (whole === 0) return `${m} m`;
  return m === 0 ? `${whole} h` : `${whole} h ${m} m`;
}

/** 182,340 → "182k", 1,234,567 → "1.2M". */
export function compact(n: number): string {
  if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(n >= 10_000_000_000 ? 0 : 1)}B`;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1)}M`;
  if (n >= 10_000) return `${Math.round(n / 1000)}k`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(Math.round(n));
}
