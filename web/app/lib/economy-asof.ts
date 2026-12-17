/**
 * "Data as of" for the economy section. The sector chapters take their month
 * calendar from BDDK Table 15; the economy's is the consumer price index, the
 * monthly series every other figure here is read against. Resolve the
 * reader's month against it, then set it for the request so every later read
 * is cut there (lib/request-as-of.ts). Call it FIRST, before the page fetches
 * anything else.
 */
import { evdsSeries } from "./metrics";
import { parseAsOf } from "./as-of";
import { setRequestAsOf } from "./request-as-of";
import type { AsOfView } from "./as-of-server";

export async function readEconomyAsOf(searchParams: Promise<Record<string, string | string[] | undefined>> | undefined): Promise<AsOfView | null> {
  setRequestAsOf(null);
  const [params, cpi] = await Promise.all([searchParams ?? Promise.resolve({} as Record<string, string | string[] | undefined>), evdsSeries("TP.TUKFIY2025.GENEL", 9)]);
  const months = [...new Set(cpi.map((r) => r.period_date.slice(0, 7)))].sort();
  const latest = months.at(-1);
  if (!latest) return null;
  const requested = parseAsOf(params.asof);
  const month = requested && months.includes(requested) ? requested : latest;
  setRequestAsOf(month === latest ? null : month);
  return { month, latest, months };
}
