/**
 * The regulation briefing: the rules in force by subject, written by a model from
 * official texts. The provenance line comes first and every rule names its source.
 */
import { View } from "react-native";

import { endpoints } from "../api/client";
import type { NewsFeed } from "../api/types";
import { useResource } from "../api/use-resource";
import { BackBar, Dateline, Pending, Screen } from "../components/screen";
import { Hairline, Section, Text } from "../components/ui";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";

export default function BriefingScreen() {
  const { space, type } = useTheme();
  const { l, t, f } = useI18n();
  const { data, error, refreshing, cachedAt, refresh } = useResource<NewsFeed>(endpoints.news());
  const b = data?.briefing;
  return (
    <Screen tabs={false} refreshing={refreshing} onRefresh={refresh} bar={<BackBar><Text size={type.heading} weight="semibold" numberOfLines={1}>{t.news.briefing}</Text></BackBar>}>
      {!data ? <Pending error={error} onRetry={refresh} /> : !b ? <Text tone="muted" style={{ paddingVertical: space.xl }}>{t.noData}</Text> : (
        <>
          <Dateline cachedAt={cachedAt} error={error}>{t.news.updated(f.ago(b.generatedAt))}</Dateline>
          <Text tone="muted" style={{ marginTop: space.xs }}>{t.news.briefingBy(b.itemCount, f.period(b.generatedAt.slice(0, 10)))}</Text>
          {b.categories.map((c) => (
            <Section key={c.name} title={l === "tr" ? c.nameTr ?? c.name : c.name} style={{ marginTop: 32 }}>
              {c.bullets.map((x, i) => (
                <View key={i}>
                  {i ? <Hairline /> : null}
                  <View style={{ paddingVertical: space.md }}>
                    <Text size={16} leading={1.45}>{l === "tr" ? x.text_tr ?? x.text : x.text}</Text>
                    {x.source_ids.length ? <Text size={13} tone="faint" style={{ marginTop: 3 }}>{x.source_ids.map((s) => s.replace(/^([a-z]+):/, (_, a: string) => `${a === "resmigazete" ? "Resmî Gazete" : a.toUpperCase()} `)).join(", ")}</Text> : null}
                  </View>
                </View>
              ))}
            </Section>
          ))}
        </>
      )}
    </Screen>
  );
}
