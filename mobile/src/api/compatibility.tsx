/**
 * The launch gate: is this build still able to read what the server sends?
 *
 * It blocks only when it has to. Coming back to the app re-asks behind whatever
 * is on screen; only a "no" replaces the screen, so the reader keeps their place.
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { ActivityIndicator, AppState, Linking, View } from "react-native";

import { Tap, Text } from "../components/ui";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";
import { hasCachedScreen, readCache, writeCache } from "./cache";
import { ApiError, API_BASE, CLIENT_BUILD, endpoints, get } from "./client";
import { negotiate, type CompatibilityState } from "./compatibility-state";
import { type Handshake } from "./contract.generated";

type State = "checking" | CompatibilityState;
/** `epoch` counts successful checks, so a data hook knows the app came back. */
const Compatibility = createContext({ online: false, epoch: 0, recheck: () => {} });
export const useCompatibility = () => useContext(Compatibility);

export function CompatibilityGate({ children }: { children: ReactNode }) {
  const { colors, space, type } = useTheme();
  const { t } = useI18n();
  const [state, setState] = useState<State>("checking");
  const [attempt, setAttempt] = useState(0);
  const [epoch, setEpoch] = useState(0);
  const [slow, setSlow] = useState(false);
  const running = useRef(false);
  const recheck = useCallback(() => { if (!running.current) setAttempt((n) => n + 1); }, []);

  useEffect(() => {
    const controller = new AbortController();
    running.current = true;
    const timer = setTimeout(() => setSlow(true), 900);
    void (async () => {
      const next = await negotiate({
        fetch: () => get<Handshake>(endpoints.handshake(), controller.signal),
        save: (handshake) => writeCache(endpoints.handshake(), handshake),
        previous: async () => (await readCache<Handshake>(endpoints.handshake()))?.data ?? null,
        hasScreen: hasCachedScreen,
        offline: (error) => error instanceof ApiError && error.offline,
        build: CLIENT_BUILD,
      });
      if (controller.signal.aborted) return;
      running.current = false;
      clearTimeout(timer);
      // An unreachable server is no reason to take away a screen already open.
      setState((was) => (next === "unavailable" && (was === "ready" || was === "offline") ? "offline" : next));
      if (next === "ready") setEpoch((n) => n + 1);
    })();
    return () => { running.current = false; clearTimeout(timer); controller.abort(); };
  }, [attempt]);

  useEffect(() => {
    const listener = AppState.addEventListener("change", (next) => { if (next === "active") recheck(); });
    return () => listener.remove();
  }, [recheck]);

  if (state === "ready" || state === "offline") {
    return <Compatibility.Provider value={{ online: state === "ready", epoch, recheck }}>{children}</Compatibility.Provider>;
  }
  const body = { flex: 1, justifyContent: "center", padding: 28, gap: space.sm, backgroundColor: colors.card } as const;
  if (state === "checking") {
    return (
      <View style={[body, { alignItems: "center" }]}>
        {slow ? <><ActivityIndicator color={colors.primary} /><Text tone="muted">{t.gate.checking}</Text></> : null}
      </View>
    );
  }
  const up = state === "upgrade";
  return (
    <View style={body}>
      <Text weight="semibold" size={type.title}>{up ? t.gate.upgrade : t.gate.down}</Text>
      <Text tone="muted">{up ? t.gate.upgradeSub : t.gate.downSub}</Text>
      <Tap onPress={() => { setState("checking"); recheck(); }} style={{ justifyContent: "center", marginTop: space.sm }}><Text weight="medium" tone="primary">{t.retry}</Text></Tap>
      <Tap role="link" onPress={() => void Linking.openURL(API_BASE)} style={{ justifyContent: "center" }}><Text weight="medium" tone="primary">{t.site}</Text></Tap>
    </View>
  );
}
