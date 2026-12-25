/**
 * Sector: the website's front page on a phone. One finding leads, five more wait
 * in the grid, then which bank groups moved it, the other findings in words, and
 * what is due next.
 */
import * as WebBrowser from "expo-web-browser";
import { useRef, useState } from "react";
import { Image, Pressable, View, type ScrollView } from "react-native";

import { API_BASE, endpoints } from "../../api/client";
import type { Finding, Overview } from "../../api/types";
import { useResource } from "../../api/use-resource";
import { RangeDots } from "../../components/charts";
import { FindingLead } from "../../components/finding";
import { Dateline, Pending, Screen } from "../../components/screen";
import { Hairline, LinkRow, Section, Tap, Text, useGrow } from "../../components/ui";
import { useI18n } from "../../i18n";
import { useTheme } from "../../theme";

export default function SectorScreen() {
  const { space } = useTheme();
  const { l, t, f } = useI18n();
  const { data, error, refreshing, cachedAt, refresh } = useResource<Overview>(endpoints.overview());
  const scroll = useRef<ScrollView>(null);
  const [sel, setSel] = useState("npl");

  const front = data?.front;
  const all = front?.measures ?? [];
  const m = all.find((x) => x.id === sel) ?? all[0];
  const pick = (id: string) => { setSel(id); scroll.current?.scrollTo({ y: 0, animated: true }); };

  return (
    <Screen bar={<Brand />} scroll={scroll} refreshing={refreshing} onRefresh={refresh}>
      {!data ? <Pending error={error} onRetry={refresh} /> : (
        <>
          <Dateline cachedAt={cachedAt} error={error}>{m?.last ? t.sector.dataFor(m.freq === "M" ? f.monthLong(m.last.t) : f.period(m.last.t)) : t.noData}</Dateline>
          {m ? <FindingLead finding={m} /> : null}
          {m ? <Grid all={all} sel={m.id} onPick={pick} /> : null}
          {m && m.groups.length > 0 ? (
            <Section title={t.sector.moved} sub={t.sector.movedSub(m.metric[l], f.period(m.last?.t))}><Groups m={m} /></Section>
          ) : null}
          {m && all.length > 1 ? (
            <Section title={t.sector.others}>
              {all.filter((x) => x.id !== m.id).map((x, i) => (
                <View key={x.id}>
                  {i ? <Hairline /> : null}
                  <Tap onPress={() => pick(x.id)} style={{ paddingVertical: space.md }}>
                    <Text size={14} tone="muted">{x.label[l]}</Text>
                    <Text size={17} weight="medium" leading={1.3} style={{ marginTop: 2 }}>{x.headline[l]}</Text>
                  </Tap>
                </View>
              ))}
            </Section>
          ) : null}
          {data.ahead.length > 0 ? <Ahead rows={data.ahead} /> : null}
          <View style={{ marginTop: space.xl }}>
            <LinkRow onPress={() => void WebBrowser.openBrowserAsync(API_BASE)}>{t.site}</LinkRow>
            <Text size={13} tone="faint">{t.disclaimer}</Text>
          </View>
        </>
      )}
    </Screen>
  );
}

function Brand() {
  const { isDark, space } = useTheme();
  const { l, t, setLocale } = useI18n();
  return (
    <View style={{ flex: 1, flexDirection: "row", alignItems: "center", gap: space.sm }}>
      <Image source={isDark ? require("../../../assets/images/mark-dark.png") : require("../../../assets/images/mark.png")} style={{ width: 26, height: 26 }} aria-hidden />
      <View accessibilityRole="header" style={{ flex: 1 }}><Text size={20} weight="semibold">Carthago</Text></View>
      <Tap onPress={() => setLocale(l === "tr" ? "en" : "tr")} hint={t.switchHint} style={{ justifyContent: "center", paddingLeft: space.lg }}>
        <Text size={14} weight="medium" tone="primary">{t.switchLanguage}</Text>
      </Tap>
    </View>
  );
}

/** Six measures, two across. The selected one carries the ultramarine rule. */
function Grid({ all, sel, onPick }: { all: Finding[]; sel: string; onPick: (id: string) => void }) {
  const { colors, space } = useTheme();
  const { l, t, f } = useI18n();
  return (
    <View accessibilityLabel={t.sector.measures} style={{ marginTop: space.xl, flexDirection: "row", flexWrap: "wrap", columnGap: space.lg, borderBottomWidth: 1, borderColor: colors.border }}>
      {all.map((x) => {
        const on = x.id === sel;
        return (
          <Pressable
            key={x.id} onPress={() => onPick(x.id)} accessibilityRole="button" accessibilityState={{ selected: on }}
            style={({ pressed }) => ({ flexGrow: 1, flexBasis: "42%", opacity: pressed ? 0.55 : 1, borderTopWidth: 1, borderColor: colors.border, paddingTop: 11, paddingBottom: 13 })}
          >
            {on ? <View style={{ position: "absolute", left: 0, right: 0, top: -1, height: 3, backgroundColor: colors.primary }} /> : null}
            <Text size={14} weight="medium" tone={on ? "primary" : "muted"} numberOfLines={1}>{x.label[l]}</Text>
            <Text size={24} weight="semibold" tabular style={{ marginTop: 2 }}>{f.value(x.last?.v, x.unit, x.dp)}</Text>
            <Text size={13} tone="muted" tabular numberOfLines={1}>{`${f.change(x.chgYear, x.unit, x.chgDp)} ${t.vsYear}`}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** The API lists the sector among the groups; here it is the line they are read against. */
const SECTOR = "sector";

/** The sector first, then the groups by how far they moved in a year. */
function Groups({ m }: { m: Finding }) {
  const { colors, space } = useTheme();
  const wider = 60 * (useGrow() - 1);
  const { l, t, f } = useI18n();
  const groups = m.groups.filter((g) => g.id !== SECTOR).sort((a, b) => b.change - a.change || a.label[l].localeCompare(b.label[l]));
  const rows = [
    ...(m.last?.v != null ? [{ id: SECTOR, label: t.sector.sectorLine, now: m.last.v, prior: m.year?.v ?? null, change: m.chgYear }] : []),
    ...groups.map((g) => ({ ...g, label: g.label[l] })),
  ];
  const v = rows.flatMap((r) => (r.prior == null ? [r.now] : [r.now, r.prior]));
  const lo = Math.min(...v), hi = Math.max(...v);
  const dot = (open: boolean) => <View style={{ width: 11, height: 11, borderRadius: 6, borderWidth: 2, borderColor: colors.data, backgroundColor: open ? "transparent" : colors.data }} />;
  return (
    <View>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 6, paddingVertical: space.xs }}>
        {dot(true)}<Text size={13} tone="muted" style={{ marginRight: space.md }}>{t.sector.before}</Text>
        {dot(false)}<Text size={13} tone="muted">{t.sector.now}</Text>
      </View>
      {rows.map((r, i) => (
        <View key={r.id}>
          {i ? <Hairline /> : null}
          <View style={{ minHeight: 54, flexDirection: "row", alignItems: "center", gap: space.md }}>
            <Text size={14} weight={r.id === SECTOR ? "semibold" : "regular"} leading={1.25} style={{ width: 96 + wider }}>{r.label}</Text>
            <RangeDots prior={r.prior} now={r.now} lo={lo} hi={hi} lead={r.id === SECTOR} />
            <View style={{ width: 86 + wider, alignItems: "flex-end" }}>
              <Text weight="semibold" tabular numberOfLines={1} leading={1.25}>{f.value(r.now, m.unit, m.dp)}</Text>
              <Text size={13} tone="muted" tabular numberOfLines={1} leading={1.25}>{f.change(r.change, m.unit, m.chgDp)}</Text>
            </View>
          </View>
        </View>
      ))}
      <Text size={13} tone="faint" style={{ marginTop: space.sm }}>{t.sector.movedNote}</Text>
    </View>
  );
}

function Ahead({ rows }: { rows: Overview["ahead"] }) {
  const g = useGrow();
  const { space } = useTheme();
  const { t, f } = useI18n();
  const due = rows.filter((r) => t.ahead[r.kind]).sort((a, b) => a.date.localeCompare(b.date));
  return (
    <Section title={t.sector.ahead}>
      {due.map((r, i) => (
        <View key={`${r.kind}${r.date}`}>
          {i ? <Hairline /> : null}
          <View style={{ minHeight: 46, flexDirection: "row", alignItems: "center", gap: space.md, paddingVertical: space.sm }}>
            <Text size={14} weight="semibold" tabular style={{ width: 104 * g }}>{f.due(r.when)}</Text>
            <Text size={15} leading={1.3} style={{ flex: 1 }}>{t.ahead[r.kind]}{r.record ? <Text size={14} tone="muted">{`, ${f.record(r.record)}`}</Text> : null}</Text>
          </View>
        </View>
      ))}
      {due.some((r) => r.when.includes("~")) ? <Text size={13} tone="faint" style={{ marginTop: space.xs }}>{t.sector.aheadNote}</Text> : null}
    </Section>
  );
}
