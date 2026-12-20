import type { SectorKey } from "../../lib/sector-pages";
import type { SectorSignal, SignalFact, SignalState, SignalText } from "../../lib/sector-signals/types";
import { nf } from "../../lib/chart-format";
import { periodKey } from "../../lib/sector-signals/history";

export type SignalFilters = { sector: SectorKey | "all"; state: SignalState | "all"; query: string };
export const localText = (text: SignalText, locale: string) => locale === "tr" ? text.tr : text.en;

export function formatSignalFact(fact: SignalFact, locale: string) {
  if (fact.value == null) return "—";
  const tr = locale === "tr";
  // Keep small reconciliation amounts readable without turning them into zero.
  const unit = fact.unit === "TRYtrn" && Math.abs(fact.value) < 1 ? "TRYbn" : fact.unit;
  const amount = fact.unit === "TRYtrn" && unit === "TRYbn" ? fact.value * 1000 : fact.value;
  const magnitude = Math.abs(amount);
  const decimals = ["weeks", "months", "count"].includes(unit) ? 0
    : magnitude > 0 && magnitude < 0.1 ? Math.min(12, 1 - Math.floor(Math.log10(magnitude))) : 1;
  const value = nf(amount, decimals, tr ? "tr-TR" : "en-US");
  const units = { percent: "%", pp: tr ? "yüzde puan" : "pp", TRYbn: tr ? "milyar TL" : "bn TRY", TRYtrn: tr ? "trilyon TL" : "trn TRY", USDmn: tr ? "milyon USD" : "mn USD", ratio: "×", weeks: tr ? "hafta" : "weeks", months: tr ? "ay" : "months", count: "" };
  return unit === "percent" ? tr ? `%${value}` : `${value}%` : `${value} ${units[unit]}`.trim();
}

export function filterSignals(signals: SectorSignal[], filters: SignalFilters, locale: string) {
  const query = filters.query.trim().toLocaleLowerCase(locale);
  return signals.filter(signal =>
    (filters.sector === "all" || signal.sector === filters.sector) &&
    (filters.state === "all" || signal.state === filters.state) &&
    (!query || [signal.title, signal.summary, signal.criterion].some(text =>
      localText(text, locale).toLocaleLowerCase(locale).includes(query))),
  );
}

/** Day number of a period's END (a month counts on its last day, a quarter on its
 *  last month's last day) — periodKey spells every month "-31", so clamp it. */
function dayIndex(raw: string | null | undefined): number | null {
  const key = periodKey(raw);
  if (!key) return null;
  const [y, m, d] = key.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return Date.UTC(y, m - 1, Math.min(d, last)) / 86_400_000;
}

/** "New" for a weekly or daily signal: it started within this many days of its
 *  latest observation, i.e. in the last month. */
export const NEW_WINDOW_DAYS = 31;

export type SignalAge = "new" | "persisting" | "unknown";

/**
 * Is a triggered signal new this month or has it been running for months?
 * Read from its replayed history (history.ts), on the signal's own clock:
 * a monthly or quarterly signal is new only when it started at its latest print;
 * a weekly or daily one when it started within NEW_WINDOW_DAYS of its latest
 * observation. "unknown" when there is no earlier reading to compare with — the
 * replay ran out of data while the condition still held, so a "new" start could
 * just be where the data begins. null for signals that are not triggered.
 */
export function signalAge(signal: SectorSignal): SignalAge | null {
  if (signal.state !== "active") return null;
  const h = signal.history;
  if (!h?.since || !signal.asOf) return "unknown";
  let fresh: boolean;
  if (signal.cadence === "monthly" || signal.cadence === "quarterly") {
    fresh = periodKey(h.since) === periodKey(signal.asOf);
  } else {
    const now = dayIndex(signal.asOf), start = dayIndex(h.since);
    if (now == null || start == null) return "unknown";
    fresh = now - start < NEW_WINDOW_DAYS;
  }
  if (!fresh) return "persisting";
  return h.complete ? "new" : "unknown";
}

/** Triggered signals split into new and running, each most-recent start first.
 *  Ties keep the snapshot's order (topic order, then the topic's own order). */
export function groupByAge(signals: SectorSignal[]) {
  const start = (s: SectorSignal) => periodKey(s.history?.since) ?? "";
  const byStart = (list: SectorSignal[]) => list
    .map((signal, index) => ({ signal, index }))
    .sort((a, b) => start(b.signal).localeCompare(start(a.signal)) || a.index - b.index)
    .map(x => x.signal);
  return {
    fresh: byStart(signals.filter(s => signalAge(s) === "new")),
    running: byStart(signals.filter(s => signalAge(s) !== "new")),
  };
}
