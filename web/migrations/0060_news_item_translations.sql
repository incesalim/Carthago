-- 0060: news_item_translations — English titles for the Turkish regulator feed.
--
-- Since 2026-12-19 /regulation holds one language: the Turkish original of
-- every TCMB and BDDK release (TCMB was read from its English site until then,
-- BDDK in Turkish, so the page mixed the two). The English page shows these
-- titles instead of the Turkish ones. Display text only — nothing parses,
-- classifies or cites from a translation.
--
-- model = 'official:tcmb' where TCMB published its own English version of the
-- release (same number), else the LLM that translated it. `source_title` is the
-- original title the row translates, so an edited title is redone.
--
-- Written by sync_news.py (official TCMB titles) and
-- scripts/translate_news_titles.py (the rest). Kept byte-identical to the DDL
-- in src/news/schema.py; `fetched_at` drives push_to_d1.py's incremental sync.
CREATE TABLE IF NOT EXISTS news_item_translations (
    source        TEXT NOT NULL,            -- FK half -> news_items(source, external_id)
    external_id   TEXT NOT NULL,
    language      TEXT NOT NULL,            -- target language: 'en'
    title         TEXT NOT NULL,            -- the translated title
    source_title  TEXT NOT NULL,            -- the original title it translates
    model         TEXT NOT NULL,            -- 'official:tcmb' | the LLM id
    fetched_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source, external_id, language)
);
