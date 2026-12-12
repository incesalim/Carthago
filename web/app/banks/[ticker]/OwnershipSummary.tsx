/**
 * OwnershipSummary — KAP ownership for /banks/[ticker]: the disclosed
 * shareholder grid as bars next to a subsidiaries chip card.
 *
 * The grid is read through disclosedShareholders(): the "Toplam" line is
 * dropped, named holders are ranked by disclosed share (a missing ratio is
 * shown as "—" and sorts last, never as 0), and the "Diğer" catch-all comes
 * last under a label that does not call it free float. KAP's grid is not
 * strictly "≥ 5%": listed banks also name index funds below it, and the
 * non-listed form names every holder, so the heading says "disclosed".
 */
import { useText } from "@/i18n/use-text";
import { formatDateLabel, formatNumberLabel } from "@/i18n/format";
import {
  disclosedShareholders,
  holderShortName,
  isResidualHolder,
  titleCaseTr,
  type KapOwnershipRow,
} from "@/app/lib/kap";
import { Card } from "@/app/components/ui/card";

const PCT = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

/** Disclosed share: null is "—"; a positive share too small for one decimal
 *  reads "<0.1%", so a filed 1e-8 is not shown as a zero holding. */
export function fmtSharePct(v: number | null | undefined): string {
  if (v == null) return "—";
  if (v > 0 && v < 0.05) return "<0.1%";
  return `${PCT.format(v)}%`;
}

/** Associates (İştirak) are excluded from the subsidiary chips — core
 *  holdings, not minority sector-consortium stakes. */
const isAssociate = (rel: string | null): boolean =>
  (rel ?? "").toLocaleUpperCase("tr-TR").includes("İŞTİRAK");

export default function OwnershipSummary({ rows }: { rows: KapOwnershipRow[] }) {
  const tx = useText();
  if (rows.length === 0) return null;

  const { named, residual, total } = disclosedShareholders(rows);
  const grid = [...named, ...residual];
  const gridFiled = grid.length > 0 || total != null;
  const asOf = [...grid, ...(total ? [total] : [])]
    .map((r) => r.as_of)
    .filter((d): d is string => !!d)
    .sort()
    .at(-1);

  const subsAll = rows.filter((r) => r.item === "subsidiary");
  const subsCore = subsAll.filter((r) => !isAssociate(r.relation));
  const subRows = subsCore.length > 0 ? subsCore : subsAll;
  const subNames = Array.from(
    new Set(subRows.map((r) => holderShortName(r.holder)).filter(Boolean)),
  );

  if (!gridFiled && subNames.length === 0) return null;

  const pct = (v: number | null | undefined) => formatNumberLabel(fmtSharePct(v), tx.locale);

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {gridFiled && (
        <Card className="p-5">
          <div className="mb-4">
            <div className="text-sm font-bold text-foreground">{tx("Disclosed shareholders")}</div>
            <div className="text-xs text-muted-foreground">
              {asOf
                ? tx("KAP company profile · filed {0}", {0: formatDateLabel(asOf, tx.locale)})
                : tx("KAP company profile")}
            </div>
          </div>
          {grid.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              {tx("The filing gives only the total; no shareholder is named.")}
            </p>
          ) : (
            <div className="space-y-3">
              {grid.map((r) => {
                const other = isResidualHolder(r.holder);
                const w = Math.min(Math.max(r.ratio_pct ?? 0, 0), 100);
                return (
                  <div key={r.seq} className="text-xs">
                    <div className="flex items-baseline justify-between gap-3">
                      <span
                        className={`min-w-0 break-words font-medium ${other ? "text-muted-foreground" : "text-foreground"}`}
                        title={r.holder ?? undefined}
                      >
                        {other ? tx("Other shareholders, not named") : titleCaseTr(r.holder ?? "")}
                      </span>
                      <span className="shrink-0 font-semibold tabular-nums text-foreground">
                        {pct(r.ratio_pct)}
                      </span>
                    </div>
                    <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-muted">
                      {r.ratio_pct != null && (
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${w}%`,
                            backgroundColor: other ? "var(--chart-2)" : "var(--primary)",
                          }}
                        />
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          {residual.length > 0 && (
            <p className="mt-4 text-[12px] leading-relaxed text-muted-foreground">
              {tx("“Other” is the capital no named shareholder holds. It is not a measure of free float.")}
            </p>
          )}
        </Card>
      )}

      {subNames.length > 0 && (
        <Card className="p-5">
          <div className="mb-4">
            <div className="text-sm font-bold text-foreground">{tx("Subsidiaries and investments")}</div>
            <div className="text-xs text-muted-foreground">{tx("KAP Genel Bilgi Formu · §7")}</div>
          </div>
          <div className="flex flex-wrap gap-2">
            {subNames.map((n) => (
              <span
                key={n}
                className="rounded-full border border-border bg-muted px-3 py-1 text-xs font-medium text-foreground"
              >
                {n}
              </span>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
