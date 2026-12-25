/**
 * Participation banks on /digital: TKBB (Participation Banks Association of
 * Türkiye) statistics scraped from the Veri Peteği dashboards into
 * `tkbb_digital_stats` (quarterly) and `tkbb_acquisition_stats` (monthly,
 * accumulated from a rolling 12-month window). See
 * scripts/update_tkbb_digital.py and update_tkbb_acquisition.py.
 *
 * TKBB values are stored raw (people, transactions, lira); this module returns
 * millions, the unit lib/digital.ts uses for TBB. Transaction values are not read:
 * the source jumps (corporate transfers up 87% in one quarter in 2026-06, and
 * parts that exceed the total by 1-2% in 2022-12 to 2023-06).
 *
 * Caveat carried into every comparison: a customer of both a deposit bank and
 * a participation bank is counted by both associations, and each applies its
 * own "active" definition. The shares show direction, not an exact census.
 */
import { cachedAll } from "./db";
import type { Pt } from "./findings";
import { toMonthly, type MonthlyCounts } from "./digital-math";

const SPECS = {
  active: ["active_customers", "total", "total", 1e-6],
  mobileOnly: ["active_customers_mix", "channel_mix", "mobile_only", 1e-6],
  both: ["active_customers_mix", "channel_mix", "both", 1e-6],
  internetOnly: ["active_customers_mix", "channel_mix", "internet_only", 1e-6],
  transferN: ["txn_count_category", "category", "finansal_islemler_para_transferleri", 1e-6],
} as const;
export type TkbbSeries = keyof typeof SPECS;

export interface Province { slug: string; name: string; now: number; year: number | null }
export interface TkbbBook {
  quarterly: Record<TkbbSeries, Pt[]>;
  /** Active customers by province at the latest quarter (people), largest first, "abroad" left out. */
  provinces: Province[];
  monthly: MonthlyCounts;
}

export async function tkbbBook(): Promise<TkbbBook> {
  const entries = Object.entries(SPECS) as [TkbbSeries, (typeof SPECS)[TkbbSeries]][];
  const [rows, prov, acq] = await Promise.all([
    cachedAll<{ period: string; metric: string; dim: string; value: number | null }>(
      `SELECT period, metric, dim_slug AS dim, value FROM tkbb_digital_stats
        WHERE ${entries.map(() => "(metric=? AND breakdown=? AND dim_slug=?)").join(" OR ")} ORDER BY period`,
      entries.flatMap(([, [metric, breakdown, dim]]) => [metric, breakdown, dim]),
    ),
    // The latest five quarters: the current one and the same quarter a year earlier.
    cachedAll<{ period: string; slug: string; name: string; value: number | null }>(
      `SELECT period, dim_slug AS slug, dim_tr AS name, value FROM tkbb_digital_stats
        WHERE metric='active_customers_province' AND breakdown='province'
          AND period IN (SELECT DISTINCT period FROM tkbb_digital_stats WHERE metric='active_customers' AND breakdown='total' ORDER BY period DESC LIMIT 5)`,
    ),
    cachedAll<{ period: string; key: string; value: number | null }>(
      `SELECT period, series AS key, value FROM tkbb_acquisition_stats WHERE measure='customers' ORDER BY period`,
    ),
  ]);
  const quarterly = Object.fromEntries(entries.map(([code, [metric, , dim, scale]]) => [code,
    rows.filter((r) => r.metric === metric && r.dim === dim).map((r) => ({ period: r.period, value: r.value == null ? null : r.value * scale }))])) as Record<TkbbSeries, Pt[]>;
  const latest = prov.reduce((m, r) => (r.period > m ? r.period : m), "");
  const yearAgo = `${Number(latest.slice(0, 4)) - 1}${latest.slice(4)}`;
  const before = new Map(prov.filter((r) => r.period === yearAgo).map((r) => [r.slug, r.value]));
  const provinces = prov
    .filter((r) => r.period === latest && r.value != null && r.slug !== "yabanci_ulkeler")
    .map((r) => ({ slug: r.slug, name: r.name.replace(/\s*\(.*\)$/, ""), now: r.value as number, year: before.get(r.slug) ?? null }))
    .sort((a, b) => b.now - a.now || a.name.localeCompare(b.name, "tr"));
  return { quarterly, provinces, monthly: toMonthly(acq) };
}
