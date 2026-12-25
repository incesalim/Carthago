/**
 * Screen chrome: the fixed bar, the scroll container, and the states every data
 * screen has. Those states are where a data app is usually dishonest, so:
 *   • never a spinner over data we already have;
 *   • never blank good data because a refresh failed;
 *   • a saved copy always says how old it is, in a line whose height is reserved
 *     so the page does not jump when the fresh copy lands.
 */
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";
import { useRef, useState, type ReactNode, type RefObject } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import type { ApiError } from "../api/client";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";
import { Hairline, Tap, Text } from "./ui";

export function Screen({ bar, children, refreshing, onRefresh, scroll, sticky, tabs = true }: {
  bar: ReactNode;
  children: ReactNode;
  refreshing?: boolean;
  onRefresh?: () => void;
  scroll?: RefObject<ScrollView | null>;
  /** Indices of direct children that stay under the bar while the rest scrolls. */
  sticky?: number[];
  /** False on a pushed screen, where no tab bar covers the bottom inset and text would run under the phone's own buttons. */
  tabs?: boolean;
}) {
  const { colors, space } = useTheme();
  const insets = useSafeAreaInsets();
  const own = useRef<ScrollView>(null);
  const [moved, setMoved] = useState(false);
  return (
    <View style={{ flex: 1, backgroundColor: colors.card, paddingTop: insets.top, paddingBottom: tabs ? 0 : insets.bottom }}>
      <View style={{ height: 52, paddingHorizontal: space.gutter, flexDirection: "row", alignItems: "center" }}>{bar}</View>
      <Hairline strong style={{ opacity: moved && !sticky ? 1 : 0 }} />
      <ScrollView
        ref={scroll ?? own}
        style={{ flex: 1 }}
        contentContainerStyle={{ paddingHorizontal: space.gutter, paddingBottom: 40 }}
        stickyHeaderIndices={sticky}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        scrollEventThrottle={32}
        onScroll={(e) => setMoved(e.nativeEvent.contentOffset.y > 4)}
        refreshControl={onRefresh ? <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} tintColor={colors.faint} colors={[colors.primary]} progressBackgroundColor={colors.card} /> : undefined}
      >
        {children}
      </ScrollView>
    </View>
  );
}

/** A tab's title. */
export function Title({ children, right }: { children: string; right?: string }) {
  const { type, space } = useTheme();
  return (
    <View style={{ flex: 1, flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", gap: space.md }}>
      <View accessibilityRole="header"><Text size={type.title} weight="semibold">{children}</Text></View>
      {right ? <Text size={type.small} tone="muted" tabular>{right}</Text> : null}
    </View>
  );
}

/** Back, then whatever the pushed screen is about. */
export function BackBar({ children }: { children?: ReactNode }) {
  const { colors, space } = useTheme();
  const { t } = useI18n();
  return (
    <>
      <Tap
        label={t.back} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}
        style={{ width: 44, marginLeft: -12, alignItems: "center", justifyContent: "center" }}
      >
        <Ionicons name="chevron-back" size={26} color={colors.primary} />
      </Tap>
      <View style={{ flex: 1, flexDirection: "row", alignItems: "center", gap: space.sm + 2 }}>{children}</View>
    </>
  );
}

/** What the screen is as of, and whether this is a saved copy. One line, always present. */
export function Dateline({ children, cachedAt, error }: { children: string; cachedAt: number | null; error?: ApiError | null }) {
  const { space, type } = useTheme();
  const { t, f } = useI18n();
  const saved = cachedAt != null ? t.cached(f.ago(cachedAt)) : null;
  return (
    <View style={{ minHeight: 24, flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: space.md }}>
      <Text size={type.small} tone="muted" numberOfLines={saved || error ? 1 : 2} style={{ flexShrink: 1 }}>{children}</Text>
      {saved || error ? <Text size={type.small} tone="warning" numberOfLines={1}>{saved ?? t.offline}</Text> : null}
    </View>
  );
}

/** Nothing to show yet: the page's own shape in grey, or what went wrong. */
export function Pending({ error, onRetry }: { error: ApiError | null; onRetry: () => void }) {
  const { colors, space, type } = useTheme();
  const { t } = useI18n();
  if (error) {
    return (
      <View style={{ paddingVertical: space.xxl, gap: space.sm }}>
        <Text size={type.heading} weight="semibold">{error.offline ? t.errOffline : t.errServer}</Text>
        <Text tone="muted">{error.offline ? t.errOfflineSub : t.errServerSub}</Text>
        <Tap onPress={onRetry} style={{ justifyContent: "center" }}><Text weight="medium" tone="primary">{t.retry}</Text></Tap>
      </View>
    );
  }
  const bar = (w: `${number}%`, h: number, mt: number) => <View style={{ width: w, height: h, marginTop: mt, borderRadius: 6, backgroundColor: colors.muted }} />;
  return (
    <View accessible accessibilityLabel={t.loading}>
      {bar("30%", 14, 8)}{bar("92%", 26, 20)}{bar("64%", 26, 8)}{bar("38%", 40, 22)}{bar("100%", 200, 30)}{bar("100%", 88, 32)}{bar("100%", 88, 10)}
    </View>
  );
}
