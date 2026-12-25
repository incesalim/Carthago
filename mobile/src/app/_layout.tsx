/**
 * Root layout: fonts, theme, language, navigation shell.
 *
 * The splash is held until the face resolves: a first paint in the system font
 * would reflow every headline and figure a beat later.
 */
// Per-weight SUBPATH imports, not the package root: the root pulls every weight
// the family ships into the binary.
import { FamiljenGrotesk_400Regular } from "@expo-google-fonts/familjen-grotesk/400Regular";
import { FamiljenGrotesk_500Medium } from "@expo-google-fonts/familjen-grotesk/500Medium";
import { FamiljenGrotesk_600SemiBold } from "@expo-google-fonts/familjen-grotesk/600SemiBold";
import { useFonts } from "expo-font";
import { NavigationBar } from "expo-navigation-bar";
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { useColorScheme } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { CompatibilityGate } from "../api/compatibility";
import { LocaleProvider } from "../i18n";
import { ThemeProvider } from "../theme";
import { dark, light } from "../theme/tokens";

void SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  const isDark = useColorScheme() === "dark";
  const colors = isDark ? dark : light;
  const [fontsLoaded, fontError] = useFonts({ FamiljenGrotesk_400Regular, FamiljenGrotesk_500Medium, FamiljenGrotesk_600SemiBold });

  useEffect(() => {
    // Hide on ERROR too. A font that fails to load must not leave the reader on
    // a splash screen forever: the fallback family is ugly, an app that never
    // opens is broken.
    if (fontsLoaded || fontError) void SplashScreen.hideAsync();
  }, [fontsLoaded, fontError]);

  if (!fontsLoaded && !fontError) return null;

  return (
    <GestureHandlerRootView style={{ flex: 1, backgroundColor: colors.card }}>
      <SafeAreaProvider>
        <ThemeProvider>
          <LocaleProvider>
            <StatusBar style={isDark ? "light" : "dark"} />
            {/* The phone's own bottom buttons follow a theme change while the app is open. */}
            <NavigationBar style={isDark ? "light" : "dark"} />
            <CompatibilityGate>
              <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.card } }} />
            </CompatibilityGate>
          </LocaleProvider>
        </ThemeProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
