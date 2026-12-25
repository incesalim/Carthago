/**
 * How new customers arrive: TBB's monthly **Uzaktan ve Şubeden Müşteri Edinim
 * İstatistikleri** (`tbb_acquisition_stats`, populated by
 * scripts/update_tbb_acquisition.py). A separate publication from the
 * quarterly digital report: people who became customers, by how the
 * relationship was finalised.
 *
 * "Remote" is a video call with a representative or an ID check by courier.
 * Bulk onboarding (payroll and institution agreements) is its own channel, as
 * TBB reports it: it does not rest on a person applying, and one large agreement
 * moves it by hundreds of thousands of people. Until 2026-12-25 this page counted
 * bulk as remote, which turned a 3-point rise in the remote share over the
 * year to November 2026 into a 4-point fall. `remote_application` is intake,
 * not a customer, and is never part of a share.
 */
import { cachedAll } from "./db";
import { repeatsMonth, toMonthly, type MonthlyCounts } from "./digital-math";

export const REMOTE_METHODS = ["remote_rep", "remote_courier"] as const;
export type AcquisitionEntity = "individual" | "merchant" | "legal";
export type AcquisitionBook = Record<AcquisitionEntity, MonthlyCounts>;

/**
 * TBB's workbook carries April 2023's figures on the April 2022 line, and has
 * since its April 2023 edition. The editions from April 2022 to March 2023 all
 * give the figures below, so the page uses them for as long as the copy stands;
 * a corrected line at the source takes over without a code change.
 * https://www.tbb.org.tr/istatistiki-raporlar/2022-nisan-uzaktan-ve-subeden-musteri-edinimi-istatistikleri
 */
export const COPIED_MONTH = {
  month: "2022-04",
  of: "2023-04",
  published: { remote_application: 1409652, remote_rep: 331771, bulk: 118889, remote_courier: 160849, branch: 735912 },
} as const;

export async function acquisitionBook(): Promise<AcquisitionBook> {
  const rows = await cachedAll<{ period: string; entity: AcquisitionEntity; key: string; value: number | null }>(
    `SELECT period, entity_type AS entity, method AS key, value FROM tbb_acquisition_stats ORDER BY period`,
  );
  const of = (entity: AcquisitionEntity) => toMonthly(rows.filter((r) => r.entity === entity));
  const individual = of("individual");
  if (repeatsMonth(individual, COPIED_MONTH.month, COPIED_MONTH.of)) {
    individual.set(COPIED_MONTH.month, { ...COPIED_MONTH.published });
  }
  return { individual, merchant: of("merchant"), legal: of("legal") };
}
