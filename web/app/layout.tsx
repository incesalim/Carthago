import { localizeMetadata } from "@/i18n/metadata";
import { getText } from "@/i18n/server";
import type { Metadata } from "next";
import { NextIntlClientProvider } from "next-intl";
import { getLocale } from "next-intl/server";
import { Familjen_Grotesk } from "next/font/google";
import "./globals.css";
import Nav from "./components/Nav";
import Beacon from "./components/Beacon";
import GoogleAnalytics from "./components/GoogleAnalytics";
import { RangeProvider } from "./components/range-context";
import { ThemeProvider } from "./components/ui/theme-provider";
import { Toaster } from "./components/ui/toaster";

// "Front Page" typography: Familjen Grotesk (variable, 400–700) is the only
// family — display, prose, labels and figures. globals.css maps --font-sans,
// --font-serif and --font-mono all to it; `font-mono` call sites keep their
// tabular figures. Chosen partly because it draws the lira sign: Instrument
// Sans has no U+20BA at all, and Schibsted Grotesk draws it as a barred "£".
// `latin-ext` carries ₺ and the Turkish letters.
const familjen = Familjen_Grotesk({
  variable: "--font-familjen",
  subsets: ["latin", "latin-ext"],
});

const pageMetadata: Metadata = {
  metadataBase: new URL("https://carthago.app"),
  title: {
    default: "Carthago · Turkish Banking Sector",
    // Brand first: a browser tab truncates to ~15 chars, so leading with the
    // page name made every tab read as a clipped "Turkish Banking Regu…".
    // The page name still follows for search results and shared links.
    template: "Carthago · %s",
  },
  description:
    "Carthago — Turkish banking sector & economy dashboard. BDDK monthly + weekly aggregates on Cloudflare D1.",
  openGraph: {
    type: "website",
    siteName: "Carthago",
    title: "Carthago · Turkish Banking Sector",
    description:
      "Turkish banking sector & economy dashboard — BDDK monthly + weekly aggregates, audited bank financials, and macro series.",
    url: "https://carthago.app",
    locale: "en_US",
  },
  twitter: {
    card: "summary_large_image",
    title: "Carthago · Turkish Banking Sector",
    description:
      "Turkish banking sector & economy dashboard — BDDK monthly + weekly aggregates, audited bank financials, and macro series.",
  },
};

export async function generateMetadata(): Promise<Metadata> {
  return localizeMetadata(pageMetadata);
}

// Site-wide structured data. Organization + WebSite give search engines an
// explicit identity for the site (name, publisher, canonical URL) instead of
// inferring it — the same signals that help URL-categorization vendors and
// improve how the site is represented in results.
const orgJsonLd = {
  "@context": "https://schema.org",
  "@type": "Organization",
  name: "Carthago",
  url: "https://carthago.app",
  description:
    "Data and analytics on the Turkish banking sector — audited BRSA bank financials, BDDK aggregates and macro context.",
  logo: "https://carthago.app/icon.png",
};

const siteJsonLd = {
  "@context": "https://schema.org",
  "@type": "WebSite",
  name: "Carthago · Turkish Banking Sector",
  url: "https://carthago.app",
  inLanguage: ["en", "tr"],
  about: "Turkish banking sector data and analytics",
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const tx = await getText();
  const locale = await getLocale();
  return (
    <html
      lang={locale}
      suppressHydrationWarning
      className={`${familjen.variable} h-full`}
    >
      {/* The page is white (`--card`); `--background` is the cool ground that
          analytical workspaces (the sector report) paint for themselves. */}
      <body className="min-h-full bg-card font-sans text-foreground antialiased">
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify({ ...orgJsonLd, description: tx(orgJsonLd.description) }) }}
        />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify({ ...siteJsonLd, name: tx(siteJsonLd.name), about: tx(siteJsonLd.about) }) }}
        />
        <NextIntlClientProvider locale={locale} messages={{}} timeZone="Europe/Istanbul">
        <ThemeProvider
          attribute="class"
          defaultTheme="system"
          enableSystem
          disableTransitionOnChange
        >
          <RangeProvider>
            {/* WCAG 2.4.1 Bypass Blocks. <Nav/> is the top bar plus the
                current section's page row, and it comes before the content in
                DOM order — without this, a keyboard or screen-reader user tabs
                through it on every page before reaching the page. Visually
                hidden until focused. */}
            <a
              href="#main"
              className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:border focus:border-border focus:bg-card focus:px-3 focus:py-2 focus:text-[13px] focus:font-medium focus:text-foreground focus:shadow-sheet"
            >{tx("Skip to content")}</a>
            <div className="flex min-h-full flex-col">
              <Nav />
              {/* Full-width page: no sheet, no rail. Each page sets its own
                  measure (`max-w-*` on its <main>), and a page that wants a
                  full-bleed band simply doesn't constrain that band.
                  NOT a <main> — every page renders its own, and nesting two
                  is invalid. This is just the skip target, focusable so the
                  jump moves the caret and not merely the scroll position. */}
              <div id="main" tabIndex={-1} className="min-w-0 flex-1 focus:outline-none">
                {children}
              </div>
            </div>
          </RangeProvider>
          <Toaster />
        </ThemeProvider>
        <Beacon />
        <GoogleAnalytics />
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
