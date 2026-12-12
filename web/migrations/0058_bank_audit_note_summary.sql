-- Small per-filing summaries of audit-report notes that are captured and
-- minted locally (scripts/graduations/build_*_full.py over the document
-- layer) but never published whole: deposits by maturity band, deposits
-- inside / above the insurance limit, and loans to the bank's own risk group.
--
-- LONG: one row per (filing, metric), amount in thousand TL as minted. A
-- metric the filing did not print has no row (never a zero). Written by
-- scripts/build_note_summaries.py into data/bank_audit_notes.db (the "notes"
-- lane snapshot, state/bank_audit_notes.db.gz); `derived_at` moves only when
-- a partition's values change, so push_to_d1 ships changed filings only.
CREATE TABLE IF NOT EXISTS bank_audit_note_summary (
    bank_ticker  TEXT NOT NULL,
    period       TEXT NOT NULL,
    kind         TEXT NOT NULL,
    metric       TEXT NOT NULL,
    amount       REAL NOT NULL,
    source_table TEXT NOT NULL,
    derived_at   TEXT,
    PRIMARY KEY (bank_ticker, period, kind, metric)
);
