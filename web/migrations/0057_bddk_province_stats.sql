-- 0057_bddk_province_stats
-- The FinTürk lane: BDDK's banking statistics by province and bank group.
--
-- WHY: every figure on the site was national. BDDK publishes, quarterly since
-- 2007-12, loans, deposits, retail credit, selected sector loans, branches,
-- per-capita figures and gold balances for each of the 81 provinces and for
-- each bank group (FinTürk, bddk.org.tr/BultenFinTurk). This table holds them
-- for the Regions page and its map.
--
-- One row per period × province × bank group; the tables sit side by side.
--   period         'YYYY-MM', the quarter-end month
--   province_code  licence plate '01'..'81'; 'abroad' for BDDK's YURT DIŞI row
--   bank_group     sector | deposit | dev_inv | participation | state |
--                  private | foreign  (deposit + dev_inv + participation =
--                  sector = state + private + foreign, checked on every load)
--   province_name  as BDDK prints it
-- Money columns are thousand TL as published; *_per_capita columns are TL per
-- person; branches is a count; population_per_branch persons.
-- NULL means BDDK printed no value; a printed zero stays 0.
--
-- Natural key: (period, province_code, bank_group). The writer compares before
-- writing, so re-reading an unchanged quarter writes nothing.
-- Mirrors src/finturk/schema.py verbatim.

CREATE TABLE IF NOT EXISTS bddk_province_stats (
    period        TEXT NOT NULL,
    province_code TEXT NOT NULL,
    bank_group    TEXT NOT NULL,
    province_name TEXT NOT NULL,
    loans_total REAL,
    loans_performing REAL,
    loans_npl REAL,
    loans_noncash REAL,
    deposits_savings REAL,
    deposits_savings_tl REAL,
    deposits_savings_fc REAL,
    deposits_other REAL,
    deposits_other_tl REAL,
    deposits_other_fc REAL,
    deposits_total REAL,
    retail_vehicle REAL,
    retail_housing REAL,
    retail_overdraft REAL,
    retail_other_consumer REAL,
    retail_cards REAL,
    retail_npl_vehicle REAL,
    retail_npl_housing REAL,
    retail_npl_other_consumer REAL,
    sector_food REAL,
    sector_construction REAL,
    sector_metal REAL,
    sector_financial REAL,
    sector_textile REAL,
    sector_wholesale REAL,
    sector_tourism REAL,
    sector_agriculture REAL,
    sector_energy REAL,
    sector_shipping REAL,
    sector_npl_food REAL,
    sector_npl_construction REAL,
    sector_npl_metal REAL,
    sector_npl_financial REAL,
    sector_npl_textile REAL,
    sector_npl_wholesale REAL,
    sector_npl_tourism REAL,
    sector_npl_agriculture REAL,
    sector_npl_energy REAL,
    sector_npl_shipping REAL,
    retail_npl_cards REAL,
    sector_noncash_food REAL,
    sector_noncash_construction REAL,
    sector_noncash_metal REAL,
    sector_noncash_financial REAL,
    sector_noncash_textile REAL,
    sector_noncash_wholesale REAL,
    sector_noncash_tourism REAL,
    sector_noncash_agriculture REAL,
    sector_noncash_energy REAL,
    sector_noncash_shipping REAL,
    branches INTEGER,
    population_per_branch INTEGER,
    loans_per_capita REAL,
    npl_per_capita REAL,
    savings_per_capita REAL,
    deposits_per_capita REAL,
    gold_loans REAL,
    gold_deposits_real REAL,
    gold_deposits_legal REAL,
    gold_deposits_total REAL,
    downloaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (period, province_code, bank_group)
);

CREATE INDEX IF NOT EXISTS idx_bddk_province_stats_group ON bddk_province_stats(bank_group, period);
