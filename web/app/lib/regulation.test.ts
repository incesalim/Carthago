/**
 * Fixtures are the REAL strings from news_items in D1 (read 2026-07-12), not
 * invented prose. The parsers exist to survive the regulators' actual wording,
 * so the tests must be fed the regulators' actual wording.
 *
 * The most important test in this file is `unreadRules`: it pins the failure we
 * ship deliberately — the 23 May macroprudential release announces credit growth
 * limits and arrives WITHOUT its table, so the band must declare it missing
 * rather than quietly omit it.
 */
import { describe, expect, it } from "vitest";
import type { NewsItem } from "./news";
import {
  classifyInstrument,
  dedupeGazetteBoard,
  deriveCorridor,
  derivePolicyPath,
  deriveReserves,
  decisionLags,
  institutionOf,
  isBankInstitution,
  isInstrument,
  licences,
  meetingsHeld,
  parseBindingDate,
  parseBoardDecision,
  parseOvernight,
  parsePolicyRate,
  parseReserveChanges,
  parseGrowthCaps,
  parseCapChanges,
  capChanges,
  capTimelines,
  capAt,
  deriveGrowthCaps,
  parseTerminated,
  rateChanges,
  reserveCellLabel,
  unreadRules,
} from "./regulation";

// ── real bodies, verbatim from D1 ────────────────────────────────────────────

const MPC_HOLD =
  "Yaşar Fatih Karahan (Governor), Hatice Karahan, Fatma Özkul, Gazi İshak Kara.\n\n" +
  "The Monetary Policy Committee (the Committee) has decided to keep the policy rate " +
  "(the one-week repo auction rate) at 37 percent. The Committee has also maintained the " +
  "Central Bank overnight lending rate and the overnight borrowing rate at 40 percent and " +
  "35.5 percent, respectively.\n\nThe underlying trend of inflation…";

const MPC_CUT =
  "The Committee has decided to reduce the policy rate (the one-week repo auction rate) " +
  "from 38 percent to 37 percent. The Committee has also lowered the Central Bank " +
  "overnight lending rate and the overnight borrowing rate at 40 percent and 35.5 percent, " +
  "respectively.";

const MPC_2022 =
  "The Committee has decided to keep the policy rate (one-week repo auction rate) " +
  "constant at 14 percent.\n\nThe new variants and increasing…";

/** 2026-07-01 — the ONE recent macropru release that ships its table. */
const MACROPRU_WITH_TABLE =
  "The Central Bank of the Republic of Türkiye has decided to take the following " +
  "simplification steps to strengthen macrofinancial stability and support the monetary " +
  "transmission mechanism:\n\n" +
  "- The additional Turkish lira reserve requirement ratio for FX deposits/participation " +
  "funds, which was introduced in 2023 and is currently applied at 2.5%, has been terminated.\n" +
  "- Reserve requirement ratios applied to foreign currency deposits/participation funds " +
  "have been revised as follows:\n\n" +
  "| Foreign currency deposits/participation funds | Previous Ratio | New Ratio |\n" +
  "| --- | --- | --- |\n" +
  "| Demand deposits and deposits with maturities up to 1 month | 30% | 32% |\n" +
  "| With longer maturities | 26% | 28% |\n\n" +
  "The reserve requirements according to new ratios will be maintained on July 17, 2026.\n\n" +
  "For further information, please send an e-mail to basin@tcmb.gov.tr.";

/** 2026-05-23 — credit growth limits, and the table is simply NOT THERE (342 chars). */
const MACROPRU_NO_TABLE =
  "In view of loan growth developments, the Central Bank of the Republic of Türkiye has " +
  "introduced the following changes in the reserve requirements practice to support the " +
  "tight monetary policy stance and strengthen macrofinancial stability.\n\n" +
  "Growth Limits (For Eight Weeks)\n\n" +
  "For further information, please send an e-mail to basin@tcmb.gov.tr.";

function item(p: Partial<NewsItem> & { title: string; published_at: string }): NewsItem {
  return {
    source: "tcmb",
    external_id: p.title,
    ticker: null,
    category: null,
    summary: null,
    url: "https://tcmb.gov.tr/x",
    language: "en",
    body_text: null,
    ...p,
  } as NewsItem;
}

// ── classification ──────────────────────────────────────────────────────────

describe("classifyInstrument", () => {
  it("counts rate decisions and rule changes as instruments", () => {
    expect(classifyInstrument({ source: "tcmb", title: "Press Release on Interest Rates" })).toBe("rate");
    expect(classifyInstrument({ source: "tcmb", title: "Press Release on Macroprudential Framework" })).toBe("rule");
    expect(
      classifyInstrument({ source: "bddk", title: "(12.03.2026 - 11428) Siemens Finansman A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı" }),
    ).toBe("board");
  });

  // The regression set: every one of these was counted as a "regulatory
  // instrument" by the page this replaces. The SSL certificate was its
  // headline "Latest decision".
  it("does NOT count housekeeping as regulation", () => {
    const noise = [
      "Press Release on the Replacement of the SSL Certificate of the CBRT Website",
      "Central Bank of the Republic of Türkiye and Hong Kong Monetary Authority Sign Memorandum of Understanding",
      "BDDK Bankacılık ve Finansal Piyasalar Dergisinin 39. sayısı yayımlanmıştır.",
      "Mart 2026 dönemi Üçer Aylık Temel Göstergeler yayımlanmıştır.",
      "Summary of the Monetary Policy Committee Meeting",
      "Press Release on Inflation Report 2026-II Briefing on May 14, 2026",
    ];
    for (const title of noise) {
      const kind = classifyInstrument({ source: "tcmb", title });
      expect(kind, title).toBe("other");
      expect(isInstrument(kind), title).toBe(false);
    }
  });

  it("keeps 'unclassified' as a real state rather than guessing", () => {
    expect(classifyInstrument({ source: "tcmb", title: "Press Release on Something Entirely New" })).toBe(
      "unclassified",
    );
  });
});

// ── the corridor ────────────────────────────────────────────────────────────

describe("policy corridor", () => {
  it("parses the hold phrasing", () => {
    expect(parsePolicyRate(MPC_HOLD)).toBe(37);
    expect(parseOvernight(MPC_HOLD)).toEqual({ lending: 40, borrowing: 35.5 });
  });

  it("parses the change phrasing — taking the NEW rate, not the old one", () => {
    expect(parsePolicyRate(MPC_CUT)).toBe(37); // "from 38 percent to 37 percent"
  });

  // REGRESSION. Bounding the match with [^.] to "stay in the sentence" looks
  // right and is a trap: 39.5 contains a full stop, so the match dies at the
  // decimal. It silently dropped 8 of 48 decisions — including 43→40.5,
  // 40.5→39.5, 42.5→46 and 8.5→15, five of the cycle's biggest moves.
  it("survives a DECIMAL in the old rate — the bug that ate a third of the cycle", () => {
    const cases: [string, number][] = [
      ["…decided to reduce the policy rate (the one-week repo auction rate) from 39.5 percent to 38 percent.", 38],
      ["…to reduce the policy rate (the one-week repo auction rate) from 40.5 percent to 39.5 percent.", 39.5],
      ["…to increase the policy rate (the one-week repo auction rate) from 42.5 percent to 46 percent.", 46],
      ["…to increase the policy rate (the one-week repo auction rate) from 8.5 percent to 15 percent.", 15],
      ["…to reduce the policy rate (one-week repo auction rate) from 10.5 percent to 9 percent. The weakening effects…", 9],
    ];
    for (const [body, expected] of cases) {
      expect(parsePolicyRate(`The Committee has decided ${body}`), body).toBe(expected);
    }
  });

  it("parses the 2022 'constant at' phrasing", () => {
    expect(parsePolicyRate(MPC_2022)).toBe(14);
  });

  it("returns null rather than a stale value when it cannot read the release", () => {
    expect(parsePolicyRate("The Committee met and discussed the outlook.")).toBeNull();
    expect(parseOvernight("The Committee met.")).toBeNull();
  });

  it("takes the corridor from the most recent readable rate decision", () => {
    const c = deriveCorridor([
      item({ title: "Press Release on Interest Rates", published_at: "2026-06-11", body_text: MPC_HOLD }),
      item({ title: "Press Release on Interest Rates", published_at: "2026-01-22", body_text: MPC_CUT }),
    ]);
    expect(c?.policy).toBe(37);
    expect(c?.lending).toBe(40);
    expect(c?.borrowing).toBe(35.5);
    expect(c?.decidedAt).toBe("2026-06-11");
  });
});

describe("policy path", () => {
  const items = [
    item({ title: "Press Release on Interest Rates", published_at: "2026-01-22", body_text: MPC_CUT }),
    item({ title: "Press Release on Interest Rates", published_at: "2026-06-11", body_text: MPC_HOLD }),
    item({ title: "Press Release on Interest Rates", published_at: "2022-01-20", body_text: MPC_2022 }),
    item({ title: "Summary of the Monetary Policy Committee Meeting", published_at: "2026-06-18", body_text: MPC_HOLD }),
  ];

  it("is sorted, and ignores the meeting SUMMARY (comms, not a decision)", () => {
    const path = derivePolicyPath(items);
    expect(path.map((p) => p.date)).toEqual(["2022-01-20", "2026-01-22", "2026-06-11"]);
  });

  it("counts holds since the last change", () => {
    // 14 → 37 (change) → 37 (hold) = one meeting held at the current rate
    expect(meetingsHeld(derivePolicyPath(items))).toBe(1);
    expect(rateChanges(derivePolicyPath(items)).map((p) => p.rate)).toEqual([14, 37]);
  });
});

// ── reserve ratios, and the rules we cannot read ────────────────────────────

describe("reserve requirements", () => {
  it("reads the before/after table, and keeps the header's currency with each row", () => {
    const group = "Foreign currency deposits/participation funds";
    expect(parseReserveChanges(MACROPRU_WITH_TABLE)).toEqual([
      { label: "Demand deposits and deposits with maturities up to 1 month", group, prev: 30, next: 32 },
      { label: "With longer maturities", group, prev: 26, next: 28 },
    ]);
  });

  it("treats a terminated ratio as a rule change", () => {
    const t = parseTerminated(MACROPRU_WITH_TABLE);
    expect(t).toHaveLength(1);
    expect(t[0].was).toBe(2.5);
  });

  it("reads the date the ratios start binding", () => {
    expect(parseBindingDate(MACROPRU_WITH_TABLE)).toBe("2026-07-17");
  });

  it("returns null when the release states no binding date — it does not invent one", () => {
    expect(parseBindingDate(MACROPRU_NO_TABLE)).toBeNull();
  });

  // THE CORE HONESTY TEST. TCMB ships most macropru releases without a table
  // (10 of the last 12). A band that silently omits an in-force rule is the
  // exact failure this page exists to attack.
  it("finds NOTHING in the 23 May growth-limits release — because there is nothing there", () => {
    expect(parseReserveChanges(MACROPRU_NO_TABLE)).toEqual([]);
    expect(parseTerminated(MACROPRU_NO_TABLE)).toEqual([]);
  });

  it("reports that release as an UNREAD RULE rather than dropping it", () => {
    const items = [
      item({ title: "Press Release on Macroprudential Framework", published_at: "2026-07-01", body_text: MACROPRU_WITH_TABLE }),
      item({ title: "Press Release on Macroprudential Framework", published_at: "2026-05-23", body_text: MACROPRU_NO_TABLE }),
    ];
    const unread = unreadRules(items, "2026-07-12");
    expect(unread).toHaveLength(1);
    expect(unread[0].publishedAt).toBe("2026-05-23");
    expect(unread[0].bodyLength).toBeLessThan(600); // the tell: the table is gone

    // …and the readable one still sets the regime.
    const state = deriveReserves(items);
    expect(state?.changes).toHaveLength(2);
    expect(state?.bindsOn).toBe("2026-07-17");
    expect(state?.terminated[0].was).toBe(2.5);
  });
});

// ── the clock ───────────────────────────────────────────────────────────────

describe("board decisions", () => {
  it("parses the decision date and number out of the title", () => {
    const d = parseBoardDecision(
      "(12.03.2026 - 11428) Siemens Finansman A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı",
    );
    expect(d).toMatchObject({ decidedAt: "2026-03-12", decisionNo: 11428 });
    expect(d?.subject).toMatch(/^Siemens Finansman/);
  });

  it("returns null for the 570 of 603 titles that carry no prefix", () => {
    expect(parseBoardDecision("Mart 2026 dönemi Üçer Aylık Temel Göstergeler yayımlanmıştır.")).toBeNull();
  });

  // Enpara: decided 2024-08-15, reached the feed 2026-03-06. The page this
  // replaces would file that under "March 2026".
  it("measures the lag between the decision and its publication", () => {
    const rows = decisionLags([
      item({
        source: "bddk",
        title: "(15.08.2024 - 10945) Enpara Bank A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı",
        published_at: "2026-03-06",
      }),
    ]);
    expect(rows).toHaveLength(1);
    expect(rows[0].decidedAt).toBe("2024-08-15");
    expect(rows[0].lagDays).toBe(568);
  });
});

describe("licensing register", () => {
  const lags = decisionLags([
    item({
      source: "bddk",
      title: "(15.08.2024 - 10945) Enpara Bank A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı",
      published_at: "2026-03-06",
    }),
    item({
      source: "bddk",
      title: "(31.10.2024 - 10979) FUPS Bank A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı",
      published_at: "2026-03-06",
    }),
  ]);
  const banks = [
    { ticker: "ENPARA", name: "Enpara Bank" },
    { ticker: "AKBNK", name: "Akbank" },
  ];

  it("pulls the institution out of the decision subject", () => {
    expect(institutionOf("Enpara Bank A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı")).toBe(
      "Enpara Bank",
    );
  });

  it("matches a licensed bank we cover, and flags one we do not", () => {
    const rows = licences(lags, banks);
    expect(rows).toHaveLength(2);

    const enpara = rows.find((r) => r.institution.startsWith("Enpara"));
    expect(enpara?.ticker).toBe("ENPARA");
    expect(enpara?.decision.lagDays).toBe(568);

    // FUPS is absent from `banks` ON PURPOSE (licensed Oct-2024, zero reports
    // filed). The detector must surface it — the caller decides gap vs watch.
    const fups = rows.find((r) => r.institution.startsWith("FUPS"));
    expect(fups?.ticker).toBeNull();
  });

  it("needs no alias for a bank it has never seen — an unmatched name IS the signal", () => {
    const rows = licences(lags, [{ ticker: "AKBNK", name: "Akbank" }]);
    expect(rows.every((r) => r.ticker === null)).toBe(true);
  });

  // BDDK licenses banks, leasing houses, factoring firms, asset managers and
  // e-money issuers from ONE numbered sequence. Without this filter the
  // "licensed but not covered" flag fires on Real Varlık Yönetim and Pratik
  // Finansman — institutions that will never be in the bank universe because
  // they are not banks. A flag that cries wolf 21 times is worse than no flag.
  it("keeps NON-BANKS out of the bank register", () => {
    expect(isBankInstitution("Enpara Bank")).toBe(true);
    expect(isBankInstitution("Marin Yatırım Bankası")).toBe(true);
    expect(isBankInstitution("Adil Katılım Bankası")).toBe(true);
    expect(isBankInstitution("Ziraat Dinamik Banka")).toBe(true);

    expect(isBankInstitution("Real Varlık Yönetim")).toBe(false);
    expect(isBankInstitution("Pratik Finansman")).toBe(false);
    expect(isBankInstitution("Tuna Faktoring")).toBe(false);
    expect(isBankInstitution("Ziraat Finansal Kiralama")).toBe(false);
    expect(isBankInstitution("Parolapara Elektronik Para ve Ödeme Hizmetleri")).toBe(false);

    const mixed = decisionLags([
      item({
        source: "bddk",
        title: "(13.06.2025 - 11226) Galata Varlık Yönetim A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı",
        published_at: "2026-03-13",
      }),
      item({
        source: "bddk",
        title: "(26.02.2026 - 11424) İktisat Katılım Bankası A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı",
        published_at: "2026-03-18",
      }),
    ]);
    const rows = licences(mixed, banks);
    expect(rows).toHaveLength(1);
    expect(rows[0].institution).toMatch(/İktisat/);
  });

  // A permission to ESTABLISH a bank is not a licence to OPERATE one, and a
  // revocation is neither. The first cut labelled all three "operating licence
  // granted", which is simply false for two of them.
  it("tells the three kinds of licensing decision apart", () => {
    const rows = licences(
      decisionLags([
        item({
          source: "bddk",
          title: "(12.03.2026 - 11432) Fuzul Katılım Bankası A.Ş. ünvanlı bir katılım bankası kurulmasına izin verilmesi",
          published_at: "2026-03-18",
        }),
        item({
          source: "bddk",
          title: "(12.03.2026 - 11433) SLM Yatırım Bankası A.Ş.'nin kuruluş izninin iptaline ilişkin Kurul Kararı",
          published_at: "2026-03-18",
        }),
        item({
          source: "bddk",
          title: "(26.02.2026 - 11424) İktisat Katılım Bankası A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı",
          published_at: "2026-03-18",
        }),
      ]),
      [],
    );
    const byNo = new Map(rows.map((r) => [r.decision.decisionNo, r.kind]));
    expect(byNo.get(11432)).toBe("establishment");
    expect(byNo.get(11433)).toBe("revocation");
    expect(byNo.get(11424)).toBe("operating");
  });
});

describe("reserve cell labels", () => {
  // "Demand deposits … up to 1 month" alone reads as a LIRA ratio. It is not
  // one — the table's header says foreign currency, and the label must too.
  it("carries the currency from the table header into the cell label", () => {
    const [short, long] = parseReserveChanges(MACROPRU_WITH_TABLE);
    expect(reserveCellLabel(short)).toBe("FX deposits · ≤1 month");
    expect(reserveCellLabel(long)).toBe("FX deposits · longer maturities");
  });
});

// ── loan growth caps ─────────────────────────────────────────────────────────

// Verbatim from the 18 Jun 2026 MPC Summary (ANO2026-24), which we hold in full.
// The macroprudential release that SET these caps ships no table — we hold 342
// characters of it. The summary is the only machine-readable statement of them.
const MPC_SUMMARY_CAPS = [
  "5. Consumer inflation was 45.9%.",
  "6. In view of loan growth developments, the Central Bank of the Republic of Türkiye (CBRT) " +
    "introduced changes to the reserve requirement regulation on May 23 to support the tight " +
    "monetary stance and strengthen macro financial stability. Accordingly, growth limits imposed " +
    "for eight-week periods were reduced from 4% to 3% in general purpose and vehicle loans " +
    "extended to consumers, from 2% to 1% in overdraft account limits extended to consumers, " +
    "from 5% to 4.5% in Turkish lira loans extended to SMEs, and from 3% to 2% in Turkish lira " +
    "loans extended to non-SME enterprises.",
  "7. The gross international reserves rose from 12% to 15% of GDP over the period.",
].join("\n\n");

describe("loan growth caps", () => {
  it("reads all four caps out of the summary's prose", () => {
    expect(parseGrowthCaps(MPC_SUMMARY_CAPS)).toEqual([
      { label: "General-purpose & vehicle", prev: 4, next: 3 },
      { label: "Consumer overdraft", prev: 2, next: 1 },
      { label: "TL loans to SMEs", prev: 5, next: 4.5 },
      { label: "TL loans to non-SMEs", prev: 3, next: 2 },
    ]);
  });

  // The summary is 8,000 characters of macro prose. "from 12% to 15% of GDP" is
  // in the very next paragraph, and a loose regex would call it a loan cap.
  // REGRESSION, and the second time this exact trap has bitten: bounding the
  // search with [^.] to "stay in the sentence" dies at the decimal in 4.5%, and
  // silently returns TWO caps instead of four.
  it("survives the decimal in 4.5% — returns four caps, not two", () => {
    expect(parseGrowthCaps(MPC_SUMMARY_CAPS)).toHaveLength(4);
  });

  it("does not mistake unrelated prose for a cap", () => {
    const caps = parseGrowthCaps(MPC_SUMMARY_CAPS);
    expect(caps.some((c) => c.next === 15)).toBe(false);
    expect(parseGrowthCaps("Reserves rose from 12% to 15% of GDP.")).toEqual([]);
    expect(parseGrowthCaps(null)).toEqual([]);
  });

  // This is what hid the caps for three design iterations: the document that
  // states them was classified as comms.
  it("classifies the MPC Summary as a RULE when it carries the caps", () => {
    expect(
      classifyInstrument({
        source: "tcmb",
        title: "Summary of the Monetary Policy Committee Meeting",
        body_text: MPC_SUMMARY_CAPS,
      }),
    ).toBe("rule");
  });

  it("still treats a Summary WITHOUT caps as comms", () => {
    expect(
      classifyInstrument({
        source: "tcmb",
        title: "Summary of the Monetary Policy Committee Meeting",
        body_text: "The Committee reviewed the inflation outlook.",
      }),
    ).toBe("other");
  });
});

// ── cap changes across documents (bodies verbatim from D1, read 2026-12-12) ──
const doc = (published_at: string, title: string, body_text: string): NewsItem =>
  ({ source: "tcmb", external_id: published_at, published_at, ticker: null, category: null, title, summary: null, url: `https://tcmb.example/${published_at.slice(0, 10)}`, language: "en", body_text }) as unknown as NewsItem;

const PR_2026_01_31 = doc("2026-01-31T00:00:00+00:00", "Press Release on Macroprudential Framework",
  "Taking into account the developments in foreign currency loans and overdraft accounts, the Central Bank of the Republic of Türkiye has made the following changes in the reserve requirement practice to support the tight monetary policy stance and strengthen macro financial stability:\n\n- The eight-week growth limit for foreign currency loans has been reduced to 0.5% from 1%,\n- An eight-week growth limit of 2% has been introduced for overdraft account limits allocated to consumers.\n\nFor further information, please send an e-mail to basin@tcmb.gov.tr.");
const PR_2026_05_23 = doc("2026-05-23T00:00:00+00:00", "Press Release on Macroprudential Framework",
  "In view of loan growth developments, the Central Bank of the Republic of Türkiye has introduced the following changes in the reserve requirements practice to support the tight monetary policy stance and strengthen macrofinancial stability.\n\n| Growth Limits (For Eight Weeks) | Former Ratio | New Ratio |\n| --- | --- | --- |\n| General purpose loans extended to consumers | 4% | 3% |\n| Vehicle loans extended to consumers | 4% | 3% |\n| Overdraft account limits extended to consumers | 2% | 1% |\n| Turkish lira loans extended to SMEs | 5% | 4.5% |\n| Turkish lira loans extended to non-SME enterprises | 3% | 2% |\n\nFor further information, please send an e-mail to basin@tcmb.gov.tr.");
const SUMMARY_2026_06_18 = doc("2026-06-18T00:00:00+00:00", "Summary of the Monetary Policy Committee Meeting", MPC_SUMMARY_CAPS);
const PR_2026_10_01 = doc("2026-10-01T00:00:00+00:00", "Press Release on Macroprudential Framework",
  "The Central Bank of the Republic of Türkiye has made the following changes in the reserve requirement practice to support macrofinancial stability and banks’ liquidity management.\n\n- The growth limit for SME loans has been raised from 4.5% to 5%.\n- The ratios for maintaining TRY required reserves in blocked accounts have been lowered.");
const SUMMARY_2026_10_30 = doc("2026-10-30T00:00:00+00:00", "Summary of the Monetary Policy Committee Meeting",
  "6. To support macrofinancial stability and banks’ liquidity management, the Central Bank of the Republic of Türkiye (CBRT) has made changes to the reserve requirement framework based on loan growth. Accordingly, the exemptions from growth limits for general-purpose loans and FX loans have been revised, and the eight-week growth limit for SME loans has been raised from 4.5% to 5%.\n\n7. The gross international reserves of the CBRT have decreased by USD 9.6 billion.");
const PR_2026_11_11 = doc("2026-11-11T00:00:00+00:00", "Press Release on Macroprudential Framework",
  "The Central Bank of the Republic of Türkiye has made the following changes in the reserve requirement framework to support macrofinancial stability and the monetary transmission mechanism.\n\n- The CBRT has decided to provide remuneration in Turkish lira for required reserves.\n- Loan growth limits have been changed as follows.\n\n| Growth Limits (For Eight Weeks) | Former Ratio | New Ratio |\n| --- | --- | --- |\n| General purpose loans extended to consumers | 3% | 3.5% |\n| Vehicle loans extended to consumers | 3% | 3.5% |\n| Turkish lira loans extended to SMEs | 5% | 5.5% |\n| Turkish lira loans extended to non-SME enterprises | 2% | 2.5% |\n\nFor further information, please send an e-mail to basin@tcmb.gov.tr.");
const PRE_REGIME = doc("2025-03-01T00:00:00+00:00", "Press Release on Macroprudential Framework",
  "- The growth limit for foreign currency loans has been reduced from 1% to 0.5%.");
const FEED = [PR_2026_11_11, SUMMARY_2026_10_30, PR_2026_10_01, SUMMARY_2026_06_18, PR_2026_05_23, PR_2026_01_31, PRE_REGIME];

describe("loan growth caps across documents", () => {
  it("reads the press release table, including the 4.5% decimal", () => {
    const c = parseCapChanges(PR_2026_05_23);
    expect(c.map((x) => [x.key, x.prev, x.next])).toEqual([
      ["gpl", 4, 3], ["vehicle", 4, 3], ["overdraft", 2, 1], ["sme", 5, 4.5], ["nonsme", 3, 2],
    ]);
  });

  it("reads bullets in both word orders and an introduced cap", () => {
    expect(parseCapChanges(PR_2026_01_31).map((x) => [x.key, x.prev, x.next])).toEqual([
      ["fx", 1, 0.5], ["overdraft", null, 2],
    ]);
    expect(parseCapChanges(PR_2026_10_01).map((x) => [x.key, x.prev, x.next])).toEqual([["sme", 4.5, 5]]);
  });

  it("does not read a revised exemption as a cap", () => {
    expect(parseCapChanges(SUMMARY_2026_10_30).map((x) => x.key)).toEqual(["sme"]);
  });

  it("drops the summary's restatement of a release and the pre-regime caps", () => {
    const changes = capChanges(FEED);
    expect(changes.filter((c) => c.key === "sme").map((c) => [c.date, c.next])).toEqual([
      ["2026-05-23", 4.5], ["2026-10-01", 5], ["2026-11-11", 5.5],
    ]);
    expect(changes.some((c) => c.date < "2025-08-15")).toBe(false);
  });

  // REGRESSION: the page read caps only from the latest document restating all
  // four in prose, and kept June's caps after the November table raised them.
  it("states the caps in force after the November 2026 table", () => {
    const caps = deriveGrowthCaps(FEED)!;
    expect(caps.decidedAt).toBe("2026-11-11");
    expect(caps.caps.map(({ label, prev, next }) => ({ label, prev, next }))).toEqual([
      { label: "General-purpose & vehicle", prev: 3, next: 3.5 },
      { label: "Consumer overdraft", prev: 2, next: 1 },
      { label: "TL loans to SMEs", prev: 5, next: 5.5 },
      { label: "TL loans to non-SMEs", prev: 2, next: 2.5 },
      { label: "FX loans", prev: 1, next: 0.5 },
    ]);
    // The merged row stands for both caps, for the model check (rule-reads.ts).
    expect(caps.caps[0]).toMatchObject({ keys: ["gpl", "vehicle"], since: "2026-11-11" });
  });

  it("backs each cap to the regime start with the former ratio it replaced", () => {
    const t = capTimelines(capChanges(FEED));
    expect(capAt(t.get("gpl"), "2025-09-05")).toBe(4);
    expect(capAt(t.get("gpl"), "2026-06-05")).toBe(3);
    expect(capAt(t.get("gpl"), "2026-12-04")).toBe(3.5);
    expect(capAt(t.get("fx"), "2025-12-26")).toBe(1);
    expect(capAt(t.get("overdraft"), "2025-12-26")).toBeNull();
  });
});

// ── Turkish source (2026-12-19) ──────────────────────────────────────────────
// The lane reads TCMB's Turkish site: the regulator's original text. These are
// TCMB's Turkish bodies verbatim (tcmb.gov.tr, read 2026-12-19). Before the
// switch every Turkish parser was run against the English one over all 297
// releases since 2022: policy path, corridor, reserves and the 8-week caps
// came out identical.

const TR_RATE_CUT =
  "Para Politikası Kurulu (Kurul), politika faizi olan bir hafta vadeli repo ihale faiz oranının " +
  "yüzde 37’den yüzde 36’ya indirilmesine karar vermiştir. Kurul, Merkez Bankası gecelik vadede borç " +
  "verme faiz oranını yüzde 40’tan yüzde 39’a, gecelik vadede borçlanma faiz oranını ise yüzde " +
  "35,5’ten yüzde 34,5’e indirmiştir.";
const TR_RATE_HOLD =
  "Para Politikası Kurulu (Kurul), politika faizi olan bir hafta vadeli repo ihale faiz oranının " +
  "yüzde 36’da sabit tutulmasına karar vermiştir. Kurul, Merkez Bankası gecelik vadede borç verme faiz " +
  "oranını yüzde 39’da, gecelik vadede borçlanma faiz oranını ise yüzde 34,5’te sabit tutmuştur.";
/** 2025-03-20 interim meeting: accusative "oranını … sabit tutmuştur". */
const TR_RATE_INTERIM =
  "Bu doğrultuda Kurul, Merkez Bankası gecelik vadede borç verme faiz oranının yüzde 46’ya " +
  "yükseltilmesine karar vermiştir. Politika faizi olan bir hafta vadeli repo ihale faiz oranını " +
  "yüzde 42,5’te, Merkez Bankası gecelik vadede borçlanma faiz oranını ise yüzde 41’de sabit tutmuştur.";
const TR_RESERVES =
  "Türkiye Cumhuriyet Merkez Bankası makrofinansal istikrarı güçlendirmek ve parasal aktarım " +
  "mekanizmasını desteklemek amacıyla aşağıdaki sadeleşme adımlarının atılmasına karar vermiştir.\n\n" +
  "- 2023 yılında yürürlüğe alınan ve mevcut durumda yüzde 2,5 oranında uygulanan döviz cinsinden " +
  "mevduat/katılım fonu için Türk lirası cinsinden ilave zorunlu karşılık tesisi uygulaması " +
  "yürürlükten kaldırılmıştır.\n" +
  "- Yabancı para mevduat/katılım fonuna uygulanan zorunlu karşılık oranları ise aşağıdaki şekilde " +
  "değiştirilmiştir.\n\n" +
  "| Yabancı para mevduat/katılım fonu | Önceki Oran | Yeni Oran |\n" +
  "| --- | --- | --- |\n" +
  "| Vadesiz ve 1 aya kadar vadeli | %30 | %32 |\n" +
  "| Daha uzun vadeli | %26 | %28 |\n\n" +
  "Yeni oranlar üzerinden zorunlu karşılık tesisi 17 Temmuz 2026 tarihinde yapılacaktır.";
const TR_CAPS_TABLE =
  "- Kredi büyüme sınırları aşağıdaki şekilde değiştirilmiştir.\n\n" +
  "| Büyüme Sınırları (Sekiz Haftalık) | Önceki Oran | Yeni Oran |\n" +
  "| --- | --- | --- |\n" +
  "| Tüketicilere kullandırılan ihtiyaç kredileri | %3 | %3,5 |\n" +
  "| Tüketicilere kullandırılan taşıt kredileri | %3 | %3,5 |\n" +
  "| KOBİ’lere kullandırılan Türk lirası krediler | %5 | %5,5 |\n" +
  "| KOBİ dışı işletmelere kullandırılan Türk lirası krediler | %2 | %2,5 |\n";
const TR_CAPS_PROSE =
  "- Yabancı para kredilerde sekiz haftalık dönemler için yüzde 1 olan büyüme sınırı yüzde 0,5’e " +
  "düşürülmüştür.\n- Tüketicilere tahsis edilen kredili mevduat hesabı limitlerine büyüme sınırı " +
  "getirilerek sekiz haftalık dönemler için büyüme sınırı yüzde 2 olarak belirlenmiştir.";
/** Before the 8-week regime the cap was monthly. */
const TR_CAPS_MONTHLY =
  "- Yabancı para ticari krediler için yüzde 1,5 olan aylık büyüme sınırı yüzde 1’e indirilmiştir.\n" +
  "- Türk lirası ticari kredilerde yüzde 2 olan aylık büyüme sınırı aşağıdaki şekilde farklılaştırılmıştır:";
/** MPC summary run-on sentence; TCMB drops the last clause's second "yüzde". */
const TR_SUMMARY_CAPS =
  "Bu kapsamda, sekiz haftalık dönemler için uygulanan büyüme sınırları; tüketicilere kullandırılan " +
  "ihtiyaç kredileri ile taşıt kredilerinde yüzde 4’ten yüzde 3’e, tüketicilere tahsis edilen kredili " +
  "mevduat hesabı limitlerinde yüzde 2’den yüzde 1’e, KOBİ’lere kullandırılan Türk lirası kredilerde " +
  "yüzde 5’ten yüzde 4,5’a, KOBİ dışı işletmelere kullandırılan Türk lirası kredilerde yüzde 3’ten " +
  "2’ye indirilmiştir.";

describe("Turkish TCMB bodies", () => {
  it("reads the policy rate and the corridor, moves and holds", () => {
    expect(parsePolicyRate(TR_RATE_CUT)).toBe(36);
    expect(parseOvernight(TR_RATE_CUT)).toEqual({ lending: 39, borrowing: 34.5 });
    expect(parsePolicyRate(TR_RATE_HOLD)).toBe(36);
    expect(parseOvernight(TR_RATE_HOLD)).toEqual({ lending: 39, borrowing: 34.5 });
    expect(parsePolicyRate(TR_RATE_INTERIM)).toBe(42.5);
  });

  it("reads the reserve table, the terminated ratio and the binding date", () => {
    const changes = parseReserveChanges(TR_RESERVES);
    expect(changes.map((c) => [reserveCellLabel(c), c.prev, c.next])).toEqual([
      ["FX deposits · ≤1 month", 30, 32],
      ["FX deposits · longer maturities", 26, 28],
    ]);
    expect(parseTerminated(TR_RESERVES).map((t) => t.was)).toEqual([2.5]);
    expect(parseBindingDate(TR_RESERVES)).toBe("2026-07-17");
  });

  it("does not read a loan-cap table as reserve ratios", () => {
    expect(parseReserveChanges(TR_CAPS_TABLE)).toEqual([]);
  });

  it("labels 2024's header-less lira rows the same in both languages", () => {
    const tr = { group: "", label: "Kısa vadeli TL mevduat 1", prev: 15, next: 17 };
    const en = { group: "", label: "Short-term TRY deposits 1", prev: 15, next: 17 };
    expect(reserveCellLabel(tr)).toBe("TL deposits · short-term");
    expect(reserveCellLabel(en)).toBe("TL deposits · short-term");
  });

  const at = (body: string, date = "2026-11-11T00:00:00Z") =>
    parseCapChanges({ published_at: date, url: "u", title: "t", body_text: body }).map((c) => [c.key, c.prev, c.next]);

  it("reads the 8-week cap table, prose, introduced and monthly forms", () => {
    expect(at(TR_CAPS_TABLE)).toEqual([
      ["gpl", 3, 3.5], ["vehicle", 3, 3.5], ["sme", 5, 5.5], ["nonsme", 2, 2.5],
    ]);
    expect(at(TR_CAPS_PROSE)).toEqual([["fx", 1, 0.5], ["overdraft", null, 2]]);
    // The lira clause sets no single new figure, so it reads nothing.
    expect(at(TR_CAPS_MONTHLY)).toEqual([["fx", 1.5, 1]]);
  });

  it("reads the MPC summary's run-on cap sentence", () => {
    expect(parseGrowthCaps(TR_SUMMARY_CAPS)).toEqual([
      { label: "General-purpose & vehicle", prev: 4, next: 3 },
      { label: "Consumer overdraft", prev: 2, next: 1 },
      { label: "TL loans to SMEs", prev: 5, next: 4.5 },
      { label: "TL loans to non-SMEs", prev: 3, next: 2 },
    ]);
  });

  it("classifies Turkish titles", () => {
    const k = (title: string, body_text: string | null = null) => classifyInstrument({ source: "tcmb", title, body_text });
    expect(k("Faiz Oranlarına İlişkin Basın Duyurusu", TR_RATE_HOLD)).toBe("rate");
    // TCMB used the same title for two 2023 reference-rate notices.
    expect(k("Faiz Oranlarına İlişkin Basın Duyurusu", "Reeskont ve avans faiz oranları…")).toBe("other");
    expect(k("Makroihtiyati Çerçeveye İlişkin Basın Duyurusu")).toBe("rule");
    expect(k("Türk Lirası Likidite Yönetimine İlişkin Basın Duyurusu")).toBe("rule");
    expect(k("Para Politikası Kurulu Toplantı Özeti", TR_SUMMARY_CAPS)).toBe("rule");
    expect(k("Para Politikası Kurulu Toplantı Özeti", "Enflasyon…")).toBe("other");
    expect(k("Türkiye Cumhuriyet Merkez Bankası ile Gambiya Merkez Bankası Arasında Bir Mutabakat Zaptı İmzalandı")).toBe("other");
    expect(k("Londra'daki Teknik Bilgilendirme Toplantılarına İlişkin Basın Duyurusu")).toBe("other");
  });
});

describe("Resmî Gazete rows", () => {
  const gz = (category: string, title = "x") =>
    ({ source: "resmigazete", title, category, body_text: null }) as unknown as NewsItem;

  it("takes the kind from the stored filter category", () => {
    expect(classifyInstrument(gz("regulation", "Reeskont ve Avans İşlemlerinde Uygulanacak Faiz Oranlarının Tespiti"))).toBe("rule");
    expect(classifyInstrument(gz("bddk_board"))).toBe("board");
    expect(classifyInstrument(gz("tmsf"))).toBe("board");
    expect(classifyInstrument(gz("payment_licence"))).toBe("licence");
    expect(classifyInstrument(gz("something new"))).toBe("unclassified");
  });

  it("reads the decision date and number from the Gazette's board title", () => {
    expect(parseBoardDecision("Bankacılık Düzenleme ve Denetleme Kurulunun 26/02/2026 Tarihli ve 11424 Sayılı Kararı")).toEqual({
      decidedAt: "2026-02-26",
      decisionNo: 11424,
      subject: "",
    });
  });

  it("keeps BDDK's copy of a board decision and drops the Gazette's", () => {
    const rows = [
      { source: "bddk", title: "(26.02.2026 - 11424) Bir bankaya faaliyet izni", category: null },
      { source: "resmigazete", title: "Bankacılık Düzenleme ve Denetleme Kurulunun 26/02/2026 Tarihli ve 11424 Sayılı Kararı", category: "bddk_board" },
      { source: "resmigazete", title: "Bankacılık Düzenleme ve Denetleme Kurulunun 17/11/2026 Tarihli ve 11601 Sayılı Kararı", category: "bddk_board" },
      { source: "resmigazete", title: "Zorunlu Karşılıklar Hakkında Tebliğ", category: "regulation" },
    ] as Pick<NewsItem, "source" | "title" | "category">[];
    expect(dedupeGazetteBoard(rows).map((r) => r.title.slice(0, 60))).toEqual([
      rows[0].title.slice(0, 60),
      rows[2].title.slice(0, 60),
      rows[3].title.slice(0, 60),
    ]);
  });
});
