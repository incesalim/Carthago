-- 0063: news_feed + news_feed_sources — the headline feed on /news.
--
-- Salim (2026-12-24): Bloomberg-style lines from official sources (KAP, TCMB,
-- BDDK, Resmî Gazete); newspapers appear as headline + link only. One row is
-- one line. Written straight to D1 by scripts/sync_news_feed.py
-- (refresh-news-feed.yml, hourly on weekdays), never through the pipeline
-- snapshot: the hourly run must not download it, and news_items keeps its own
-- owner. A line that is already stored unchanged is not written again.
--
-- WITHOUT ROWID: a line costs two billed writes (the row and one index).
CREATE TABLE IF NOT EXISTS news_feed (
    source        TEXT NOT NULL,            -- 'kap'|'tcmb_data'|'tcmb'|'bddk'|'resmigazete'|'press'
    external_id   TEXT NOT NULL,            -- source-stable id
    published_at  TEXT NOT NULL,            -- ISO-8601 UTC
    has_time      INTEGER NOT NULL,         -- 0 = the source gives a date and no clock time
    outlet        TEXT NOT NULL,            -- name printed on the line: 'KAP', 'TCMB', 'Bloomberg HT'
    title         TEXT NOT NULL,            -- Turkish headline
    title_en      TEXT,                     -- only for lines we compose from data; NULL = no English version
    url           TEXT NOT NULL,            -- the original
    bank_tickers  TEXT,                     -- comma-joined bank codes; NULL = no bank named
    fetched_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source, external_id)
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS idx_news_feed_published ON news_feed (published_at);

-- One row per feed: when it was last read, and when it last failed to answer.
-- The page names a source that has gone quiet; the job alerts once per outage.
CREATE TABLE IF NOT EXISTS news_feed_sources (
    feed          TEXT PRIMARY KEY,         -- 'kap', 'press:bloomberght', …
    label         TEXT NOT NULL,            -- printed name
    checked_at    TEXT NOT NULL,            -- last attempt
    ok_at         TEXT,                     -- last attempt that returned items; NULL = never
    failures      INTEGER NOT NULL DEFAULT 0, -- attempts in a row without items; 0 = the last one was fine
    last_error    TEXT                      -- NULL = the last attempt was fine
) WITHOUT ROWID;
