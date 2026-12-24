# `src/news/` — news feeds, regulation briefing, "The Read"

Two lanes: official documents with their text (KAP / TCMB / BDDK / Resmî Gazete,
daily, `news_items`), with two LLM lanes on top of them; and the headline feed
behind /news (`feed/`, hourly on weekdays, `news_feed`).

- `sources/` — one module per feed (`kap.py`, `tcmb.py`, `bddk.py`,
  `resmi_gazete.py` (banking acts of the Official Gazette, filtered), `press.py`
  (headline and link, collected but never served)); `loader.py` / `schema.py` — persistence;
  `bank_tagger.py` — which banks a headline names; `_htmltext.py` — text cleanup.
- `feed/` — the headline feed. `kap_rules.py` decides which filings are news and
  words the headline from the filing's own fields, `weekly_data.py` turns TCMB's
  weekly series into fixed-template lines, `store.py` writes changed lines to D1
  directly (no local copy, no R2 snapshot). No model is involved.
- `free_llm.py`, `kimi.py` — free-model clients.
- Briefing gates shared by generator and checker: `briefing_facts.py`,
  `briefing_citations.py`, `briefing_validate.py`.
- `rule_extract.py` — DeepSeek's reading of TCMB rule releases (rates, loan
  caps, reserve ratios) and its gates: literal number, continuity, shape.

**Entry points:** `scripts/sync_news_feed.py`, `scripts/sync_news.py`, `scripts/summarize_regulations.py`,
`scripts/generate_read_headlines.py`, `scripts/ingest_policy_baseline.py`,
`scripts/extract_regulation_rules.py`.

**Writes:** `news_feed`, `news_feed_sources`, `news_items`, `news_item_translations`,
`regulation_rule_reads`, `regulation_briefings`, `read_headlines`. TCMB is read in Turkish (`DUY…` ids)
since 2026-12-19; `translate.py` + `scripts/translate_news_titles.py` supply
the English titles the English page shows. The briefing lane is publication-gated by
`check_briefing_facts.py`.