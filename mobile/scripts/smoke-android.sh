#!/usr/bin/env bash
# Opens every screen of a release APK on a running emulator and fails if the app
# crashes or a screen does not show its content. Prints what each screen says.
#   bash mobile/scripts/smoke-android.sh <apk> <package> [screenshot dir]
# It reads the live API, a dozen requests in all. The emulator is in English.
set -uo pipefail
apk="$1"; pkg="$2"; shots="${3:-/tmp/shots}"
mkdir -p "$shots"
# A slow runner's own launcher can stop responding, and the system's box about it
# then covers the app. The app's crashes are still read from the log below.
adb shell settings put global hide_error_dialogs 1
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1
adb install -r "$apk" || exit 1
adb logcat -c
failed=0

words() { # the text on screen, one item a line
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 &&
    adb exec-out cat /sdcard/ui.xml | grep -oE '(text|content-desc)="[^"]+"' | sed -E 's/^[^"]*"//; s/"$//' | awk '!seen[$0]++'
}

screen() { # name, link, a pattern its content must match
  adb shell am start -W -a android.intent.action.VIEW -d "carthago://$2" "$pkg" >/dev/null
  local text=""
  for _ in $(seq 1 15); do
    sleep 3; text="$(words)"
    grep -qE "$3" <<<"$text" && break
  done
  adb exec-out screencap -p > "$shots/$1.png"
  if grep -qE "$3" <<<"$text"; then echo "ok   $1"; else echo "FAIL $1: nothing on screen matches /$3/"; failed=1; fi
  head -40 <<<"$text" | sed 's/^/       /'
}

# Each pattern is content from the API, not a label the app has on its own.
screen sector "" 'BDDK monthly bulletin'
# A drag that starts on the chart must still scroll the page.
adb shell input swipe 540 1300 540 500 400; sleep 2
adb exec-out screencap -p > "$shots/sector-scrolled.png"
echo "after dragging up on the chart:"; words | head -30 | sed 's/^/       /'
screen banks banks 'Ziraat'
screen bank banks/GARAN '[0-9]+ of [0-9]+'
screen economy economy 'TCMB EVDS'
screen news news 'KAP'
screen briefing briefing 'official texts'

if [ -z "$(adb shell pidof "$pkg")" ]; then echo "FAIL the app is not running at the end"; failed=1; fi
crash="$(adb logcat -d -s AndroidRuntime:E ReactNativeJS:E | grep -v '^-----')"
if [ -n "$crash" ]; then echo "FAIL errors in the device log:"; head -60 <<<"$crash"; failed=1; fi
exit "$failed"
