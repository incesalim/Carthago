/**
 * The four tabs.
 *
 * Four, not the website's ~30 routes: how is the sector doing, how is this bank
 * doing, what is the backdrop, what just happened. Everything else is depth that
 * belongs on a larger screen, and each screen links out to it.
 */
import Ionicons from "@expo/vector-icons/Ionicons";
import { Tabs } from "expo-router";
import type { ComponentProps } from "react";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useI18n } from "../../i18n";
import { useTheme } from "../../theme";

type Icon = ComponentProps<typeof Ionicons>["name"];
const TABS: { name: "index" | "banks" | "economy" | "news"; icon: Icon; on: Icon }[] = [
  { name: "index", icon: "pulse-outline", on: "pulse" },
  { name: "banks", icon: "business-outline", on: "business" },
  { name: "economy", icon: "stats-chart-outline", on: "stats-chart" },
  { name: "news", icon: "newspaper-outline", on: "newspaper" },
];

export default function TabsLayout() {
  const { colors, font, type } = useTheme();
  const { t } = useI18n();
  const insets = useSafeAreaInsets();
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.faint,
        tabBarStyle: { backgroundColor: colors.card, borderTopColor: colors.border, height: 58 + insets.bottom, paddingTop: 5 },
        tabBarLabelStyle: { fontFamily: font.medium, fontSize: type.caption, lineHeight: 17 },
        // A reader's larger text setting would clip these; the icons carry the tab.
        tabBarAllowFontScaling: false,
      }}
    >
      {TABS.map((x) => (
        <Tabs.Screen
          key={x.name} name={x.name}
          options={{ title: t.tabs[x.name], tabBarIcon: ({ color, focused }) => <Ionicons name={focused ? x.on : x.icon} color={color} size={23} /> }}
        />
      ))}
    </Tabs>
  );
}
