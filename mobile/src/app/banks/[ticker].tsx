/**
 * One bank: the measure on which it stands out, told and charted against its own
 * licence class, then every measure as a strip among those peers. Below, what no
 * peer table can say: loan stages, free provisions, network, disclosures.
 */
import * as WebBrowser from "expo-web-browser";
import { useLocalSearchParams } from "expo-router";
import { useRef, useState, type ReactNode } from "react";
import { Pressable, View, type ScrollView } from "react-native";

import { endpoints } from "../../api/client";
import type { BankDetail, BankPeers, PeerMetric } from "../../api/types";
import { useResource } from "../../api/use-resource";
import { PeerStrip, StackBar, TimeChart } from "../../components/charts";
import { BackBar, Dateline, Pending, Screen } from "../../components/screen";
import { BankMark, BigFigure, Hairline, LinkRow, Row, Section, Tap, Text, useGrow } from "../../components/ui";
import { useI18n } from "../../i18n";
import { useTheme } from "../../theme";

export default function BankScreen() {
  const { colors, space, type } = useTheme();
  const { t, f } = useI18n();
  const params = useLocalSearchParams<{ ticker: string; name?: string }>();
  const ticker = String(params.ticker ?? "").toUpperCase();
  const { data, error, refreshing, cachedAt, refresh } = useResource<BankDetail>(endpoints.bank(ticker));
  const g = useGrow();
  const loansW = 88 + 33 * (g - 1), provisionsW = 64 + 70 * (g - 1);
  const scroll = useRef<ScrollView>(null);
  const [sel, setSel] = useState<string | null>(null);

  const name = data?.name ?? params.name ?? ticker;
  const peers = data?.peers ?? null;
  const hero = peers ? peers.rows.find((r) => r.key === (sel ?? peers.hero)) ?? peers.rows[0] : null;
  const eq = data?.earningsQuality, p = data?.profile, s = data?.stages;
  const bankType = data?.type ? t.banks.types[data.type] : null;

  return (
    <Screen
      tabs={false} scroll={scroll} refreshing={refreshing} onRefresh={refresh}
      bar={<BackBar><BankMark ticker={ticker} name={name} size={28} /><View accessibilityRole="header" style={{ flex: 1 }}><Text size={20} weight="semibold" numberOfLines={1}>{name}</Text></View></BackBar>}
    >
      {!data ? <Pending error={error} onRetry={refresh} /> : (
        <>
          <Dateline cachedAt={cachedAt} error={error}>{[bankType, f.period(peers?.period ?? data.period ?? data.coverage.latestPeriodHeld), t.bank.basis].filter(Boolean).join(", ")}</Dateline>
          {peers && hero ? (
            <>
              <Hero m={hero} peers={peers} />
              <Among peers={peers} sel={hero.key} onPick={(k) => { setSel(k); scroll.current?.scrollTo({ y: 0, animated: true }); }} />
            </>
          ) : (
            <Text size={type.heading} style={{ marginTop: space.md }}>{data.peerExcluded ? `${t.bank.ccp} ${t.bank.ccpNote}` : t.bank.noPeers}</Text>
          )}

          {s && s.total != null && s.total > 0 ? (
            <Section title={t.bank.stages} sub={`${t.bank.stagesSub}, ${f.period(s.period)}`}>
              <View style={{ marginVertical: space.sm }}>
                <StackBar parts={[{ key: "1", v: s.stage1, color: colors.context }, { key: "2", v: s.stage2, color: colors.data }, { key: "3", v: s.stage3, color: colors.negative }]} />
              </View>
              <View style={{ flexDirection: "row", gap: space.sm }}>
                <Text size={13} tone="faint" style={{ flex: 1 }}>{""}</Text>
                <Text size={13} tone="faint" style={{ width: loansW, textAlign: "right" }}>{t.bank.balance}</Text>
                <Text size={13} tone="faint" style={{ width: provisionsW, textAlign: "right" }}>{t.bank.coverage}</Text>
              </View>
              {[[s.stage1, s.coverage1, colors.context], [s.stage2, s.coverage2, colors.data], [s.stage3, s.coverage3, colors.negative]].map(([v, c, color], i) => (
                <View key={i}>
                  {i ? <Hairline /> : null}
                  <View style={{ minHeight: 48, flexDirection: "row", alignItems: "center", gap: space.sm }}>
                    <View style={{ width: 11, height: 11, borderRadius: 3, backgroundColor: color as string }} />
                    <Text leading={1.3} style={{ flex: 1 }}>{t.bank.stage[i]}</Text>
                    <Text weight="semibold" tabular style={{ width: loansW, textAlign: "right" }}>{f.tlShort(v as number | null)}</Text>
                    <Text tabular style={{ width: provisionsW, textAlign: "right" }}>{f.pct(c as number | null, 1)}</Text>
                  </View>
                </View>
              ))}
              <Hairline strong />
              <View style={{ minHeight: 48, flexDirection: "row", alignItems: "center", gap: space.sm }}>
                <Text weight="medium" style={{ flex: 1 }}>{t.bank.total}</Text>
                <Text weight="semibold" tabular style={{ width: loansW, textAlign: "right" }}>{f.tlShort(s.total)}</Text>
                <View style={{ width: provisionsW }} />
              </View>
            </Section>
          ) : null}

          {eq?.freeProvision != null && eq.freeProvision > 0 ? (
            <Section title={t.bank.earnings} sub={t.bank.earningsSub}>
              <Row label={t.bank.reported} value={f.pct(eq.roe, 1)} />
              <Row label={t.bank.adjusted} value={f.pct(eq.roeAdjusted, 1)} />
              <Row label={t.bank.free} value={f.tlShort(eq.freeProvision)} last />
            </Section>
          ) : null}

          {p && (p.branchesTotal != null || p.personnel != null) ? (
            <Section title={t.bank.franchise} sub={f.period(p.period)}>
              {p.branchesTotal != null ? <Row label={t.bank.branches} note={p.branchesForeign ? `${f.num(p.branchesForeign)} ${t.bank.abroad}` : undefined} value={f.num(p.branchesTotal)} last={p.personnel == null} /> : null}
              {p.personnel != null ? <Row label={t.bank.staff} value={f.num(p.personnel)} last /> : null}
            </Section>
          ) : null}

          {data.news.length > 0 ? (
            <Section title={t.bank.kap} sub={t.bank.kapSub}>
              {data.news.slice(0, 8).map((n, i) => (
                <View key={n.id}>
                  {i ? <Hairline /> : null}
                  <Tap role="link" onPress={() => void WebBrowser.openBrowserAsync(n.url)} style={{ paddingVertical: space.md }}>
                    {/* KAP's own titles are form names; the summary says what happened. */}
                    <Text leading={1.4}>{(n.summary?.trim() || n.title).replace(/\s+/g, " ")}</Text>
                    <Text size={13} tone="faint" style={{ marginTop: 2 }}>{f.period(f.dayKey(n.publishedAt))}</Text>
                  </Tap>
                </View>
              ))}
            </Section>
          ) : null}

          <View style={{ marginTop: space.xl }}>
            <LinkRow onPress={() => void WebBrowser.openBrowserAsync(data.web)}>{t.bank.web}</LinkRow>
            <Text size={13} tone="faint">{t.disclaimer}</Text>
          </View>
        </>
      )}
    </Screen>
  );
}

function Hero({ m, peers }: { m: PeerMetric; peers: BankPeers }) {
  const { space, type } = useTheme();
  const { l, t, f } = useI18n();
  const show = (r: PeerMetric, v: number | null) => (r.unit === "tl" ? f.tl(v) : f.pct(v, r.dp));
  const chg = (v: number | null) => (m.chg === "growth" ? f.signedPct(v, 1) : f.pp(v, m.dp));
  const mids = new Map(m.bands.map((b) => [b.t, b]));
  const bands = m.series.map((p) => mids.get(p.t) ?? { t: p.t, lo: null, mid: null, hi: null });
  return (
    <View>
      <Text size={type.headline} weight="semibold" style={{ marginTop: space.xs }}>{m.headline[l]}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "flex-end", columnGap: space.lg, marginTop: space.md }}>
        <BigFigure>{show(m, m.value)}</BigFigure>
        <View style={{ paddingBottom: 5, flexShrink: 1 }}>
          {([[m.qoq, t.vsPrev.Q], [m.yoy, t.vsYear]] as const).map(([v, what]) => (
            <Text key={what} size={14} tone="muted" tabular numberOfLines={1}><Text size={14} weight="semibold">{chg(v)}</Text>{` ${what}`}</Text>
          ))}
        </View>
      </View>
      <Text size={14} tone="muted" style={{ marginTop: space.sm }}>{`${m.def[l]}. ${t.bank.medianIs(f.cap(peers.medianOf[l]), show(m, m.median), m.lower)}`}</Text>
      <View style={{ marginTop: space.md }}>
        <TimeChart
          points={m.series} bands={bands} other={bands.map((b) => b.mid)} otherLabel={t.bank.median}
          threshold={m.threshold == null ? null : { v: m.threshold, label: t.bank.threshold }}
          value={(v) => (m.unit === "tl" ? f.tlShort(v) : f.pct(v, m.dp))} tick={(v, dp) => f.tick(v, m.unit, dp)}
          label={`${m.label[l]}. ${m.headline[l]}. ${t.chartHint}`}
        />
      </View>
    </View>
  );
}

function Among({ peers, sel, onPick }: { peers: BankPeers; sel: string; onPick: (k: string) => void }) {
  const g = useGrow();
  const { colors, space } = useTheme();
  const { l, t, f } = useI18n();
  const key = (mark: ReactNode, text: string) => <View style={{ flexDirection: "row", alignItems: "center", gap: 5 }}>{mark}<Text size={13} tone="muted">{text}</Text></View>;
  return (
    <Section title={t.bank.among} sub={t.bank.amongSub(peers.universe[l], f.period(peers.period))}>
      <View style={{ flexDirection: "row", flexWrap: "wrap", columnGap: space.lg, rowGap: 2, marginBottom: space.xs }}>
        {key(<View style={{ width: 7, height: 7, borderRadius: 4, opacity: 0.65, backgroundColor: colors.faint }} />, t.bank.others)}
        {key(<View style={{ width: 2, height: 13, backgroundColor: colors.mutedForeground }} />, t.bank.median)}
        {key(<View style={{ width: 16, height: 12, borderRadius: 3, opacity: 0.28, backgroundColor: colors.context }} />, t.bank.middle)}
      </View>
      {peers.rows.map((r, i) => {
        const on = r.key === sel;
        return (
          <View key={r.key}>
            {r.group !== peers.rows[i - 1]?.group ? <Text size={14} weight="semibold" tone="muted" style={{ marginTop: i ? space.lg : space.sm }}>{r.groupLabel[l]}</Text> : <Hairline />}
            <Pressable
              onPress={() => onPick(r.key)} accessibilityRole="button" accessibilityState={{ selected: on }}
              accessibilityLabel={`${r.label[l]}, ${r.unit === "tl" ? f.tl(r.value) : f.pct(r.value, r.dp)}, ${t.bank.rank(r.rank, r.n)}`}
              style={({ pressed }) => ({ opacity: pressed ? 0.55 : 1, paddingVertical: 10 })}
            >
              {on ? <View style={{ position: "absolute", left: -space.gutter, top: 10, bottom: 10, width: 4, borderTopRightRadius: 2, borderBottomRightRadius: 2, backgroundColor: colors.primary }} /> : null}
              <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", gap: space.md }}>
                <Text weight="medium" tone={on ? "primary" : "default"} numberOfLines={1} style={{ flexShrink: 1 }}>{r.label[l]}</Text>
                <Text size={16} weight="semibold" tabular>{r.unit === "tl" ? f.tlShort(r.value) : f.pct(r.value, r.dp)}</Text>
              </View>
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.md, marginTop: 2 }}>
                <PeerStrip field={r.field} value={r.value} lo={r.lo} hi={r.hi} q1={r.q1} q3={r.q3} median={r.median} log={r.log} />
                <Text size={13} tone="muted" tabular numberOfLines={1} style={{ width: (l === "tr" ? 112 : 58) * g, textAlign: "right" }}>{t.bank.rank(r.rank, r.n)}</Text>
              </View>
            </Pressable>
          </View>
        );
      })}
    </Section>
  );
}
