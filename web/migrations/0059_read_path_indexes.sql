-- 0059_read_path_indexes
-- Composite indexes for the sector pages' "latest month at or before" reads.
--
-- WHY: since the "Data as of" month links shipped (2026-12-11), crawlers fetch
-- every page at hundreds of ?asof= months. Each month is its own KV cache key,
-- so each one runs these queries against D1, and without an index that leads
-- on the filtered columns every call scanned the whole table, twice (the MAX
-- subquery and the outer read). Measured on the D1 Insights panel 2026-12-19:
-- the other_data table-14 query read ~840k rows per call (the table holds
-- 420k), and D1 rows read went from 7.9B in the Nov 11 - Dec 10 cycle to
-- 31.6B in the first nine days of the next, $6.60 over the allowance.
-- These are the three indexes Cloudflare's own recommendations named.
--
-- Write cost: building them bills about one row written per table row
-- (loans 117k + other_data 420k + weekly_series 785k, ~1.3M one-off), and
-- every later push to these tables bills one more row per row written.

CREATE INDEX IF NOT EXISTS idx_loans_table_bank_ccy_period
    ON loans(table_number, bank_type_code, currency, year, month);

CREATE INDEX IF NOT EXISTS idx_other_table_bank_ccy_period
    ON other_data(table_number, bank_type_code, currency, year, month);

CREATE INDEX IF NOT EXISTS idx_weekly_item_bank_ccy_date
    ON weekly_series(item_id, bank_type_code, currency, period_date);
