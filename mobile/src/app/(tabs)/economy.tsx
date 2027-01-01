/**
 * Economy: the website's macro findings. One leads with its chart; the rest are
 * grouped by theme, each with its latest figure, a year's change and its shape.
 */
import * as WebBrowser from "expo-web-browser";
import { useRef, useState } from "react";
import { Pressable, View, type ScrollView } from "react-native";

import { API_BASE, endpoints } from "../../api/client";
import type { Economy } from "../../api/types";
import { useResource } from "../../api/use-resource";
import { Sparkline } from "../../components/charts";
import { FindingLead, lastYears } from "../../components/finding";
import { Dateline, Pending, Screen, Title } from "../../components/screen";
import { Hairline, LinkRow, Section, Text, useGrow } from "../../components/ui";
import { useI18n } from "../../i18n";
import { useTheme } from "../../theme";

export default function EconomyScreen() {
  const { colors, space } = useTheme();
  const { l, t, f } = useI18n();
  const { data, error, refreshing, cachedAt, refresh } = useResource<Economy>(endpoints.economy());
  const g = useGrow();
  const scroll = useRef<ScrollView>(null);
  const [sel, setSel] = useState("cpi");

  const themes = data?.findings ?? [];
  const all = themes.flatMap((x) => x.measures);
  const m = all.find((x) => x.id === sel) ?? all[0];

  return (
    <Screen bar={<Title>{t.economy.title}</Title>} scroll={scroll} refreshing={refreshing} onRefresh={refresh}>
      {!data ? <Pending error={error} onRetry={refresh} /> : (
        <>
          <Dateline cachedAt={cachedAt} error={error}>{m ? `${m.label[l]}, ${f.period(m.last?.t)}` : t.noData}</Dateline>
          {m ? <FindingLead finding={m} /> : null}
          {themes.map((th) => (
            <Section key={th.id} title={th.label[l]}>
              {th.measures.map((x, i) => {
                const on = x.id === m?.id;
                return (
                  <View key={x.id}>
                    {i ? <Hairline /> : null}
                    <Pressable
                      accessibilityRole="button" accessibilityState={{ selected: on }}
                      onPress={() => { setSel(x.id); scroll.current?.scrollTo({ y: 0, animated: true }); }}
                      style={({ pressed }) => ({ opacity: pressed ? 0.55 : 1, minHeight: 66, flexDirection: "row", alignItems: "center", gap: space.md })}
                    >
                      {on ? <View style={{ position: "absolute", left: -space.gutter, top: 10, bottom: 10, width: 4, borderTopRightRadius: 2, borderBottomRightRadius: 2, backgroundColor: colors.primary }} /> : null}
                      <View style={{ flex: 1 }}>
                        <Text weight="medium" tone={on ? "primary" : "default"} leading={1.3}>{x.label[l]}</Text>
                        <Text size={13} tone="faint" leading={1.35}>{f.period(x.last?.t)}</Text>
                      </View>
                      {/* With larger text the words need the room; the full chart is a tap away. */}
                      {g > 1.05 ? null : <Sparkline points={lastYears(x.series, x.freq, "3")} width={60} />}
                      <View style={{ width: 128 * g, alignItems: "flex-end" }}>
                        <Text size={16} weight="semibold" tabular numberOfLines={1} leading={1.3}>{f.value(x.last?.v, x.unit, x.dp)}</Text>
                        <Text size={13} tone="muted" tabular numberOfLines={1} leading={1.35}>{`${f.change(x.chgYear, x.unit, x.chgDp)} ${t.vsYear}`}</Text>
                      </View>
                    </Pressable>
                  </View>
                );
              })}
            </Section>
          ))}
          <View style={{ marginTop: space.xl }}>
            <Text size={13} tone="faint">{t.economy.note}</Text>
            <LinkRow onPress={() => void WebBrowser.openBrowserAsync(`${API_BASE}/economy`)}>{t.site}</LinkRow>
          </View>
        </>
      )}
    </Screen>
  );
}
