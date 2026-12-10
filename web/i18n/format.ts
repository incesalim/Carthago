import { intlLocale } from "./config";

/**
 * Swap English digit separators for Turkish ones in a bare number:
 * "1,234.5" → "1.234,5". Only the separators change; every digit, the sign
 * and the precision stay exactly as computed.
 */
function trDigits(num: string): string {
  if (!/^\d{1,3}(?:,\d{3})*(?:\.\d+)?$|^\d+(?:\.\d+)?$/.test(num)) return num;
  return num.replace(/[.,]/g, (c) => (c === "," ? "." : ","));
}

/**
 * Localize a STANDALONE figure label (the whole string is one figure), so a
 * Turkish page never shows "16.7%" beside "%34,6". Prose is never touched:
 * the pattern is anchored to the full string.
 *   "34.6%" → "%34,6" · "−2.1%" → "−%2,1" · "1,234.5" → "1.234,5" · "8.9×" → "8,9×"
 */
export function formatNumberLabel(value: string, locale: string): string {
  if (locale !== "tr") return value;
  const m = /^([+−-]?)([₺$]?)([+−-]?)(\d[\d.,]*)(%|×)?$/.exec(value);
  if (!m) return value;
  const [, sign1, cur, sign2, num, suffix] = m;
  const digits = trDigits(num);
  if (digits === num && !suffix && !/[.,]/.test(num)) return value; // plain integer: unchanged
  if (suffix === "%") return `${sign1}${sign2}%${digits}`;
  return `${sign1}${cur}${sign2}${digits}${suffix ?? ""}`;
}

/** Localize a standalone display unit; the number keeps its digits, with Turkish separators. */
export function formatUnitLabel(value: string, locale: string): string {
  if (locale !== "tr") return value;
  const match = /^([+−-]?[₺$]?[+−-]?)([\d.,]+)\s*(trn|tn|bn|mn|pp|pt)(\/yr\.?)?$/.exec(value);
  if (!match) return formatNumberLabel(value, locale);
  const units: Record<string, string> = { trn: "trilyon", tn: "trilyon", bn: "milyar", mn: "milyon", pp: "yüzde puan", pt: "puan" };
  return `${match[1]}${trDigits(match[2])} ${units[match[3]]}${match[4] ? "/yıl" : ""}`;
}

/** Format dates for display without changing the ISO keys used by queries/charts. */
export function formatDateLabel(value: string, locale: string): string {
  const iso = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(value);
  if (iso) {
    const year = Number(iso[1]), month = Number(iso[2]), day = Number(iso[3] ?? 1);
    const date = new Date(Date.UTC(year, month - 1, day));
    if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return value;
    return new Intl.DateTimeFormat(intlLocale(locale), {
      year: "numeric", month: "short", ...(iso[3] ? {day: "numeric" as const} : {}), timeZone: "UTC",
    }).format(date);
  }
  if (locale !== "tr") return value;
  if (value.includes(" → ")) return value.split(" → ").map((part) => formatDateLabel(part, locale)).join(" → ");
  const quarter = /^(\d{4})-?Q([1-4])$/.exec(value);
  if (quarter) return `${quarter[1]} ${quarter[2]}.Ç`;
  const quarterFirst = /^Q([1-4]) (\d{4})$/.exec(value);
  if (quarterFirst) return `${quarterFirst[2]} ${quarterFirst[1]}.Ç`;
  const months: Record<string, string> = {
    Jan: "Oca", Feb: "Şub", Mar: "Mar", Apr: "Nis", May: "May", Jun: "Haz",
    Jul: "Tem", Aug: "Ağu", Sep: "Eyl", Oct: "Eki", Nov: "Kas", Dec: "Ara",
    January: "Ocak", February: "Şubat", March: "Mart", April: "Nisan", June: "Haziran",
    July: "Temmuz", August: "Ağustos", September: "Eylül", October: "Ekim", November: "Kasım", December: "Aralık",
  };
  const monthName = (s: string) => months[s[0].toUpperCase() + s.slice(1).toLowerCase()];
  const dayRange = /^([A-Za-z]+) (\d{1,2})–(\d{1,2})$/.exec(value);
  if (dayRange && monthName(dayRange[1])) return `${dayRange[2]}–${dayRange[3]} ${monthName(dayRange[1])}`;
  const monthRange = /^([A-Za-z]+ \d{1,2}) – ([A-Za-z]+ \d{1,2})$/.exec(value);
  if (monthRange) return `${formatDateLabel(monthRange[1], locale)} – ${formatDateLabel(monthRange[2], locale)}`;
  const monthDay = /^([A-Za-z]+) (\d{1,2})(?:,? (\d{4}))?$/.exec(value);
  if (monthDay && monthName(monthDay[1])) return [monthDay[2], monthName(monthDay[1]), monthDay[3]].filter(Boolean).join(" ");
  const written = /^(?:(\d{1,2}) )?([A-Za-z]+)(?: (\d{4}))?$/.exec(value);
  if (!written || !monthName(written[2])) return value;
  return [written[1], monthName(written[2]), written[3]].filter(Boolean).join(" ");
}
