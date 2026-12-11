"""SQLite + D1 schema for the FinTürk lane: `bddk_province_stats`.

One row per quarter × province × bank group, holding BDDK's FinTürk tables side
by side (loans, deposits, retail credit, selected sector loans, branches and
per-capita figures, gold). Wide on purpose: about 574 rows a quarter instead of
~44k in a long layout, so the whole history since 2007-12 is ~44k D1 rows.

Units are as published:
- money columns are **thousand TL** (the bulletin's "Bin TL");
- `branches` is a count, `population_per_branch` persons;
- `*_per_capita` columns are **TL per person**.

NULL means BDDK printed no value for that cell (development banks take no
deposits, the gold table starts later than the others). A printed zero stays 0.

FinTürk's own ratio table (Oranlar) is not stored: its three headline ratios
are exact quotients of stored columns, so the scraper uses them as a check on
the column mapping instead.

`province_code` is the licence-plate number ('01'…'81') so the web map can join
on it; BDDK's "YURT DIŞI" row (branches abroad) is 'abroad'.
`bank_group` is a slug, not BDDK's numeric code, because FinTürk's codes mean
different groups from the monthly bulletin's.

Mirrors web/migrations/0057_bddk_province_stats.sql verbatim.
"""
from __future__ import annotations

import sqlite3

# Source column → stored column, per FinTürk table number. The scraper refuses
# a column it does not know, so a renamed or added BDDK column fails loudly.
COLUMNS: dict[int, tuple[tuple[str, str], ...]] = {
    1: (
        ("Toplam Nakdi Krediler", "loans_total"),
        ("Nakdi Krediler", "loans_performing"),
        ("Takipteki Alacaklar", "loans_npl"),
        ("Gayrinakdi Krediler", "loans_noncash"),
    ),
    2: (
        ("Tasarruf Mevduatı", "deposits_savings"),
        ("Tasarruf Mevduatı (TL)", "deposits_savings_tl"),
        ("Tasarruf Mevduatı (DTH)", "deposits_savings_fc"),
        ("Diğer Mevduat", "deposits_other"),
        ("Diğer Mevduat (TL)", "deposits_other_tl"),
        ("Diğer Mevduat (DTH)", "deposits_other_fc"),
        ("Toplam Mevduat", "deposits_total"),
    ),
    3: (
        ("Taşıt Kredisi", "retail_vehicle"),
        ("Konut Kredisi", "retail_housing"),
        ("Kredili Mevduat Hesabı", "retail_overdraft"),
        ("Diğer Tüketici Kredileri", "retail_other_consumer"),
        ("Bireysel Kredi Kartları", "retail_cards"),
        ("Takipteki Taşıt Kredisi", "retail_npl_vehicle"),
        ("Takipteki Konut Kredisi", "retail_npl_housing"),
        ("Takipteki Diğer Tüketici Kredileri", "retail_npl_other_consumer"),
    ),
    4: (
        ("Gıda Meşrubat ve Tütün", "sector_food"),
        ("İnşaat", "sector_construction"),
        ("Metal ve İşlenmiş Maden", "sector_metal"),
        ("Finansal Kuruluşlar", "sector_financial"),
        ("Tekstil ve Tekstil Ürünleri", "sector_textile"),
        ("Toptan Ticaret ve Komisyonculuk", "sector_wholesale"),
        ("Turizm", "sector_tourism"),
        ("Ziraat ve Balıkçılık", "sector_agriculture"),
        ("Enerji", "sector_energy"),
        ("Denizcilik", "sector_shipping"),
        ("Takipteki Gıda Meşrubat ve Tütün", "sector_npl_food"),
        ("Takipteki İnşaat", "sector_npl_construction"),
        ("Takipteki Metal ve İşlenmiş Maden", "sector_npl_metal"),
        ("Takipteki Finansal Kuruluşlar", "sector_npl_financial"),
        ("Takipteki Tekstil ve Tekstil Ürünleri", "sector_npl_textile"),
        ("Takipteki Toptan Ticaret ve Komisyonculuk", "sector_npl_wholesale"),
        ("Takipteki Turizm", "sector_npl_tourism"),
        ("Takipteki Ziraat ve Balıkçılık", "sector_npl_agriculture"),
        ("Takipteki Enerji", "sector_npl_energy"),
        ("Takipteki Denizcilik", "sector_npl_shipping"),
        ("Takipteki Kredi Kartları", "retail_npl_cards"),
        ("Gayrinakdi Gıda Meşrubat ve Tütün", "sector_noncash_food"),
        ("Gayrinakdi İnşaat", "sector_noncash_construction"),
        ("Gayrinakdi Metal ve İşlenmiş Maden", "sector_noncash_metal"),
        ("Gayrinakdi Finansal Kuruluşlar", "sector_noncash_financial"),
        ("Gayrinakdi Tekstil ve Tekstil Ürünleri", "sector_noncash_textile"),
        ("Gayrinakdi Toptan Ticaret ve Komisyonculuk", "sector_noncash_wholesale"),
        ("Gayrinakdi Turizm", "sector_noncash_tourism"),
        ("Gayrinakdi Ziraat ve Balıkçılık", "sector_noncash_agriculture"),
        ("Gayrinakdi Enerji", "sector_noncash_energy"),
        ("Gayrinakdi Denizcilik", "sector_noncash_shipping"),
    ),
    6: (
        ("Yurtiçi Şube Sayısı", "branches"),
        ("Şubeye Düşen Nüfus", "population_per_branch"),
        ("Kişi Başı Nakdi Kredi", "loans_per_capita"),
        ("Kişi Başı Takipteki Alacak", "npl_per_capita"),
        ("Kişi Başı Tasarruf Mevduatı", "savings_per_capita"),
        ("Kişi Başı Toplam Mevduat", "deposits_per_capita"),
    ),
    7: (
        ("Altın Kredileri", "gold_loans"),
        ("Altın Mevduatı-Gerçek Kişi", "gold_deposits_real"),
        ("Altın Mevduatı-Tüzel Kişi", "gold_deposits_legal"),
        ("Toplam Altın Mevduatı", "gold_deposits_total"),
    ),
}

STORED_COLUMNS: tuple[str, ...] = tuple(col for t in sorted(COLUMNS) for _, col in COLUMNS[t])

# Comment-free inside the parens so both sides stay byte-comparable.
DDL = """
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
"""


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(DDL)
    conn.commit()
