/**
 * Banks: one ranking at a time. Pick the measure, the group and the direction;
 * every row is rank, bank, a bar from zero and one figure.
 */
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";
import { useMemo, useState, type ReactNode } from "react";
import { Modal, Pressable, ScrollView, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { endpoints } from "../../api/client";
import type { BankList, BankRow } from "../../api/types";
import { useResource } from "../../api/use-resource";
import { Dateline, Pending, Screen, Title } from "../../components/screen";
import { BankMark, Hairline, Tap, Text, useGrow } from "../../components/ui";
import { useI18n } from "../../i18n";
import { useTheme } from "../../theme";

const METRICS = ["totalAssets", "roe", "npl", "car", "nim", "costIncome"] as const;
type Metric = (typeof METRICS)[number];
/** Licence groups in the site's order. */
const GROUPS = ["10006", "10005", "10007", "10003", "10004"];
const DP: Record<Metric, number> = { totalAssets: 0, roe: 1, npl: 2, car: 1, nim: 2, costIncome: 1 };

/** "Şekerbank" is found by "seker" and "IS" by "iş". */
const fold = (s: string) =>
  s.replace(/[İIı]/g, "i").toLowerCase().replace(/ş/g, "s").replace(/ğ/g, "g").replace(/ç/g, "c").replace(/ö/g, "o").replace(/ü/g, "u").replace(/[âá]/g, "a");

export default function BanksScreen() {
  const { colors, font, space, type } = useTheme();
  const { t, f } = useI18n();
  const { data, error, refreshing, cachedAt, refresh } = useResource<BankList>(endpoints.banks());
  const [metric, setMetric] = useState<Metric>("totalAssets");
  const [group, setGroup] = useState<string | null>(null);
  const [low, setLow] = useState(false);
  const g = useGrow();
  const [q, setQ] = useState("");
  const [sheet, setSheet] = useState(false);

  const { ranked, rest, max } = useMemo(() => {
    const need = fold(q.trim());
    const inGroup = (data?.rows ?? []).filter((r) => !group || r.type === group);
    const byName = (a: BankRow, b: BankRow) => a.name.localeCompare(b.name, "tr");
    const can = (r: BankRow) => !r.peerExcluded && r[metric] != null;
    const order = inGroup.filter(can).sort((a, b) => (low ? 1 : -1) * (a[metric]! - b[metric]!) || byName(a, b)).map((r, i) => ({ r, rank: i + 1 }));
    // A search narrows what is listed; a bank keeps the rank it has in its group.
    const hit = (r: BankRow) => !need || fold(r.name).includes(need) || fold(r.ticker).includes(need);
    return {
      ranked: order.filter((x) => hit(x.r)),
      rest: inGroup.filter((r) => !can(r) && hit(r)).sort(byName),
      max: Math.max(0, ...order.map((x) => x.r[metric]!)),
    };
  }, [data, group, metric, low, q]);

  const show = (r: BankRow) => (metric === "totalAssets" ? f.tlShort(r.totalAssets) : f.pct(r[metric], DP[metric]));
  const row = (r: BankRow, rank: number | null, i: number) => (
    <View key={r.ticker}>
      {i ? <Hairline /> : null}
      <Tap
        role="link" onPress={() => router.push({ pathname: "/banks/[ticker]", params: { ticker: r.ticker, name: r.name } })}
        style={{ flexDirection: "row", alignItems: "center", gap: space.md, minHeight: 60 }}
      >
        <Text size={14} tone="faint" tabular style={{ width: 20 * g, textAlign: "right" }}>{rank ? String(rank) : ""}</Text>
        <BankMark ticker={r.ticker} name={r.name} />
        <View style={{ flex: 1 }}>
          <View style={{ flexDirection: "row", alignItems: "baseline", gap: space.sm }}>
            <Text size={16} weight="medium" numberOfLines={g > 1.05 ? 2 : 1} leading={1.3} style={{ flex: 1 }}>{r.name}</Text>
            <Text size={16} weight="semibold" tabular leading={1.3}>{show(r)}</Text>
          </View>
          {rank ? (
            <View style={{ height: 4, marginTop: 6, borderRadius: 2, backgroundColor: colors.muted }}>
              <View style={{ height: 4, borderRadius: 2, backgroundColor: colors.data, width: `${max > 0 ? Math.max(0, (r[metric]! / max) * 100) : 0}%` }} />
            </View>
          ) : <Text size={13} tone="faint" leading={1.3}>{r.peerExcluded ? t.banks.ccp : t.noData}</Text>}
        </View>
      </Tap>
    </View>
  );

  return (
    <Screen
      bar={<Title right={data ? f.period(data.period) : undefined}>{t.banks.title}</Title>}
      refreshing={refreshing} onRefresh={refresh} sticky={data ? [1] : undefined}
    >
      {!data ? <Pending error={error} onRetry={refresh} /> : [
        <View key="search">
          <Dateline cachedAt={cachedAt} error={error}>{t.banks.source}</Dateline>
          <View style={{ height: 46, marginTop: space.sm, borderRadius: 10, backgroundColor: colors.background, borderWidth: 1, borderColor: colors.border, flexDirection: "row", alignItems: "center", paddingLeft: space.md }}>
            <Ionicons name="search" size={18} color={colors.faint} />
            <TextInput
              value={q} onChangeText={setQ} placeholder={t.banks.search} placeholderTextColor={colors.faint} cursorColor={colors.primary} selectionColor={colors.primary} accessibilityLabel={t.banks.search}
              autoCorrect={false} autoCapitalize="none" returnKeyType="search" maxFontSizeMultiplier={1.3}
              style={{ flex: 1, height: 44, paddingHorizontal: space.sm, color: colors.foreground, fontFamily: font.regular, fontSize: 16 }}
            />
            {q ? <Tap label={t.banks.clear} onPress={() => setQ("")} style={{ width: 44, alignItems: "center", justifyContent: "center" }}><Ionicons name="close-circle" size={18} color={colors.faint} /></Tap> : null}
          </View>
        </View>,
        <View key="tabs" style={{ backgroundColor: colors.card, marginHorizontal: -space.gutter, paddingTop: space.sm }}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} accessibilityRole="tablist" contentContainerStyle={{ paddingHorizontal: space.gutter, gap: 18 }}>
            {METRICS.map((k) => {
              const on = k === metric;
              return (
                <Tap key={k} role="tab" selected={on} onPress={() => setMetric(k)} style={{ justifyContent: "center", borderBottomWidth: 3, borderColor: on ? colors.primary : "transparent" }}>
                  <Text weight="medium" tone={on ? "primary" : "muted"}>{t.banks.metrics[k]}</Text>
                </Tap>
              );
            })}
          </ScrollView>
          <Hairline strong />
        </View>,
        <View key="list">
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: space.md, marginTop: space.xs }}>
            <Tap onPress={() => setSheet(true)} label={`${t.banks.group}: ${group ? t.banks.types[group] : t.banks.all}`} style={{ flexDirection: "row", alignItems: "center", gap: 5, flexShrink: 1 }}>
              <Text size={14} weight="medium" numberOfLines={1} style={{ flexShrink: 1 }}>{group ? t.banks.types[group] : t.banks.all}</Text>
              <Ionicons name="chevron-down" size={15} color={colors.foreground} />
            </Tap>
            <Tap onPress={() => setLow(!low)} hint={t.banks.flip} style={{ flexDirection: "row", alignItems: "center", gap: 5 }}>
              <Text size={14} weight="medium">{low ? t.banks.low : t.banks.high}</Text>
              <Ionicons name="swap-vertical" size={15} color={colors.foreground} />
            </Tap>
          </View>
          <Text size={13} tone="muted" numberOfLines={2} style={{ minHeight: 18, marginBottom: space.xs }}>{t.banks.defs[metric]}</Text>
          {ranked.map((x, i) => row(x.r, x.rank, i))}
          {rest.map((r, i) => row(r, null, ranked.length + i))}
          {ranked.length + rest.length === 0 ? <Text tone="muted" style={{ paddingVertical: space.xl }}>{q ? t.banks.none(q.trim()) : t.noData}</Text> : null}
        </View>,
        <Sheet key="sheet" open={sheet} title={t.banks.group} onClose={() => setSheet(false)}>
          {[null, ...GROUPS].map((g) => (
            <Tap key={g ?? "all"} selected={g === group} onPress={() => { setGroup(g); setSheet(false); }} style={{ minHeight: 50, flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
              <Text size={type.heading} weight={g === group ? "semibold" : "regular"} tone={g === group ? "primary" : "default"}>{g ? t.banks.types[g] : t.banks.all}</Text>
              <Text size={14} tone="faint" tabular>{String(data.rows.filter((r) => !g || r.type === g).length)}</Text>
            </Tap>
          ))}
        </Sheet>,
      ]}
    </Screen>
  );
}

/** A short list of choices from the bottom of the screen, where the thumb is. */
function Sheet({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  const { colors, space } = useTheme();
  const { t } = useI18n();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={open} transparent animationType="fade" onRequestClose={onClose} statusBarTranslucent navigationBarTranslucent>
      <Pressable accessibilityLabel={t.close} onPress={onClose} style={{ flex: 1, backgroundColor: "rgba(8,10,18,0.45)" }} />
      <View accessibilityViewIsModal style={{ backgroundColor: colors.card, borderTopLeftRadius: 16, borderTopRightRadius: 16, marginTop: -16, padding: space.lg, paddingBottom: insets.bottom + space.lg }}>
        <Text size={14} tone="muted" style={{ marginBottom: space.xs }}>{title}</Text>
        {children}
      </View>
    </Modal>
  );
}
