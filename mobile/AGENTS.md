# mobile/ — the Expo app

Expo SDK 57 + expo-router + React Native 0.86, TypeScript. A read-only native
client over the same D1 the website reads, via `/api/app/v1`. Repo-wide rules:
[../AGENTS.md](../AGENTS.md).

## The one rule

**No arithmetic in this app.** Every ratio, deflation, streak and aggregate is
computed in `web/app/lib/` and arrives over the wire already derived. If a screen
needs a number that doesn't exist yet, add it to `web/app/lib` and expose it in
`web/app/api/app/v1/` — never compute it here.

The reason is the whole reason a second client is risky: two surfaces that
derive the same metric independently will eventually print different values for
it, and the one people trust is whichever they saw last. The app is allowed to
FORMAT (`src/format.ts`) and to write COPY around figures; it is not allowed to
make them.

## Layout
- `src/app/` — expo-router routes. `(tabs)/` is the four-tab shell; `banks/[ticker].tsx`
  and `briefing.tsx` are pushed screens. Route files hold their own screen component.
- `src/api/` — `client.ts` (fetch + timeout + typed `ApiError`), `types.ts` (wire
  shapes re-exported from the generated shared contract), `use-resource.ts` (the one data
  hook: stale-while-revalidate over AsyncStorage).
- `src/components/` — `ui.tsx` (primitives), `screen.tsx` (fixed bar, scroll shell,
  dateline, loading/error states), `charts.tsx` (react-native-svg marks),
  `finding.tsx` (the lead block Sector and Economy share).
- `src/i18n.tsx` — the phone's language or the reader's choice, and every string
  that is not a finding. A finding's text arrives from the API in both languages.
- `src/theme/` — the palette, type scale and spacing. `tokens.ts` is a hand-copy
  of `web/app/globals.css`, gated by `npm run check:tokens`.
- `src/format.ts` — every number that reaches the screen goes through here.

## Conventions
- Colour only via `useTheme()`. A raw hex in a component is a bug — it will be
  wrong in one of the two themes.
- One face, Familjen Grotesk, and one component, `<Text>`. Hierarchy is size and
  weight; no spaced capitals, no mono, nothing under 12. Anything that lines up in
  a column or changes in place takes `tabular`.
- Every string goes in both languages in `src/i18n.tsx`; numbers and dates go
  through `useI18n().f`.
- A fixed width or height that holds text is multiplied by `useGrow()` (the reader's
  text size, up to 1.3). A bare number there cuts the text on a phone set to large.
- `null` renders as an em dash, never `0`. A missing disclosure and a disclosed
  zero are different facts.
- `colors.primary` marks what navigates or is selected; `colors.data` is the
  measure itself. What a measure is read against is grey, and dashed or hollow too.
- Hairlines and a 2px ink rule over each section, not cards with shadows.
- Nothing moves under a finger: a chart's reading appears in its fixed row above
  the plot, and the saved-copy note has a reserved line.
- No list in code order. Say what the order is, and give ties a name order.
- A bank's mark goes beside its name (`BankMark`, the site's PNGs, initials until
  it loads or when offline).

## Wire contract
`../contracts/app-api-v1.ts` and `../contracts/compatibility-state.ts` (the
pure launch decision) are canonical. Run `python ../scripts/sync_app_contract.py`
after edits; CI checks the generated Next/Metro copies and native build numbers.
Validate both network and cached payloads, preserving null and zero. The uncached
launch handshake gates screens (coming back to the app re-asks behind the open
screen, and only an "upgrade" answer replaces it); offline mode requires compatible
cached data and shows its age. Compatibility tests run with the web Vitest suite
against the WEB copy — nothing imports across a package boundary, because
Vitest's transform resolves tsconfig per file and mobile's tsconfig extends
expo (installed only in the mobile job).

## Checks
```
npm run typecheck     # tsc --noEmit
npx eslint .
npm run check:tokens  # tokens.ts vs web/app/globals.css
npx expo export --platform ios --output-dir .expo-export   # proves Metro can bundle it
```
All four run in CI (`.github/workflows/ci.yml`, job `mobile`). The Metro bundle
is the one that matters most: `tsc` is happy with imports Metro cannot resolve.

## Running it
```
npm start                    # then scan the QR with Expo Go
npm run web                  # react-native-web in a browser — the fastest loop
EXPO_PUBLIC_API_BASE=http://<lan-ip>:3000 npm start   # against local web/
```
`localhost` is the DEVICE's localhost on a phone — a LAN IP is required, and
getting this wrong is the usual reason a dev build shows no data.

### Native builds

`android/` and `ios/` are **not committed** — this is Expo's Continuous Native
Generation. `npx expo prebuild --platform android` regenerates the Gradle
project from `app.json` whenever it's needed; never hand-edit it, because the
next prebuild discards the edit. Put native config in `app.json` or a config
plugin instead.

On this machine the Android SDK is installed but **not on PATH**, and there is
no separate JDK — Android Studio's bundled JBR is the one to use:

```powershell
$env:ANDROID_HOME     = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = "$env:LOCALAPPDATA\Android\Sdk"
$env:JAVA_HOME        = "C:\Program Files\Android\Android Studio\jbr"
cd android
.\gradlew.bat assembleDebug -PreactNativeArchitectures=arm64-v8a
# → app/build/outputs/apk/debug/app-debug.apk
```

⚠️ **Pass `-PreactNativeArchitectures=arm64-v8a` for a local build.** Two reasons,
one of them fatal:

- The default builds **four** ABIs (armeabi-v7a, arm64-v8a, x86, x86_64). On
  NDK 27.1 the `armeabi-v7a` compile of `expo-modules-core`'s `JNIInjector.cpp`
  **crashes clang** — an internal compiler error, not a code error, and it kills
  the whole build after ~17 minutes with the real message buried a hundred lines
  above `BUILD FAILED`.
- Every current phone is arm64-v8a (check with
  `adb shell getprop ro.product.cpu.abilist`). Three of the four ABIs are work
  no device here can run.

Do NOT bake this into `app.json` — a Play Store release genuinely needs the
other ABIs. It is a local-build flag, not a project setting.

⚠️ **No emulator system image is installed.** The `Medium_Phone_API_36.0` AVD
points at `system-images/android-36/google_apis_playstore/x86_64`, which is
absent, so the emulator PANICs on launch with a misleading
"Please define ANDROID_SDK_ROOT" — the env var is not the problem. Fetching it
is a ~1.5GB `sdkmanager` download. Building an APK does not need it; only
running the emulator does.

iOS needs macOS + Xcode, so it cannot be built here at all. The CI Metro bundle
covers both platforms' JS, which is the part that can break from this repo.

## Not built yet
No push notifications, no watchlist, nothing on the App Store. See docs/PROJECT_STATE.md § "Mobile app" for what that would take.
