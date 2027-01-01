/**
 * News: the latest lines from official sources by day, and the way into the
 * regulation briefing. Newspaper headlines are never sent to the app.
 */
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { useState } from "react";
import { View } from "react-native";

import { endpoints } from "../../api/client";
import type { NewsEntry, NewsFeed } from "../../api/types";
import { useResource } from "../../api/use-resource";
import { Dateline, Pending, Screen, Title } from "../../components/screen";
import { BankMark, Hairline, Section, Segmented, Tap, Text, useGrow } from "../../components/ui";
import { useI18n } from "../../i18n";
import { useTheme } from "../../theme";

type Filter = "all" | "official" | "kap";

export default function NewsScreen() {
  const { colors, space, type } = useTheme();
  const { t, f } = useI18n();
  const { data, error, refreshing, cachedAt, refresh } = useResource<NewsFeed>(endpoints.news());
  const [filter, setFilter] = useState<Filter>("all");

  const items = (data?.items ?? [])
    .filter((x) => filter === "all" || (x.source === "kap") === (filter === "kap"))
    .sort((a, b) => b.publishedAt.localeCompare(a.publishedAt));
  const days = new Map<string, NewsEntry[]>();
  for (const x of items) {
    const d = f.dayKey(x.publishedAt);
    days.set(d, [...(days.get(d) ?? []), x]);
  }
  const [today, yesterday] = f.recentDays();
  const rules = data?.briefing?.categories.reduce((n, c) => n + c.bullets.length, 0) ?? 0;

  return (
    <Screen bar={<Title>{t.news.title}</Title>} refreshing={refreshing} onRefresh={refresh}>
      {!data ? <Pending error={error} onRetry={refresh} /> : (
        <>
          <Dateline cachedAt={cachedAt} error={error}>{t.news.source}</Dateline>
          {data.briefing && rules > 0 ? (
            <Tap role="link" onPress={() => router.push("/briefing")} style={{ marginTop: space.sm, borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 14, flexDirection: "row", alignItems: "center", gap: space.md }}>
              <View style={{ flex: 1 }}>
                <Text size={type.heading} weight="semibold" leading={1.3}>{t.news.briefing}</Text>
                <Text size={14} tone="muted">{t.news.briefingSub(rules, f.ago(data.briefing.generatedAt))}</Text>
              </View>
              <Ionicons name="chevron-forward" size={20} color={colors.primary} />
            </Tap>
          ) : null}
          <View style={{ marginTop: space.lg }}>
            <Segmented label={t.news.title} value={filter} onChange={setFilter} options={[{ key: "all", label: t.news.all }, { key: "official", label: t.news.official }, { key: "kap", label: t.news.kap }]} />
          </View>
          {[...days].map(([d, xs], i) => (
            <Section key={d} title={d === today ? t.news.today : d === yesterday ? t.news.yesterday : f.dayTitle(d)} style={{ marginTop: i ? 32 : 20 }}>
              {xs.map((x, k) => <View key={x.id}>{k ? <Hairline /> : null}<Line x={x} /></View>)}
            </Section>
          ))}
          {items.length === 0 ? <Text tone="muted" style={{ paddingVertical: space.xl }}>{t.news.empty}</Text> : null}
        </>
      )}
    </Screen>
  );
}

const SOURCE: Record<string, string> = { kap: "KAP", tcmb: "TCMB", tcmb_data: "TCMB", bddk: "BDDK" };

function Line({ x }: { x: NewsEntry }) {
  const g = useGrow();
  const { space } = useTheme();
  const { l, f } = useI18n();
  const title = l === "en" && x.titleEn ? x.titleEn : x.title;
  // "QNB: Takipteki Kredi Satışı": who it is about reads first.
  const cut = x.source === "kap" ? title.indexOf(": ") : -1;
  const bank = x.tickers?.length === 1 ? x.tickers[0] : null;
  return (
    <Tap role="link" onPress={() => void WebBrowser.openBrowserAsync(x.url)} style={{ flexDirection: "row", gap: space.md, paddingVertical: space.md }}>
      <View style={{ width: 44 * g }}>
        <Text size={14} tone="muted" tabular leading={1.5}>{x.hasTime === false ? "" : f.time(x.publishedAt)}</Text>
      </View>
      <View style={{ flex: 1 }}>
        <Text leading={1.4}>{cut > 0 ? <Text weight="semibold" leading={1.4}>{title.slice(0, cut)}</Text> : null}{cut > 0 ? title.slice(cut) : title}</Text>
        <Text size={13} tone="faint" style={{ marginTop: 2 }}>{SOURCE[x.source] ?? x.category ?? x.source}</Text>
      </View>
      {bank ? <BankMark ticker={bank} name={cut > 0 ? title.slice(0, cut) : bank} size={30} /> : null}
    </Tap>
  );
}
