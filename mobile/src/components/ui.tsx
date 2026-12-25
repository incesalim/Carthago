/**
 * The app's primitives. The website's identity on a phone: one family, a white
 * page, hierarchy from size and weight, a 2px ink rule over each section, thin
 * hairlines between rows, and ultramarine only on what navigates or measures.
 */
import Ionicons from "@expo/vector-icons/Ionicons";
import { useState, type ReactNode } from "react";
import { Image, Pressable, StyleSheet, Text as RNText, useWindowDimensions, View, type StyleProp, type TextStyle, type ViewStyle } from "react-native";

import { API_BASE } from "../api/client";
import { useTheme } from "../theme";

export type Tone = "default" | "muted" | "faint" | "primary" | "warning" | "negative" | "inverse";
export type Weight = "regular" | "medium" | "semibold";

export function useTone(tone: Tone): string {
  const { colors } = useTheme();
  return {
    default: colors.foreground, muted: colors.mutedForeground, faint: colors.faint, primary: colors.primary,
    warning: colors.warning, negative: colors.negative, inverse: colors.card,
  }[tone];
}

/** Reader-set text size is honoured up to this; past it a figure column breaks. */
const MAX_TEXT = 1.3;

/**
 * How much larger than designed text is on this phone, 1 to 1.3. Any width or
 * height that has to hold text is multiplied by it; a fixed one cuts the text.
 */
export const useGrow = () => Math.min(MAX_TEXT, Math.max(1, useWindowDimensions().fontScale));

/** All text. `tabular` for anything that lines up in a column or changes in place. */
export function Text({
  children, tone = "default", size, weight = "regular", tabular, leading, style, numberOfLines, hidden,
}: {
  children: ReactNode; tone?: Tone; size?: number; weight?: Weight; tabular?: boolean;
  /** Line height as a multiple of size. */
  leading?: number;
  style?: StyleProp<TextStyle>; numberOfLines?: number; hidden?: boolean;
}) {
  const { font, type } = useTheme();
  const color = useTone(tone);
  const s = size ?? type.body;
  return (
    <RNText
      numberOfLines={numberOfLines}
      aria-hidden={hidden}
      maxFontSizeMultiplier={MAX_TEXT}
      style={[
        {
          color, fontFamily: font[weight], fontSize: s,
          lineHeight: Math.round(s * (leading ?? (s >= 22 ? 1.16 : 1.42))),
          letterSpacing: s >= 22 ? -s * 0.02 : 0,
        },
        tabular ? { fontVariant: ["tabular-nums"] } : null,
        style,
      ]}
    >
      {children}
    </RNText>
  );
}

export function Hairline({ strong = false, style }: { strong?: boolean; style?: StyleProp<ViewStyle> }) {
  const { colors } = useTheme();
  return <View style={[{ height: StyleSheet.hairlineWidth, backgroundColor: strong ? colors.border : colors.hair }, style]} />;
}

/** A titled block under a 2px ink rule. */
export function Section({ title, sub, children, style }: {
  title: string; sub?: string; children: ReactNode; style?: StyleProp<ViewStyle>;
}) {
  const { colors, space, type } = useTheme();
  return (
    <View style={[{ marginTop: 40 }, style]}>
      <View style={{ height: 2, backgroundColor: colors.foreground }} />
      <Text size={type.title} weight="semibold" style={{ marginTop: space.md }}>{title}</Text>
      {sub ? <Text size={14} tone="muted" style={{ marginTop: space.xs }}>{sub}</Text> : null}
      <View style={{ marginTop: space.sm }}>{children}</View>
    </View>
  );
}

/** A pressable that dims, with a floor of 44pt on its height. */
export function Tap({ onPress, children, style, label, hint, selected, role = "button" }: {
  onPress: () => void; children: ReactNode; style?: StyleProp<ViewStyle>; label?: string; hint?: string; selected?: boolean; role?: "button" | "link" | "tab";
}) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole={role}
      accessibilityLabel={label}
      accessibilityHint={hint}
      accessibilityState={selected == null ? undefined : { selected }}
      style={({ pressed }) => [{ minHeight: 44, opacity: pressed ? 0.55 : 1 }, style]}
    >
      {children}
    </Pressable>
  );
}

/** The lead figure. A long one ("$143,3 milyar") steps down a size instead of being cut. */
export function BigFigure({ children }: { children: string }) {
  const { type } = useTheme();
  const size = children.length > 8 ? 30 : type.figure;
  return <Text size={size} weight="semibold" tabular numberOfLines={1} style={{ lineHeight: 46, flexShrink: 0 }}>{children}</Text>;
}

/** A label and its value on one line. */
export function Row({ label, value, note, last }: { label: string; value: string; note?: string; last?: boolean }) {
  const { space, type } = useTheme();
  return (
    <>
      <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between", gap: space.lg, paddingVertical: space.md }}>
        <Text style={{ flexShrink: 1 }}>{label}{note ? <Text size={type.small} tone="faint">{`  ${note}`}</Text> : null}</Text>
        <Text size={16} weight="semibold" tabular>{value}</Text>
      </View>
      {last ? null : <Hairline />}
    </>
  );
}

/** The website's segmented control: one bordered box, the chosen part in ink. */
export function Segmented<K extends string>({ options, value, onChange, label }: {
  options: { key: K; label: string }[]; value: K; onChange: (k: K) => void; label: string;
}) {
  const { colors, type } = useTheme();
  return (
    <View accessibilityRole="tablist" accessibilityLabel={label} style={{ flexDirection: "row", alignSelf: "flex-start", borderWidth: 1, borderColor: colors.border, borderRadius: 8, padding: 2 }}>
      {options.map((o) => {
        const on = o.key === value;
        return (
          <Pressable
            key={o.key} onPress={() => onChange(o.key)} hitSlop={{ top: 8, bottom: 8 }}
            accessibilityRole="tab" accessibilityState={{ selected: on }}
            style={{ paddingHorizontal: 13, paddingVertical: 6, borderRadius: 6, backgroundColor: on ? colors.foreground : "transparent" }}
          >
            <Text size={type.small} weight="medium" tone={on ? "inverse" : "muted"}>{o.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** A quiet link row that leaves the screen. */
export function LinkRow({ children, onPress }: { children: string; onPress: () => void }) {
  const { colors, space } = useTheme();
  return (
    <Tap role="link" onPress={onPress} style={{ flexDirection: "row", alignItems: "center", gap: space.xs }}>
      <Text weight="medium" tone="primary" style={{ flexShrink: 1 }}>{children}</Text>
      <Ionicons name="arrow-forward" size={16} color={colors.primary} />
    </Tap>
  );
}

/**
 * A bank's square mark on a white tile in both themes, as on the website. The
 * initials sit underneath and show until the picture arrives, or if it never does.
 */
export function BankMark({ ticker, name, size = 32 }: { ticker: string; name: string; size?: number }) {
  const { colors, isDark } = useTheme();
  const [ok, setOk] = useState(false);
  const words = name.split(/\s+/).filter((w) => /^[A-Za-zÇĞİÖŞÜçğıöşü]/.test(w));
  const initials = (words.map((w) => w[0]).join("").slice(0, 2) || ticker.slice(0, 2)).toLocaleUpperCase("tr");
  return (
    <View
      aria-hidden
      importantForAccessibility="no-hide-descendants"
      style={{
        width: size, height: size, borderRadius: Math.round(size * 0.24), overflow: "hidden", alignItems: "center", justifyContent: "center",
        borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border, backgroundColor: ok ? "white" : isDark ? colors.border : colors.muted,
      }}
    >
      <Text size={Math.round(size * 0.36)} weight="semibold" tone="muted" style={{ position: "absolute" }}>{ok ? "" : initials}</Text>
      <Image
        source={{ uri: `${API_BASE}/logos/${ticker}.png` }}
        onLoad={() => setOk(true)} onError={() => setOk(false)}
        style={{ width: size, height: size, opacity: ok ? 1 : 0 }} resizeMode="contain"
      />
    </View>
  );
}
