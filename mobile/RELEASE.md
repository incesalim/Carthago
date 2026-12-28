# Shipping the app to Google Play

Build path is **EAS Build** (Expo's cloud builder). It generates and stores the
signing keys, produces the Play-ready `.aab`, and uploads it — which is also why
it is the safer option: the one artefact you can never regenerate is a signing
key, and EAS keeps it off this laptop.

**Try it on a phone first.** Run the `mobile-test-build.yml` workflow; it leaves an
APK (`carthago-test.apk`), opened on an emulator first, that installs as "Carthago Test" beside the Play version
and needs no Expo account.

## What only you can do

These need an account or a credential, so they are yours — not something that
can or should be automated from this repo:

1. **An Expo account** — <https://expo.dev/signup>, free.
2. **A Google Play Console account** — <https://play.google.com/console>,
   **one-off $25**. Registration asks for identity verification and, for an
   individual account, a public contact address.
3. **`eas login`** on this machine, once.

Everything else below is already configured in `app.json` / `eas.json`.

## Build and submit

```bash
npm i -g eas-cli          # or npx eas-cli@latest <cmd>
cd mobile
eas login
eas build:configure       # links this project to your Expo account, writes the project id
eas build --platform android --profile production
```

The first production build asks to generate an Android Keystore — **say yes**.
EAS then holds it, and Google's Play App Signing holds the final app signing
key, so a lost laptop is not a lost app.

That emits an `.aab`. Getting it to Play has two routes, and for a **first**
release the manual one is preferable:

**Manual (recommended for release 1).** Create the app in the Play Console,
then upload the `.aab` yourself under Testing → Internal testing. Contrary to a
common belief, EAS *can* do a first submission — but doing it by hand means no
Google service-account key has to exist yet, you see exactly what is uploaded,
and there is one less credential in play the first time round.

**Automated (`eas submit`).** Worth setting up once releases become routine:

```bash
eas submit --platform android --latest
```

⚠️ This needs a **Google Service Account JSON key** — created in Google Cloud,
granted access in the Play Console, then uploaded to EAS. That file is a
credential with upload rights to your Play account: keep it out of this repo,
and never paste it into a chat (including with me).

`eas.json` deliberately submits to the **`internal` track as a `draft`** — it
does not go live to the public on the first push. Promote it in the Play Console
once you have looked at it. Change `submit.production.android.track` when you
actually want production.

## Versioning

`eas.json` sets `appVersionSource: "remote"` with `autoIncrement`, so **EAS owns
`versionCode`** and bumps it per build. The `versionCode: 1` in `app.json` is
only a seed. Play rejects a re-used `versionCode`, and hand-managing it across
two platforms is the usual way that happens.

Bump `expo.version` by hand for a user-visible release name (1.1.0 is the redesign).

## Trader status, due February 2027

Google wants every developer account to declare whether it is a trader, and says
it removes the profile and its apps otherwise. It is a legal statement about the
account's owner, so only the owner can make it: the banner at the top of the Console.

## The Play Data Safety form

Answer **"No, this app does not collect or share any user data."** That is
verifiable rather than aspirational:

| Question | Answer | Evidence |
|---|---|---|
| Data collected / shared | None | no analytics SDK in `package.json`; nothing in `src/` calls one |
| Permissions | `INTERNET` only | merged release manifest — `SYSTEM_ALERT_WINDOW`, `VIBRATE` and both legacy storage permissions are stripped via `android.blockedPermissions` in `app.json` |
| Accounts / login | None | no auth code exists |
| Local storage | On-device cache only, never uploaded | `src/api/use-resource.ts` (AsyncStorage) |
| Ads / IAP | None | no SDKs |
| Data deletion | Uninstall removes everything | nothing is held server-side about a user |

Privacy policy URL: **<https://carthago.app/privacy>** — its "The mobile app"
section describes exactly the above. Keep the two in step; a Data Safety answer
that contradicts the policy is a review rejection and, later, a takedown.

## Store listing

- **App name**: Carthago
- **Category**: Finance · **Content rating**: everyone · **Free**, no IAP
- **Feature graphic**: `assets/store/feature-graphic-tr.png` and `-en.png`
  (1024×500). Source `assets/store/feature-graphic.html`, which says how to
  render it.
- **Screenshots**: `assets/store/screenshots/tr/` and `en/`, five each,
  1080×2364, from the app's web build on the data of 2026-12-25. Upload each set
  to its own listing language. From a phone:
  `adb shell screencap -p /sdcard/x.png && adb pull /sdcard/x.png`

The listing has two languages, `en-US` (default) and `tr-TR`. This text and
these pictures went live with 1.1.0 on 2026-12-26. Send a changed listing
together with the build it describes, never ahead of it.

Doing it in the Console: unwrap the text below to one line per paragraph, give
the pictures unique names per language (the library is shared), upload them to
the asset library, then attach them slot by slot. The review step asks whether
to label assets as made with AI. The owner's answer for this set: no label (ten real
app screens, two covers drawn from our own HTML, no image model).

**Short description, Turkish:**

```
Türk bankacılık sektörü: 38 bankanın denetimli verileri, oranlar ve ekonomi.
```

**Full description, Turkish:**

```
Carthago, Türkiye bankacılık sektörünü bulgularıyla okutur. Her ekran, resmî
kaynaklardan hesaplanmış bir cümle, bir rakam ve bir grafikle açılır.

SEKTÖR
Kredi büyümesi, takipteki krediler, sermaye, net faiz marjı, özkaynak kârlılığı
ve kredi/mevduat oranı. Birine dokunun, başlık ve grafik ona geçsin.

BANKALAR
38 bankanın denetimli çeyreklik raporları. Bankaları istediğiniz göstergeye göre
sıralayın. Her bankanın emsalleri arasındaki yerini, medyana uzaklığını, kredi
aşamalarını ve KAP bildirimlerini görün.

EKONOMİ
On bir gösterge: enflasyon, politika faizi, büyüme, dolar kuru, rezervler, cari
denge, bütçe ve diğerleri.

HABERLER
Yalnızca resmî kaynaklar: KAP, TCMB, BDDK. Yürürlükteki düzenlemelerin, yapay
zekâ ile hazırlanmış ve kaynak belgeyi belirten özeti.

GİZLİLİK
Hesap yok, reklam yok, takip yok. Uygulama yalnızca internet izni ister.
Açtığınız ekranlar telefonunuzda saklanır ve bağlantı yokken de okunur.

Türkçe ve İngilizce. Koyu tema.

Carthago bir bilgi aracıdır, yatırım tavsiyesi değildir. BDDK, TCMB veya
herhangi bir bankayla bağlantısı yoktur.

Kaynaklar: BDDK, bankaların denetim raporları, TCMB EVDS, TÜİK, KAP.
Tüm veriler: https://carthago.app
```

**Short description, English:**

```
Türkiye's banking sector: audited data for 38 banks, key ratios and the economy.
```

**Full description, English:**

```
Carthago reads Türkiye's banking sector finding by finding. Each screen opens
with one sentence, one figure and one chart, computed from official sources.

SECTOR
Credit growth, non-performing loans, capital, net interest margin, return on
equity and loans to deposits. Tap one and the headline and chart follow.

BANKS
Audited quarterly filings for 38 banks. Rank them by the measure you choose. See
where each bank stands among its peers, how far it is from the median, its loan
stages and its KAP disclosures.

ECONOMY
Eleven indicators: inflation, the policy rate, growth, the dollar rate, reserves,
the current account, the budget and more.

NEWS
Official sources only: KAP, TCMB, BDDK. Plus a summary of the regulation in
force, written by an AI model, naming the source document of each rule.

PRIVACY
No account, no ads, no tracking. The app asks for one permission, internet
access. Screens you have opened are kept on your phone and can be read offline.

Turkish and English. Dark theme.

Carthago is an information tool, not investment advice. It is not affiliated
with BDDK, TCMB or any bank.

Sources: BDDK, banks' audit reports, TCMB EVDS, TÜİK, KAP.
All data: https://carthago.app
```

- **App icon**: `assets/store/store-icon-512.png` (512×512 exactly, opaque —
  Play renders alpha as black). Regenerate with `assets/store/make-app-icons.ps1`,
  which also emits the in-app icons. Both derive from
  `scripts/brand/carthago-app-icon-512.png` — a native-resolution export, not an
  upscale.

## Closed testing — the 12/14 rule

A **personal** Play developer account created after 2023-11-13 cannot publish to
production until it has run a **closed test with ≥12 testers opted in
continuously for 14 days**. Only then does "Apply for production access" unlock
on the Console dashboard. Organisation accounts and older personal accounts are
exempt.

What actually counts:

- **Opted in** = the tester followed the closed-track opt-in link and accepted
  it under the *same Google account* they use on the device. An invite that was
  sent but never accepted counts for nothing.
- **Continuously** = the 14-day clock restarts if the tester count drops below
  12. Recruit a couple of spares rather than exactly 12.
- **14 days** is elapsed time on the closed track, not time since upload — the
  clock starts when the twelfth tester is opted in, not when the build lands.
- Testers must be added to the **closed** track (`Testing → Closed testing`).
  The **internal** track — which `eas.json` targets by default — does *not*
  count towards this requirement. Internal is for you and a handful of people;
  it is the right place for a first smoke test, but promote the build to a
  closed track before starting the clock.

So the order is: upload → internal track, look at it yourself → promote to a
closed track → send the opt-in link → hold ≥12 for 14 days → apply.

### How this app is actually set up

Closed track **Alpha**, package `app.carthago.mobile`, release `3 (1.1.0)`,
approved within the hour on 2026-12-26 (before it `2 (1.0.0)`, 2026-07-31). The Console
showed the conditions for production access as met that day.
Testers are admitted by **Google Group** — `carthago-testers@googlegroups.com`,
set to *anyone on the web can join*, no approval step.

The Testers tab offers `Email lists` or `Google Groups` as **radio buttons**, so
it is one or the other, never both. Prefer the Group: on an email list you must
collect and add every tester's address by hand, which is a per-person round trip
and the reason listings on swap platforms sit half-filled. Migrating is
lossless — put the existing addresses in the Group first, then flip the radio;
the opted-in count does not move.

⚠️ **Switch before you reach 12, not after.** The 14-day clock only runs while
≥12 are opted in, so a switch today is free and a switch mid-count risks
restarting the fortnight.

⚠️ **A group member is not an opted-in tester.** Joining only makes someone
eligible; they must then open the opt-in link *on the phone*, signed in with the
account that phone uses, and accept — it should say "You are a tester". The two
numbers drift apart (7 group members vs 4 opted-in on 2026-07-31), and the one
that counts is the Console dashboard's *"N testers currently opted-in"*.

Recruiting channels in use: **Twelve Testers** (free dev-to-dev swap pool,
listing `twelvetesters.com/go/cms8vrhta0axko4236jzy2kvr`) and
**r/AndroidTest4Test**. Both are reciprocal — the cost is testing other people's
apps daily for the same fortnight, not money. Paid tester farms are deliberately
not used: Google's 2026 detection targets exactly that (emulator fingerprints,
zero battery decay across 14 days, failed Play Integrity attestation), and the
downside is a suspension bound to a verified identity that cannot be
re-registered.

## Before you submit — read this

**Upstream data terms.** The Yahoo-sourced market tape (BIST indices, FX, Brent,
gold) was **removed from the app and from `/api/app/v1`** precisely because a
store listing is a formal, publisher-named act of redistribution and Yahoo's
terms forbid it. The website still shows it. Do not add it back to the app.

The app's remaining sources — BRSA/BDDK filings and TCMB EVDS — are
attribution-licensed, which covers a free app. **Monetising** this app (ads,
paid tier, IAP) would need written permission from those upstreams first. See
`docs/PROJECT_STATE.md` § upstream data terms.

## Local release build (no EAS)

Only if you need an `.aab` without the cloud. Requires your own keystore, which
you must generate and back up yourself — lose it and you can never update the
listing:

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:JAVA_HOME    = "C:\Program Files\Android\Android Studio\jbr"
cd android; .\gradlew.bat bundleRelease -PreactNativeArchitectures=arm64-v8a
```

⚠️ Out of the box this signs with the **debug** keystore — the React Native
template's default — and Play rejects it. A real local release needs a
`signingConfigs.release` block, and because `android/` is regenerated by
`expo prebuild` that has to come from a config plugin, not a hand edit. EAS
avoids the whole problem, which is why it is the documented path.
