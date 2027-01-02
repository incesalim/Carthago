/**
 * Pipeline topology — the hand-authored data model behind the /pipeline tab.
 *
 * A pure, dependency-free description of how data flows through the system:
 * external SOURCES → INGESTION (GitHub workflows / scripts) → STORAGE
 * (Cloudflare D1 / R2) → CONSUMPTION (dashboard pages). Two isolated
 * ingestion lanes are tagged so the visualization can band them apart:
 *   - `bulletin`  — the `bddk-pipeline` concurrency group (BDDK/EVDS/macro/market)
 *   - `audit`     — the `bddk-audit` concurrency group (BRSA quarterly reports)
 *   - `shared`    — cross-cutting infra (snapshots, cache, deploy, CI, monitoring)
 *
 * This file is consumed both by the layout helper (`pipeline-layout.ts`, which
 * assigns x/y from `layer`/`lane`) and the live-status merge (`pipeline-status.ts`
 * → `statusKey`; `workflowFile` → GitHub Actions runs). Keep it in sync with
 * docs/ARCHITECTURE.md when the pipeline changes.
 */

import { BANK_COUNT } from "./bank_names";

export type Layer = "source" | "ingestion" | "storage" | "page";
export type Lane = "bulletin" | "audit" | "shared";
export type NodeKind = "source" | "workflow" | "store" | "page";

export interface PipelineNode {
  id: string;
  label: string;
  layer: Layer;
  lane: Lane;
  kind: NodeKind;
  /** Secondary line: source URL, schedule, table list, script names. */
  sublabel?: string;
  /** Resolves a live D1 freshness/row-count entry (see pipeline-status.ts). */
  statusKey?: string;
  /** Workflow filename → matched to a GitHub Actions run client-side. */
  workflowFile?: string;
  /** Dashboard route — makes `page` nodes clickable. */
  href?: string;
}

export type EdgeKind = "data" | "snapshot" | "guard";

export interface PipelineEdge {
  source: string;
  target: string;
  kind?: EdgeKind;
}

// ---------------------------------------------------------------------------
// Nodes
// ---------------------------------------------------------------------------

export const PIPELINE_NODES: PipelineNode[] = [
  // ── Bulletin lane · sources ────────────────────────────────────────────
  { id: "src-bddk-monthly", kind: "source", layer: "source", lane: "bulletin", label: "BDDK monthly bulletin", sublabel: "bddk.org.tr API", statusKey: "monthly" },
  { id: "src-bddk-weekly", kind: "source", layer: "source", lane: "bulletin", label: "BDDK weekly bulletin", sublabel: "bddk.org.tr API", statusKey: "weekly" },
  { id: "src-bddk-nonbank", kind: "source", layer: "source", lane: "bulletin", label: "BDDK non-bank bulletin", sublabel: "BultenAylikBdmk · leasing/factoring/financing" },
  { id: "src-bddk-finturk", kind: "source", layer: "source", lane: "bulletin", label: "BDDK FinTürk", sublabel: "BultenFinTurk · 81 provinces × bank group, quarterly" },
  { id: "src-evds", kind: "source", layer: "source", lane: "bulletin", label: "TCMB EVDS", sublabel: "evds3.tcmb.gov.tr · rates / FX / macro", statusKey: "evds" },
  { id: "src-tuik", kind: "source", layer: "source", lane: "bulletin", label: "TÜİK", sublabel: "SDMX service (CPI, PPI, labour, production) · veriportali Excel → TUIK.*" },
  { id: "src-tbb-digital", kind: "source", layer: "source", lane: "bulletin", label: "TBB digital report", sublabel: "quarterly .xls/.xlsx", statusKey: "tbb_digital" },
  { id: "src-tbb-acq", kind: "source", layer: "source", lane: "bulletin", label: "TBB acquisition stats", sublabel: "monthly remote vs branch", statusKey: "tbb_acq" },
  { id: "src-tkbb-digital", kind: "source", layer: "source", lane: "bulletin", label: "TKBB Veri Peteği", sublabel: "Turboard API · quarterly digital stats", statusKey: "tkbb_digital" },
  { id: "src-tkbb-acq", kind: "source", layer: "source", lane: "bulletin", label: "TKBB acquisition stats", sublabel: "monthly remote vs branch · rolling 12m", statusKey: "tkbb_acq" },
  { id: "src-kap", kind: "source", layer: "source", lane: "bulletin", label: "KAP Genel Bilgi Formu", sublabel: "kap.org.tr · ownership §5/§7", statusKey: "kap" },
  { id: "src-tefas", kind: "source", layer: "source", lane: "bulletin", label: "TEFAS fund market", sublabel: "tefas.gov.tr JSON API", statusKey: "tefas" },
  { id: "src-faaliyet", kind: "source", layer: "source", lane: "bulletin", label: "Bank annual reports", sublabel: "Faaliyet Raporları PDFs · franchise stats", statusKey: "faaliyet" },
  { id: "src-rss-reg", kind: "source", layer: "source", lane: "bulletin", label: "TCMB / BDDK feeds", sublabel: "press releases + board decisions", statusKey: "regulation" },
  { id: "src-rss-press", kind: "source", layer: "source", lane: "bulletin", label: "Financial-media RSS", sublabel: "Bloomberg HT, Dünya, AA · collected, not published", statusKey: "news_feed" },
  { id: "src-ir-presentations", kind: "source", layer: "source", lane: "bulletin", label: "Bank IR presentation decks", sublabel: "Garanti BBVA / Akbank / Yapı Kredi · quarterly PDF" },
  { id: "src-call-transcripts", kind: "source", layer: "source", lane: "bulletin", label: "Earnings-call transcripts", sublabel: "alphaspread.com · 8 listed banks · closed to us since Aug 2026" },
  { id: "src-advertised-rates", kind: "source", layer: "source", lane: "bulletin", label: "Rate comparison sites", sublabel: "doviz.com (loans) · hangikredi (deposits) · per-bank posted rates", statusKey: "advertised_rates" },
  { id: "src-tcmb-calendar", kind: "source", layer: "source", lane: "bulletin", label: "TCMB release calendar", sublabel: "www.tcmb.gov.tr · MPC decisions + minutes + Inflation/Financial-Stability reports", statusKey: "release_calendar" },
  { id: "src-product-research", kind: "source", layer: "source", lane: "bulletin", label: "Bank product pages", sublabel: "each bank's own site · product shelf scored on a fixed taxonomy" },

  // ── Bulletin lane · ingestion (workflows) ──────────────────────────────
  { id: "wf-evds-daily", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-evds-daily", sublabel: "Sun–Fri 05:00 · daily/workday EVDS + TÜİK", workflowFile: "refresh-evds-daily.yml" },
  { id: "wf-bddk-bulletins", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-bddk-bulletins", sublabel: "when BDDK publishes · fallback month-edge + Friday", workflowFile: "refresh-bddk-bulletins.yml" },
  { id: "wf-refresh-data", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-data", sublabel: "Sat 03:00 · refresh.py (full) → push_to_d1", workflowFile: "refresh-data.yml" },
  { id: "wf-backfill-tefas", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "backfill-tefas", sublabel: "manual · ~5y TEFAS history", workflowFile: "backfill-tefas.yml" },
  { id: "wf-backfill-faaliyet", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "backfill-faaliyet", sublabel: "manual · annual-report franchise backfill", workflowFile: "backfill-faaliyet.yml" },
  { id: "wf-repair-loans-zeros", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "repair-loans-zeros", sublabel: "manual · re-derive lost 0s from raw_api_responses", workflowFile: "repair-loans-zeros.yml" },
  { id: "wf-backfill-nonbank", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "backfill-nonbank", sublabel: "manual · non-bank sector history (2020→)", workflowFile: "backfill-nonbank.yml" },
  { id: "wf-news-daily", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-news-daily", sublabel: "daily 02:00 · sync_news.py", workflowFile: "refresh-news-daily.yml" },
  { id: "wf-watch-bddk", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "watch-bddk", sublabel: "weekdays every 15 min · starts refresh-bddk-bulletins", workflowFile: "watch-bddk.yml" },
  { id: "wf-news-feed", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-news-feed", sublabel: "weekdays hourly · sync_news_feed.py → D1", workflowFile: "refresh-news-feed.yml" },
  { id: "wf-summarize", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "summarize-regulations", sublabel: "weekly Thu · LLM briefing", workflowFile: "summarize-regulations.yml" },
  { id: "wf-extract-rules", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "extract-regulation-rules", sublabel: "manual · model backtest, no writes", workflowFile: "extract-regulation-rules.yml" },
  { id: "wf-presentations", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-presentations-weekly", sublabel: "Sat 06:00 · update_presentations.py", workflowFile: "refresh-presentations-weekly.yml" },
  { id: "wf-transcripts", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-transcripts-weekly", sublabel: "manual · update_transcripts.py", workflowFile: "refresh-transcripts-weekly.yml" },
  { id: "wf-advertised-rates", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-advertised-rates", sublabel: "Mon 06:00 · src.rates.scraper → push_to_d1", workflowFile: "refresh-advertised-rates.yml" },
  { id: "wf-calendar", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "refresh-calendar", sublabel: "1st 06:00 · src.release_calendar.scraper → push_to_d1", workflowFile: "refresh-calendar.yml" },
  { id: "wf-build-products", kind: "workflow", layer: "ingestion", lane: "bulletin", label: "build-products", sublabel: "manual · src.products.build → push_to_d1 (deterministic seed)", workflowFile: "build-products.yml" },

  // ── Bulletin lane · storage (D1) ───────────────────────────────────────
  { id: "store-d1-bulletin", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · bulletin tables", sublabel: "balance_sheet · income_statement · loans · deposits · ratios · weekly", statusKey: "monthly" },
  { id: "store-d1-nonbank", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · nonbank_balance_sheet", sublabel: "leasing · factoring · financing sector balance sheets" },
  { id: "store-d1-finturk", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · bddk_province_stats", sublabel: "loans · deposits · branches by province" },
  { id: "store-d1-evds", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · evds_series", sublabel: "macro / rates / FX · incl. TUIK.*", statusKey: "evds" },
  { id: "store-d1-tbb", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · tbb_*", sublabel: "tbb_digital_stats · tbb_acquisition_stats", statusKey: "tbb_digital" },
  { id: "store-d1-tkbb", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · tkbb_*", sublabel: "tkbb_digital_stats · tkbb_acquisition_stats", statusKey: "tkbb_digital" },
  { id: "store-d1-kap", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · kap_ownership", sublabel: "shareholders + §7 subsidiaries", statusKey: "kap" },
  { id: "store-d1-tefas", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · tefas_*", sublabel: "manager / category / allocation / top_funds", statusKey: "tefas" },
  { id: "store-d1-faaliyet", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · faaliyet_franchise", sublabel: "ATM / POS / merchant / customer / card counts", statusKey: "faaliyet" },
  { id: "store-d1-news", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · news_items", sublabel: "regulation + KAP filings", statusKey: "news" },
  { id: "store-d1-news-feed", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · news_feed", sublabel: "headline feed · news_feed_sources = is each source answering", statusKey: "news_feed" },
  { id: "store-d1-earnings", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · bank_earnings", sublabel: "KAP results filings + IR presentation decks" },
  { id: "store-d1-transcripts", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · bank_call_transcripts", sublabel: "earnings-call transcripts · one row per call, turns as JSON" },
  { id: "store-d1-advertised-rates", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · bank_advertised_rates", sublabel: "per-bank posted loan + deposit rates · dated snapshots", statusKey: "advertised_rates" },
  { id: "store-d1-release-calendar", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · release_calendar", sublabel: "scheduled TCMB events · app overview API", statusKey: "release_calendar" },
  { id: "store-d1-products", kind: "store", layer: "storage", lane: "bulletin", label: "D1 · product_* (shelf)", sublabel: "product_attributes · bank_products · bank_product_profile · dated snapshots" },

  // ── Audit lane · sources ───────────────────────────────────────────────
  { id: "src-ir-pdf", kind: "source", layer: "source", lane: "audit", label: "Bank IR / BRSA PDFs", sublabel: `${BANK_COUNT} banks · IR sites + BDDK registry`, statusKey: "audit" },

  // ── Audit lane · ingestion (workflows) ─────────────────────────────────
  { id: "wf-audit-gates", kind: "workflow", layer: "ingestion", lane: "audit", label: "audit extraction gates", sublabel: "manual · isolated faults in a snapshot copy; reports only", workflowFile: "audit-extraction-gates.yml" },
  { id: "wf-document-corpus", kind: "workflow", layer: "ingestion", lane: "audit", label: "preserve audit documents", sublabel: "after acquisition + manual · source-bound tables/text; semantic review pending", workflowFile: "build-document-corpus.yml" },
  { id: "wf-document-recovery", kind: "workflow", layer: "ingestion", lane: "audit", label: "recover audit document text", sublabel: "after source capture + manual · images, outlines and fonts; review pending", workflowFile: "recover-document-corpus.yml" },
  { id: "wf-document-origins", kind: "workflow", layer: "ingestion", lane: "audit", label: "compare official audit sources", sublabel: "manual · retain source revisions and unresolved differences", workflowFile: "review-document-origins.yml" },
  { id: "wf-document-related", kind: "workflow", layer: "ingestion", lane: "audit", label: "capture related audit documents", sublabel: "manual · other archive PDFs and recovered text; review pending", workflowFile: "capture-related-documents.yml" },
  { id: "wf-document-edition", kind: "workflow", layer: "ingestion", lane: "audit", label: "capture observed audit editions", sublabel: "manual · separate original, text and table candidates", workflowFile: "capture-document-edition.yml" },
  { id: "wf-acquire-audit", kind: "workflow", layer: "ingestion", lane: "audit", label: "acquire-audit", sublabel: "manual · download only (diagnostic)", workflowFile: "acquire-audit.yml" },
  { id: "wf-refresh-audit", kind: "workflow", layer: "ingestion", lane: "audit", label: "refresh-audit", sublabel: "filing windows daily · acquire → extract → one push", workflowFile: "refresh-audit.yml" },
  { id: "wf-reextract", kind: "workflow", layer: "ingestion", lane: "audit", label: "reextract-statement", sublabel: "manual · one lane (oci/cf/equity/…)", workflowFile: "reextract-statement.yml" },
  { id: "wf-repair-roles", kind: "workflow", layer: "ingestion", lane: "audit", label: "repair P&L roles", sublabel: "manual · restore differing role maps; figures unchanged", workflowFile: "repair-audit-roles.yml" },
  { id: "wf-repair-missing-audit", kind: "workflow", layer: "ingestion", lane: "audit", label: "restore missing audit rows", sublabel: "manual · compare snapshot with D1; refuse conflicting facts", workflowFile: "repair-missing-audit-rows.yml" },
  { id: "wf-backfill-audit", kind: "workflow", layer: "ingestion", lane: "audit", label: "backfill-audit", sublabel: "manual · full re-extract (5-bank chunks)", workflowFile: "backfill-audit.yml" },
  { id: "wf-audit-source-capture", kind: "workflow", layer: "ingestion", lane: "audit", label: "backfill source capture", sublabel: "manual · preserve omitted rows; facts unchanged", workflowFile: "backfill-audit-source-capture.yml" },
  { id: "wf-document-capture", kind: "workflow", layer: "ingestion", lane: "audit", label: "backfill document capture", sublabel: "manual · every table's rows/cols/cells + linked notes; facts unchanged", workflowFile: "backfill-document-capture.yml" },
  { id: "wf-analyst-tables", kind: "workflow", layer: "ingestion", lane: "audit", label: "analyst note tables", sublabel: "manual · capture ledger → 26 graduated note lanes → R2 for the analyst (no D1)", workflowFile: "build-analyst-tables.yml" },
  { id: "wf-report-dataset", kind: "workflow", layer: "ingestion", lane: "audit", label: "report dataset", sublabel: "manual · every statement and footnote with a verdict → R2 (no D1)", workflowFile: "build-report-dataset.yml" },
  { id: "wf-report-compare", kind: "workflow", layer: "ingestion", lane: "audit", label: "report dataset vs site", sublabel: "manual · the site's audit tables beside the report dataset, figure by figure; log only", workflowFile: "compare-report-dataset.yml" },
  { id: "wf-note-summaries", kind: "workflow", layer: "ingestion", lane: "audit", label: "audit note summaries", sublabel: "manual · capture ledger → deposit maturity, insurance, risk-group loans per filing", workflowFile: "build-note-summaries.yml" },
  { id: "wf-purge-partition", kind: "workflow", layer: "ingestion", lane: "audit", label: "purge-partition", sublabel: "manual · remove a known-wrong partition (keeps the PDF)", workflowFile: "purge-partition.yml" },
  { id: "wf-apply-overrides", kind: "workflow", layer: "ingestion", lane: "audit", label: "apply-audit-overrides", sublabel: "manual · hand-checked cells → snapshot + D1", workflowFile: "apply-audit-overrides.yml" },
  { id: "wf-audit-triage", kind: "workflow", layer: "ingestion", lane: "audit", label: "audit-triage", sublabel: "manual · read-only · why a partition fails (writes nothing)", workflowFile: "audit-triage.yml" },
  { id: "wf-measure-fp", kind: "workflow", layer: "ingestion", lane: "audit", label: "measure-free-provision", sublabel: "manual · read-only · classifier diff vs stored (writes nothing)", workflowFile: "measure-free-provision.yml" },
  { id: "wf-analyst", kind: "workflow", layer: "ingestion", lane: "audit", label: "analyst-daily", sublabel: "manual · first-generation memos, not in use (artifacts)", workflowFile: "analyst-daily.yml" },
  { id: "wf-analyst-research", kind: "workflow", layer: "ingestion", lane: "audit", label: "analyst-research", sublabel: "manual · free scan of every bank, or a model on one (artifacts only, eval phase)", workflowFile: "analyst-research.yml" },

  // ── Audit lane · storage ───────────────────────────────────────────────
  { id: "store-document-corpus", kind: "store", layer: "storage", lane: "audit", label: "R2 · document corpus", sublabel: "PDF revisions · source text and geometry · capture failures" },
  { id: "store-r2-pdf", kind: "store", layer: "storage", lane: "audit", label: "R2 · PDF bucket", sublabel: "bddk-audit-reports/<ticker>/*.pdf" },
  { id: "store-d1-audit-fin", kind: "store", layer: "storage", lane: "audit", label: "D1 · bank_audit financials", sublabel: "balance_sheet · profit_loss · oci · cash_flow · equity_change", statusKey: "audit:balance_sheet" },
  { id: "store-d1-audit-credit", kind: "store", layer: "storage", lane: "audit", label: "D1 · bank_audit credit", sublabel: "credit_quality · stages · npl_movement · loans_by_sector", statusKey: "audit:stages" },
  { id: "store-d1-audit-reg", kind: "store", layer: "storage", lane: "audit", label: "D1 · bank_audit §4", sublabel: "capital · liquidity · fx_position · repricing", statusKey: "audit:capital" },
  { id: "store-d1-audit-notes", kind: "store", layer: "storage", lane: "audit", label: "D1 · bank_audit_note_summary", sublabel: "deposit maturity · insurance · risk-group loans, per filing" },
  { id: "store-d1-audit-spine", kind: "store", layer: "storage", lane: "audit", label: "D1 · coverage spine", sublabel: "coverage · expected · validation · source-capture manifest", statusKey: "audit:coverage" },

  // ── Shared · infra & ops ───────────────────────────────────────────────
  { id: "wf-ci", kind: "workflow", layer: "ingestion", lane: "shared", label: "ci", sublabel: "on PR · ruff + pytest + eslint + tsc + vitest", workflowFile: "ci.yml" },
  { id: "wf-deploy", kind: "workflow", layer: "ingestion", lane: "shared", label: "deploy-cloudflare", sublabel: "push web/** · D1 migrate + build + deploy", workflowFile: "deploy-cloudflare.yml" },
  { id: "wf-telegram-webhook", kind: "workflow", layer: "ingestion", lane: "shared", label: "telegram-webhook", sublabel: "manual · set/info/check the bot webhook", workflowFile: "telegram-webhook.yml" },
  { id: "store-r2-snap", kind: "store", layer: "storage", lane: "shared", label: "R2 · DB snapshots", sublabel: "state/*.db.gz + dated history (7 kept)" },
  { id: "store-page-cache", kind: "store", layer: "storage", lane: "shared", label: "R2 · page cache", sublabel: "carthago-page-cache · 1h TTL on D1 reads" },
  { id: "wf-healthcheck", kind: "workflow", layer: "page", lane: "shared", label: "healthcheck", sublabel: "daily 06:00 · freshness + chart-spec alert", workflowFile: "healthcheck.yml" },
  { id: "wf-generate-reads", kind: "workflow", layer: "page", lane: "shared", label: "generate-reads", sublabel: "weekly · LLM rewrites 'The Read' headlines → read_headlines", workflowFile: "generate-reads.yml" },

  // ── Bulletin lane · pages ──────────────────────────────────────────────
  { id: "page-overview", kind: "page", layer: "page", lane: "bulletin", label: "Overview", sublabel: "/", href: "/" },
  { id: "page-credit", kind: "page", layer: "page", lane: "bulletin", label: "Credit", sublabel: "/credit", href: "/credit" },
  { id: "page-regions", kind: "page", layer: "page", lane: "bulletin", label: "Regions", sublabel: "/regions · province map", href: "/regions" },
  { id: "page-deposits", kind: "page", layer: "page", lane: "bulletin", label: "Deposits", sublabel: "/deposits", href: "/deposits" },
  { id: "page-asset-quality", kind: "page", layer: "page", lane: "bulletin", label: "Asset Quality", sublabel: "/asset-quality", href: "/asset-quality" },
  { id: "page-capital", kind: "page", layer: "page", lane: "bulletin", label: "Capital", sublabel: "/capital", href: "/capital" },
  { id: "page-profitability", kind: "page", layer: "page", lane: "bulletin", label: "Profitability", sublabel: "/profitability · NIM components", href: "/profitability" },
  { id: "page-rates", kind: "page", layer: "page", lane: "bulletin", label: "Rates", sublabel: "/rates", href: "/rates" },
  { id: "page-liquidity", kind: "page", layer: "page", lane: "bulletin", label: "Liquidity", sublabel: "/liquidity", href: "/liquidity" },
  { id: "page-economy", kind: "page", layer: "page", lane: "bulletin", label: "Economy", sublabel: "/economy", href: "/economy" },
  { id: "page-economy-bop", kind: "page", layer: "page", lane: "bulletin", label: "Balance of Payments", sublabel: "/economy/balance-of-payments", href: "/economy/balance-of-payments" },
  { id: "page-economy-growth", kind: "page", layer: "page", lane: "bulletin", label: "Economic Growth", sublabel: "/economy/economic-growth", href: "/economy/economic-growth" },
  { id: "page-economy-budget", kind: "page", layer: "page", lane: "bulletin", label: "Budget", sublabel: "/economy/budget", href: "/economy/budget" },
  { id: "page-economy-inflation", kind: "page", layer: "page", lane: "bulletin", label: "Inflation", sublabel: "/economy/inflation", href: "/economy/inflation" },
  { id: "page-economy-trade", kind: "page", layer: "page", lane: "bulletin", label: "Foreign Trade", sublabel: "/economy/foreign-trade", href: "/economy/foreign-trade" },
  { id: "page-digital", kind: "page", layer: "page", lane: "bulletin", label: "Digital", sublabel: "/digital", href: "/digital" },
  { id: "page-funds", kind: "page", layer: "page", lane: "bulletin", label: "Funds", sublabel: "/funds", href: "/funds" },
  // Parked, so deliberately no href: the node renders as a non-clickable card.
  // The route lives at web/app/_franchise/ and Next does not serve underscore
  // dirs — the extractor gets ~75% of the non-ATM values wrong. The lane still
  // ingests weekly, so the node stays to show faaliyet_franchise has a (dormant)
  // consumer; give it an href again only when the extractor is fit to publish.
  { id: "page-franchise", kind: "page", layer: "page", lane: "bulletin", label: "Franchise (parked)", sublabel: "not routed · extractor rework pending" },
  { id: "page-nonbank", kind: "page", layer: "page", lane: "bulletin", label: "Non-Bank", sublabel: "/non-bank", href: "/non-bank" },
  { id: "page-nonbank-share", kind: "page", layer: "page", lane: "bulletin", label: "Share of Banking", sublabel: "/non-bank/share-of-banking", href: "/non-bank/share-of-banking" },
  { id: "page-ownership", kind: "page", layer: "page", lane: "bulletin", label: "Ownership", sublabel: "/ownership", href: "/ownership" },
  { id: "page-regulation", kind: "page", layer: "page", lane: "bulletin", label: "Regulation", sublabel: "/regulation", href: "/regulation" },
  { id: "page-news", kind: "page", layer: "page", lane: "bulletin", label: "News", sublabel: "/news", href: "/news" },
  { id: "page-earnings", kind: "page", layer: "page", lane: "bulletin", label: "Actions", sublabel: "/actions · funding, capital events, ratings, results", href: "/actions" },

  // ── Audit lane · pages ─────────────────────────────────────────────────
  { id: "page-banks", kind: "page", layer: "page", lane: "audit", label: "Banks", sublabel: "/banks", href: "/banks" },
  { id: "page-bank-detail", kind: "page", layer: "page", lane: "audit", label: "Bank detail", sublabel: "/banks/[ticker] · Sankey, ownership, valuation", href: "/banks" },
  { id: "page-cross-bank", kind: "page", layer: "page", lane: "audit", label: "Compare", sublabel: "/cross-bank · performance heatmap", href: "/cross-bank" },
  { id: "page-market-risk", kind: "page", layer: "page", lane: "audit", label: "Market Risk", sublabel: "/market-risk · FX open position + repricing gap", href: "/market-risk" },

  // ── Shared · pages ─────────────────────────────────────────────────────
  { id: "page-admin", kind: "page", layer: "page", lane: "shared", label: "Admin", sublabel: "/admin · health · triggers · coverage matrix", href: "/admin" },
];

// ---------------------------------------------------------------------------
// Edges
// ---------------------------------------------------------------------------

export const PIPELINE_EDGES: PipelineEdge[] = [
  // sources → bulletin workflows
  { source: "src-bddk-monthly", target: "wf-bddk-bulletins" },
  { source: "src-bddk-monthly", target: "wf-refresh-data" },
  { source: "src-bddk-weekly", target: "wf-bddk-bulletins" },
  { source: "src-bddk-monthly", target: "wf-watch-bddk" },
  { source: "src-bddk-weekly", target: "wf-watch-bddk" },
  { source: "src-bddk-weekly", target: "wf-refresh-data" },
  { source: "src-bddk-nonbank", target: "wf-refresh-data" },
  { source: "src-bddk-finturk", target: "wf-refresh-data" },
  { source: "src-bddk-nonbank", target: "wf-backfill-nonbank" },
  { source: "src-evds", target: "wf-evds-daily" },
  { source: "src-evds", target: "wf-refresh-data" },
  { source: "src-tuik", target: "wf-refresh-data" },
  { source: "src-tuik", target: "wf-evds-daily" },
  { source: "src-tbb-digital", target: "wf-refresh-data" },
  { source: "src-tbb-acq", target: "wf-refresh-data" },
  { source: "src-tkbb-digital", target: "wf-refresh-data" },
  { source: "src-tkbb-acq", target: "wf-refresh-data" },
  { source: "src-kap", target: "wf-refresh-data" },
  { source: "src-tefas", target: "wf-refresh-data" },
  { source: "src-tefas", target: "wf-backfill-tefas" },
  { source: "src-faaliyet", target: "wf-backfill-faaliyet" },
  { source: "src-faaliyet", target: "wf-refresh-data" },
  { source: "src-rss-reg", target: "wf-news-daily" },
  { source: "src-rss-reg", target: "wf-summarize" },
  { source: "src-rss-press", target: "wf-news-feed" },
  { source: "src-rss-reg", target: "wf-news-feed" },
  { source: "src-kap", target: "wf-news-feed" },
  { source: "src-evds", target: "wf-news-feed" },
  { source: "src-kap", target: "wf-news-daily" },
  { source: "src-ir-presentations", target: "wf-presentations" },
  { source: "src-call-transcripts", target: "wf-transcripts" },
  { source: "src-advertised-rates", target: "wf-advertised-rates" },
  { source: "src-tcmb-calendar", target: "wf-calendar" },

  // bulletin workflows → D1 stores
  { source: "wf-evds-daily", target: "store-d1-evds" },
  { source: "wf-advertised-rates", target: "store-d1-advertised-rates" },
  { source: "wf-calendar", target: "store-d1-release-calendar" },
  { source: "src-product-research", target: "wf-build-products" },
  { source: "wf-build-products", target: "store-d1-products" },
  // No store→page edge: /products is unlisted, so the topology documents the
  // lane but exposes no clickable link to it (like the advertised-rates store).
  { source: "wf-bddk-bulletins", target: "store-d1-bulletin" },
  { source: "wf-refresh-data", target: "store-d1-bulletin" },
  { source: "wf-refresh-data", target: "store-d1-nonbank" },
  { source: "wf-refresh-data", target: "store-d1-finturk" },
  { source: "wf-backfill-nonbank", target: "store-d1-nonbank" },
  { source: "src-bddk-monthly", target: "wf-repair-loans-zeros" },
  { source: "wf-repair-loans-zeros", target: "store-d1-bulletin" },
  { source: "wf-refresh-data", target: "store-d1-evds" },
  { source: "wf-refresh-data", target: "store-d1-tbb" },
  { source: "wf-refresh-data", target: "store-d1-tkbb" },
  { source: "wf-refresh-data", target: "store-d1-kap" },
  { source: "wf-refresh-data", target: "store-d1-tefas" },
  { source: "wf-backfill-tefas", target: "store-d1-tefas" },
  { source: "wf-backfill-faaliyet", target: "store-d1-faaliyet" },
  { source: "wf-refresh-data", target: "store-d1-faaliyet" },
  { source: "wf-news-daily", target: "store-d1-news" },
  { source: "wf-news-feed", target: "store-d1-news-feed" },
  { source: "wf-summarize", target: "store-d1-news" },
  { source: "wf-news-daily", target: "store-d1-earnings" },
  { source: "wf-presentations", target: "store-d1-earnings" },
  { source: "wf-transcripts", target: "store-d1-transcripts" },

  // audit lane
  { source: "src-ir-pdf", target: "wf-acquire-audit" },
  { source: "src-ir-pdf", target: "wf-refresh-audit" },
  { source: "wf-acquire-audit", target: "store-r2-pdf" },
  { source: "store-r2-pdf", target: "wf-document-corpus" },
  { source: "wf-document-corpus", target: "store-document-corpus" },
  { source: "store-r2-pdf", target: "wf-document-recovery" },
  { source: "wf-document-corpus", target: "wf-document-recovery" },
  { source: "wf-document-recovery", target: "store-document-corpus" },
  { source: "store-r2-pdf", target: "wf-document-origins" },
  { source: "wf-document-origins", target: "store-document-corpus" },
  { source: "store-document-corpus", target: "wf-document-related" },
  { source: "wf-document-related", target: "store-document-corpus" },
  { source: "store-document-corpus", target: "wf-document-edition" },
  { source: "wf-document-edition", target: "store-document-corpus" },
  { source: "wf-acquire-audit", target: "store-d1-audit-spine" },
  { source: "wf-refresh-audit", target: "store-r2-pdf" },
  { source: "store-r2-pdf", target: "wf-refresh-audit" },
  { source: "store-r2-pdf", target: "wf-reextract" },
  { source: "store-r2-pdf", target: "wf-backfill-audit" },
  { source: "store-r2-pdf", target: "wf-audit-source-capture" },
  { source: "wf-refresh-audit", target: "store-d1-audit-fin" },
  { source: "wf-refresh-audit", target: "store-d1-audit-credit" },
  { source: "wf-refresh-audit", target: "store-d1-audit-reg" },
  { source: "wf-refresh-audit", target: "store-d1-audit-spine", kind: "guard" },
  { source: "wf-reextract", target: "store-d1-audit-fin" },
  { source: "wf-reextract", target: "store-d1-audit-credit" },
  { source: "store-d1-audit-fin", target: "wf-repair-roles" },
  { source: "wf-repair-roles", target: "store-d1-audit-fin" },
  { source: "store-r2-snap", target: "wf-repair-missing-audit" },
  { source: "store-d1-audit-fin", target: "wf-repair-missing-audit" },
  { source: "wf-repair-missing-audit", target: "store-d1-audit-fin" },
  { source: "wf-repair-missing-audit", target: "store-r2-snap", kind: "snapshot" },
  { source: "wf-backfill-audit", target: "store-d1-audit-fin" },
  { source: "wf-backfill-audit", target: "store-d1-audit-credit" },
  { source: "wf-backfill-audit", target: "store-d1-audit-reg" },
  { source: "wf-audit-source-capture", target: "store-d1-audit-spine", kind: "guard" },
  // Purge REMOVES rows: it writes to the same stores, plus the spine (the cell
  // returns to `missing`). It never touches the PDF bucket — that's the point.
  { source: "wf-purge-partition", target: "store-d1-audit-fin" },
  { source: "wf-purge-partition", target: "store-d1-audit-credit" },
  { source: "wf-purge-partition", target: "store-d1-audit-reg" },
  { source: "wf-purge-partition", target: "store-d1-audit-spine" },
  { source: "wf-apply-overrides", target: "store-d1-audit-fin" },
  { source: "wf-apply-overrides", target: "store-d1-audit-credit" },
  { source: "wf-apply-overrides", target: "store-d1-audit-reg" },
  { source: "wf-apply-overrides", target: "store-d1-audit-spine" },
  // Triage is the only audit workflow with NO outgoing edge: it reads the PDFs
  // and the validation spine to explain a failure and writes nothing anywhere.
  { source: "store-r2-pdf", target: "wf-measure-fp" },
  { source: "store-r2-snap", target: "wf-measure-fp" },
  { source: "store-r2-pdf", target: "wf-audit-triage" },
  { source: "store-d1-audit-spine", target: "wf-audit-triage" },
  { source: "store-r2-snap", target: "wf-analyst" },
  { source: "store-r2-snap", target: "wf-analyst-research" },
  { source: "store-r2-pdf", target: "wf-analyst-research" },

  // R2 snapshots (push side)
  { source: "wf-refresh-data", target: "store-r2-snap", kind: "snapshot" },
  { source: "wf-refresh-audit", target: "store-r2-snap", kind: "snapshot" },
  { source: "store-r2-snap", target: "wf-note-summaries" },
  { source: "wf-note-summaries", target: "store-d1-audit-notes" },
  { source: "wf-note-summaries", target: "store-r2-snap", kind: "snapshot" },
  { source: "wf-audit-source-capture", target: "store-r2-snap", kind: "snapshot" },
  { source: "wf-presentations", target: "store-r2-snap", kind: "snapshot" },
  { source: "wf-transcripts", target: "store-r2-snap", kind: "snapshot" },

  // D1 (bulletin) → pages
  { source: "store-d1-bulletin", target: "page-overview" },
  { source: "store-d1-bulletin", target: "page-credit" },
  { source: "store-d1-finturk", target: "page-regions" },
  { source: "store-d1-bulletin", target: "page-deposits" },
  { source: "store-d1-bulletin", target: "page-asset-quality" },
  { source: "store-d1-bulletin", target: "page-capital" },
  { source: "store-d1-bulletin", target: "page-profitability" },
  { source: "store-d1-bulletin", target: "page-rates" },
  { source: "store-d1-bulletin", target: "page-liquidity" },
  { source: "store-d1-bulletin", target: "page-economy" },

  // D1 (evds) → pages
  { source: "store-d1-evds", target: "page-economy" },
  { source: "store-d1-evds", target: "page-economy-bop" },
  { source: "store-d1-evds", target: "page-economy-growth" },
  { source: "store-d1-evds", target: "page-economy-budget" },
  { source: "store-d1-evds", target: "page-economy-inflation" },
  { source: "store-d1-evds", target: "page-economy-trade" },
  { source: "store-d1-evds", target: "page-rates" },
  { source: "store-d1-evds", target: "page-liquidity" },

  // D1 (market / sector aggregates) → pages
  { source: "store-d1-tbb", target: "page-digital" },
  { source: "store-d1-tkbb", target: "page-digital" },
  { source: "store-d1-tefas", target: "page-funds" },
  { source: "store-d1-faaliyet", target: "page-franchise" },
  { source: "store-d1-nonbank", target: "page-nonbank" },
  { source: "store-d1-nonbank", target: "page-nonbank-share" },
  { source: "store-d1-bulletin", target: "page-nonbank-share" },
  { source: "store-d1-kap", target: "page-ownership" },
  { source: "store-d1-kap", target: "page-bank-detail" },
  { source: "store-d1-news", target: "page-regulation" },
  { source: "store-d1-news-feed", target: "page-news" },
  // per-bank "In the News" (news_item_banks tags → /banks/[ticker])
  { source: "store-d1-news", target: "page-bank-detail" },
  { source: "store-d1-news-feed", target: "page-bank-detail" },
  // /actions classifies the KAP filing stream (news_items) and adds results +
  // IR decks from bank_earnings.
  { source: "store-d1-news", target: "page-earnings" },
  { source: "store-d1-earnings", target: "page-earnings" },
  { source: "store-d1-earnings", target: "page-bank-detail" },
  { source: "store-d1-transcripts", target: "page-bank-detail" },

  // D1 (audit) → pages
  { source: "store-d1-audit-fin", target: "page-banks" },
  { source: "store-d1-audit-fin", target: "page-bank-detail" },
  { source: "store-d1-audit-fin", target: "page-cross-bank" },
  { source: "store-d1-audit-credit", target: "page-bank-detail" },
  { source: "store-d1-audit-credit", target: "page-cross-bank" },
  { source: "store-d1-audit-credit", target: "page-asset-quality" },
  { source: "store-d1-audit-reg", target: "page-bank-detail" },
  { source: "store-d1-audit-reg", target: "page-cross-bank" },
  { source: "store-d1-audit-reg", target: "page-capital" },
  { source: "store-d1-audit-reg", target: "page-liquidity" },
  { source: "store-d1-audit-reg", target: "page-market-risk" },
  { source: "store-d1-audit-spine", target: "page-admin" },
  { source: "store-document-corpus", target: "page-admin" },

  // cache layer
  { source: "store-d1-bulletin", target: "store-page-cache", kind: "snapshot" },
  { source: "store-page-cache", target: "page-overview" },

  // ops & monitoring
  { source: "wf-ci", target: "wf-deploy", kind: "guard" },
  { source: "wf-deploy", target: "store-page-cache", kind: "snapshot" },
  { source: "store-d1-bulletin", target: "wf-healthcheck" },
  { source: "store-d1-audit-fin", target: "wf-healthcheck" },
];
