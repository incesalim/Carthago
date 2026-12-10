/**
 * "Data as of" for a sector chapter: resolve the reader's month against the
 * months we hold, then set it for the request so every read is cut there
 * (lib/request-as-of.ts). Call it FIRST, before the page fetches anything.
 */
import { BANK_TYPES, ratioNpl } from "./metrics";
import { availableMonths, parseAsOf } from "./as-of";
import { setRequestAsOf } from "./request-as-of";

export interface AsOfView {
  /** The month shown. */
  month: string;
  /** The newest month with data. */
  latest: string;
  /** Every month a reader can choose, oldest first. */
  months: string[];
}

export async function readAsOf(searchParams: Promise<{ asof?: string | string[] }> | undefined): Promise<AsOfView | null> {
  // The month list comes from Table 15 (the overview's calendar), read before
  // the cut is set so the list itself is never cut.
  const [params, npl] = await Promise.all([searchParams ?? Promise.resolve({} as { asof?: string }), ratioNpl([BANK_TYPES.SECTOR])]);
  const months = availableMonths(npl);
  const latest = months.at(-1);
  if (!latest) return null;
  const requested = parseAsOf(params.asof);
  const month = requested && months.includes(requested) ? requested : latest;
  setRequestAsOf(month === latest ? null : month);
  return { month, latest, months };
}
