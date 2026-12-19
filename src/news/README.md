# `src/news/` — news feeds, regulation briefing, "The Read"

Collects KAP / TCMB / BDDK / bank-press / Google News items, then runs two
LLM lanes on top of them.

- `sources/` — one module per feed (`kap.py`, `tcmb.py`, `bddk.py`,
  `resmi_gazete.py` (banking acts of the Official Gazette, filtered), `press.py`,
  `google_news.py`); `loader.py` / `schema.py` — persistence; `bank_tagger.py` —
  entity tagging; `_htmltext.py` — text cleanup.
- `free_llm.py`, `kimi.py` — free-model clients.
- Briefing gates shared by generator and checker: `briefing_facts.py`,
  `briefing_citations.py`, `briefing_validate.py`.
- `rule_extract.py` — DeepSeek's reading of TCMB rule releases (rates, loan
  caps, reserve ratios) and its gates: literal number, continuity, shape.

**Entry points:** `scripts/sync_news.py`, `scripts/summarize_regulations.py`,
`scripts/generate_read_headlines.py`, `scripts/ingest_policy_baseline.py`,
`scripts/extract_regulation_rules.py`.

**Writes:** `news_items`, `news_item_banks`, `news_item_translations`,
`regulation_rule_reads`, `regulation_briefings`, `read_headlines`. TCMB is read in Turkish (`DUY…` ids)
since 2026-12-19; `translate.py` + `scripts/translate_news_titles.py` supply
the English titles the English page shows. The briefing lane is publication-gated by
`check_briefing_facts.py`.