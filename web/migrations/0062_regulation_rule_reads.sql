-- 0062: regulation_rule_reads — DeepSeek's reading of each TCMB rule release.
--
-- Salim (2026-12-19): the model should read rates, loan caps and reserve
-- ratios from the Turkish releases, with every number checked against the
-- text. One row per release: the model's extraction, the gates it failed
-- (literal number, continuity, shape — src/news/rule_extract.py) and the
-- rule-based parser's reading of the same release. /regulation shows a figure
-- the two agree on, marks a model-only figure that passed every gate, and on a
-- disagreement keeps the parser's figure and says so.
--
-- Written by scripts/extract_regulation_rules.py --store (refresh-news-daily),
-- only for a release that is new or whose body or prompt changed. Kept
-- byte-identical to the DDL in src/news/schema.py; `fetched_at` drives
-- push_to_d1.py's incremental sync.
CREATE TABLE IF NOT EXISTS regulation_rule_reads (
    source          TEXT NOT NULL,          -- 'tcmb'
    external_id     TEXT NOT NULL,          -- FK half -> news_items(source, external_id)
    published_at    TEXT NOT NULL,          -- the release's publication time
    body_hash       TEXT NOT NULL,          -- prompt version + body; a change is read again
    model           TEXT NOT NULL,          -- the LLM id that read it
    prompt_version  TEXT NOT NULL,
    extraction_json TEXT NOT NULL,          -- the model's reading (rule_extract.SYSTEM shape)
    problems_json   TEXT NOT NULL,          -- gate failures; '[]' = passed every gate
    parser_json     TEXT NOT NULL,          -- {fact id: value} the rule-based parser read
    compare_json    TEXT NOT NULL,          -- agree / disagree / model_only / parser_only
    fetched_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source, external_id)
);
