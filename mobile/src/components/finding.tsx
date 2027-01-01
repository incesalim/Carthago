/**
 * The lead: one measure told the way the website's front page tells it. A
 * computed headline, the figure, its two changes and the chart behind them.
 * Every sentence and number is the server's. Measures are switched from the list
 * below, which returns the reader to the top, so the block takes its own height.
 */
import { useState } from "react";
import { View } from "react-native";

import type { Finding, WirePoint } from "../api/types";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";
import { TimeChart } from "./charts";
import { BigFigure, Segmented, Text } from "./ui";

const PER_YEAR = { M: 12, W: 52, Q: 4 } as const;
export type Years = "2" | "3" | "5";

/** The last `years` years, and the point they start from. */
export const lastYears = (s: WirePoint[], freq: Finding["freq"], years: Years) => s.slice(-(PER_YEAR[freq] * Number(years) + 1));

/** "row 1" stays on one line: a number alone on the last one reads as a stray. */
const unbroken = (s: string) => s.replace(/ (\d{1,3})$/, "\u00a0$1");

export function FindingLead({ finding: m }: { finding: Finding }) {
  const { space, type } = useTheme();
  const { l, t, f } = useI18n();
  const [years, setYears] = useState<Years>("3");
  const pts = lastYears(m.series, m.freq, years);
  const ref = m.ref ? new Map(m.ref.series.map((p) => [p.t, p.v])) : null;
  return (
    <View>
      <Text size={type.headline} weight="semibold" style={{ marginTop: space.xs }}>{m.headline[l]}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "flex-end", columnGap: space.lg, marginTop: space.md }}>
        <BigFigure>{f.value(m.last?.v, m.unit, m.dp)}</BigFigure>
        <View style={{ paddingBottom: 5, flexShrink: 1 }}>
          <Change v={f.change(m.chgPrev, m.unit, m.chgDp)} what={t.vsPrev[m.freq]} />
          <Change v={f.change(m.chgYear, m.unit, m.chgDp)} what={t.vsYear} />
        </View>
      </View>
      <Text size={14} tone="muted" style={{ marginTop: space.sm }}>{m.note[l]}</Text>
      <View style={{ marginTop: space.md }}>
        <TimeChart
          points={pts}
          other={ref ? pts.map((p) => ref.get(p.t) ?? null) : undefined} otherLabel={m.ref?.label[l]}
          run={m.run ? { from: m.run.from, text: t.runText(m.run.n, t.run[m.freq], m.run.dir > 0) } : null}
          yearAgo={m.year?.t}
          value={(v) => f.value(v, m.unit, m.dp)} tick={(v, dp) => f.tick(v, m.unit, dp)}
          label={`${m.metric[l]}. ${m.headline[l]}. ${t.chartHint}`}
        />
      </View>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: space.md, marginTop: space.sm, minHeight: 36 }}>
        <Segmented label={t.range} value={years} onChange={setYears} options={(["2", "3", "5"] as Years[]).map((k) => ({ key: k, label: t.years(Number(k)) }))} />
        <Text size={type.caption} tone="faint" style={{ flexShrink: 1, textAlign: "right" }}>{unbroken(m.source[l])}</Text>
      </View>
    </View>
  );
}

function Change({ v, what }: { v: string; what: string }) {
  return <Text size={14} tone="muted" tabular numberOfLines={1}><Text size={14} weight="semibold">{v}</Text>{` ${what}`}</Text>;
}
