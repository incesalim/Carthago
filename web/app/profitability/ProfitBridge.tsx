"use client";

/**
 * The month's P&L, de-cumulated from the year-to-date statement.
 *
 * Every ratio /profitability prints (ROE, ROA, NIM, OPEX) is a YTD figure
 * annualized, so it cannot show what a single month did. This waterfall can:
 * in May 2026 net interest income rose ₺98bn year-on-year and the profit STILL
 * FELL — costs and trading took it.
 *
 * The bars are Recharts *range* bars (`dataKey` returning `[lo, hi]`). The final
 * column is the REPORTED net-profit line, not the sum — and the page only draws
 * this chart when the two reconcile (see lib/profitability.ts).
 */
import { useText } from "@/i18n/use-text";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartCard } from "@/app/components/ui/chart-card";
import { ChartData } from "@/app/components/ui/chart-csv";
import { useChartTheme, tooltipStyles } from "@/app/lib/chart-theme";
import { nf } from "@/app/lib/chart-format";
import type { Bridge } from "@/app/lib/profitability";

export default function ProfitBridge({
  bridge,
  prior,
  title,
  description,
  source,
  height = 300,
}: {
  bridge: Bridge;
  /** The same month a year earlier — drives the y/y line under each label. */
  prior?: Bridge | null;
  title?: React.ReactNode;
  description?: React.ReactNode;
  source?: React.ReactNode;
  height?: number;
}) {
  const tx = useText();
  const t = useChartTheme();
  const tt = tooltipStyles(t);

  const steps: { key: keyof Bridge; name: string }[] = [
    { key: "nii", name: "Net interest income" },
    { key: "prov", name: "− Provisions" },
    { key: "fees", name: "+ Fees & other" },
    { key: "opex", name: "− Operating costs" },
    { key: "other", name: "± Trading / FX" },
    { key: "tax", name: "− Tax" },
  ];

  let run = 0;
  const data = steps.map((s) => {
    const v = bridge[s.key] as number;
    const from = run;
    run += v;
    const yoy = prior ? v - (prior[s.key] as number) : null;
    return {
      name: tx(s.name),
      range: [Math.min(from, run), Math.max(from, run)] as [number, number],
      value: v,
      yoy,
      kind: v >= 0 ? "up" : "down",
    };
  });
  data.push({
    name: tx("= Net profit"),
    range: [0, bridge.net] as [number, number],
    value: bridge.net,
    yoy: prior ? bridge.net - prior.net : null,
    kind: "total",
  });

  const fill = (k: string) =>
    k === "total" ? t.hero : k === "up" ? "var(--positive)" : "var(--negative)";

  return (
    <ChartCard plain title={tx(title)} description={tx(description)} source={tx(source)}>
      <ChartData table={{ columns: ["Income statement item", "Amount (TL trn)", "Annual change (TL trn)"], rows: data.map(point => [point.name, point.value, point.yoy]) }} />
      <div style={{ height: Math.max(height, 380) }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 8, right: 70, left: 0, bottom: 8 }}
            barSize={24}
          >
            <CartesianGrid horizontal={false} stroke={t.grid} />
            <XAxis
              type="number"
              tick={{ fontSize: 14, fill: t.axis }}
              tickFormatter={(value: number) => nf(value, 2)}
              axisLine={false}
              tickLine={false}
              tickCount={4}
            />
            <YAxis
              type="category"
              dataKey="name"
              tick={{ fontSize: 14, fill: t.axis }}
              axisLine={false}
              tickLine={false}
              width={130}
              interval={0}
            />
            <ReferenceLine x={0} stroke={t.reference} strokeDasharray="3 3" />
            <Tooltip cursor={{ fill: t.cursor }} contentStyle={tt.contentStyle} labelStyle={tt.labelStyle}
              formatter={(_value, _name, item) => [nf(Number(item.payload.value), 3), tx("Amount (TL trn)")]} />
            <Bar dataKey="range" isAnimationActive={false} radius={[2, 2, 0, 0]}>
              {data.map((d) => (
                <Cell key={d.name} fill={fill(d.kind)} fillOpacity={d.kind === "total" ? 0.9 : 0.75} />
              ))}
              <LabelList
                dataKey="value"
                position="right"
                formatter={(v) => {
                  const n = Number(v);
                  return Number.isFinite(n)
                    ? `${n >= 0 ? "+" : "−"}${nf(Math.abs(n), 3)}`
                    : "";
                }}
                style={{
                  fill: "var(--foreground)",
                  fontSize: 14,
                  fontWeight: 600,
                  fontFamily: "var(--font-familjen), sans-serif",
                  fontVariantNumeric: "lining-nums tabular-nums",
                }}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  );
}
