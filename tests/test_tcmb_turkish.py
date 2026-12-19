"""The TCMB lane reads TCMB's Turkish site (2026-12-19).

Salim's rule: the regulation source is single-language and Turkish, because the
originals are Turkish; the English page is a translation of it. These tests pin
the pieces that switch carries: the Turkish list/body parsers (on saved TCMB
pages), the date pairing of TCMB's own English titles, the upsert that no longer
re-stamps unchanged rows, the retirement of the English-site rows, the title
translation's digit gate, the briefing's bilingual figure gate, and the fact
checklist read from Turkish releases.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from src.news import briefing_facts  # noqa: E402
from src.news.briefing_validate import bilingual_mismatch, pct_values  # noqa: E402
from src.news.loader import NewsItem, upsert_items  # noqa: E402
from src.news.schema import init_schema  # noqa: E402
from src.news.sources import tcmb  # noqa: E402
from src.news.translate import faithful, pending, store, store_official_tcmb  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "tcmb_tr"


def _page(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


# --- scraper -----------------------------------------------------------------

def test_turkish_list_gives_duy_ids_dates_and_unescaped_titles():
    items = tcmb.parse_list(_page("list-2026.html"), "tr")
    assert len(items) > 40
    ids = [it.external_id for it in items]
    assert all(i.startswith("DUY2026-") for i in ids)
    assert len(set(ids)) == len(ids)
    by_id = {it.external_id: it for it in items}
    rate = by_id["DUY2026-53"]
    assert rate.title == "Faiz Oranlarına İlişkin Basın Duyurusu"
    assert rate.published_at.startswith("2026-12-10")
    assert rate.language == "tr"
    assert "/TR/TCMB+TR/" in rate.url
    # Entities decoded: no "&rsquo;" or "&#39;" reaches the stored title.
    assert not any("&" in it.title and ";" in it.title for it in items)


def test_turkish_body_is_not_cut_at_the_bank_name():
    """Turkish bodies OPEN with "Türkiye Cumhuriyet Merkez Bankası", which was
    the English page's footer marker — it cut every Turkish body to nothing."""
    body = tcmb.body_from_html(_page("DUY2026-49.html"))
    assert body.startswith("Türkiye Cumhuriyet Merkez Bankası")
    assert "| Büyüme Sınırları (Sekiz Haftalık) | Önceki Oran | Yeni Oran |" in body
    assert "| KOBİ dışı işletmelere kullandırılan Türk lirası krediler | %2 | %2,5 |" in body
    assert "Adres:" not in body


def test_rate_decision_body_states_the_policy_rate():
    body = tcmb.body_from_html(_page("DUY2026-53.html"))
    assert "politika faizi olan bir hafta vadeli repo ihale faiz oranının" in body.lower()


def test_english_titles_pair_by_day_only_when_counts_match():
    def it(ext, day, title):
        return NewsItem(source="tcmb", external_id=ext, published_at=f"{day}T00:00:00Z",
                        title=title, url="u", language="tr")
    tr = [it("DUY2026-50", "2026-11-26", "a"), it("DUY2026-51", "2026-11-26", "b"),
          it("DUY2026-49", "2026-11-11", "c"), it("DUY2026-48", "2026-11-05", "d")]
    en = [it("ANO2026-49", "2026-11-26", "A"), it("ANO2026-48", "2026-11-26", "B"),
          it("ANO2026-47", "2026-11-11", "C")]
    # 26 Nov: two and two, paired in number order; 11 Nov: one and one;
    # 5 Nov: TCMB published no English version, so no title is invented.
    assert tcmb.pair_english_titles(tr, en) == {
        "DUY2026-50": "B", "DUY2026-51": "A", "DUY2026-49": "C"}
    # Unequal counts on a day: no guess.
    assert "DUY2026-49" not in tcmb.pair_english_titles(
        tr, en + [it("ANO2026-46", "2026-11-11", "X")])


# --- loader + retirement -----------------------------------------------------

@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    init_schema(c)
    return c


def _item(ext="DUY2026-53", url="https://tr/DUY2026-53", body=None, title="Faiz"):
    return NewsItem(source="tcmb", external_id=ext, published_at="2026-12-10T00:00:00Z",
                    title=title, url=url, language="tr", body_text=body, raw_json="{}")


def test_upsert_skips_unchanged_rows(conn):
    assert upsert_items(conn, [_item(body="metin")]) == 1
    assert upsert_items(conn, [_item(body="metin")]) == 0
    # A list-only resync (no body) of the same page writes nothing either.
    assert upsert_items(conn, [_item(body=None)]) == 0
    assert conn.execute("SELECT body_text FROM news_items").fetchone()[0] == "metin"


def test_upsert_drops_the_body_when_the_page_moves(conn):
    upsert_items(conn, [_item(url="https://en/ANO", body="English body")])
    upsert_items(conn, [_item(url="https://tr/DUY2026-53", body=None)])
    assert conn.execute("SELECT body_text FROM news_items").fetchone()[0] is None


def test_english_rows_retire_only_once_turkish_rows_cover_them(conn):
    from sync_news import _retire_english_tcmb

    upsert_items(conn, [_item(ext="ANO2026-01", url="e1"), _item(ext="ANO2026-02", url="e2")])
    upsert_items(conn, [_item(ext="DUY2026-01", url="t1", body="metin")])
    assert _retire_english_tcmb(conn) == 0          # a partial Turkish fetch keeps them
    upsert_items(conn, [_item(ext="DUY2026-02", url="t2")])
    assert _retire_english_tcmb(conn) == 0          # listed, but its body is not in yet
    upsert_items(conn, [_item(ext="DUY2026-02", url="t2", body="metin")])
    assert _retire_english_tcmb(conn) == 2
    left = [r[0] for r in conn.execute("SELECT external_id FROM news_items ORDER BY 1")]
    assert left == ["DUY2026-01", "DUY2026-02"]
    queued = [r[0] for r in conn.execute("SELECT sql FROM d1_pending_deletes ORDER BY 1")]
    assert queued == [
        "DELETE FROM news_items WHERE source = 'tcmb' AND external_id = 'ANO2026-01';",
        "DELETE FROM news_items WHERE source = 'tcmb' AND external_id = 'ANO2026-02';",
    ]
    assert _retire_english_tcmb(conn) == 0          # idempotent


# --- title translations ------------------------------------------------------

def test_translation_must_keep_every_number():
    tr = "(12.03.2026 - 11428) Siemens Finansman A.Ş.'ye faaliyet izni verilmesine ilişkin Kurul Kararı"
    assert faithful(tr, "(12.03.2026 - 11428) Board Decision on the Operating License of Siemens Finansman A.Ş.")
    assert not faithful(tr, "(12.03.2026 - 11248) Board Decision on Siemens Finansman A.Ş.")
    assert not faithful(tr, "")
    assert faithful("%4,5 olan sınır", "the cap of 4.5%")


def test_official_titles_store_once_and_pending_skips_them(conn):
    upsert_items(conn, [_item(ext="DUY2026-53", url="t53", title="Faiz Oranlarına İlişkin Basın Duyurusu"),
                        _item(ext="DUY2026-54", url="t54", title="Makale Yarışması")])
    assert store_official_tcmb(conn, {"DUY2026-53": "Press Release on Interest Rates"}) == 1
    assert store_official_tcmb(conn, {"DUY2026-53": "Press Release on Interest Rates"}) == 0
    assert [r[1] for r in pending(conn)] == ["DUY2026-54"]
    # A title TCMB later edits is translated again.
    conn.execute("UPDATE news_items SET title = 'Faiz Kararı' WHERE external_id = 'DUY2026-53'")
    assert sorted(r[1] for r in pending(conn)) == ["DUY2026-53", "DUY2026-54"]
    assert store(conn, [("tcmb", "DUY2026-54", "Paper Contest", "Makale Yarışması", "m")]) == 1


# --- briefing: one bullet, two languages -------------------------------------

def test_pct_values_reads_turkish_and_english_forms():
    assert pct_values("yüzde 35,5 ve %4,5; ayrıca 3.5% ile 40 percent") == {"35.5", "4.5", "3.5", "40"}
    # A year or an id next to a percent sign is not a percentage.
    assert pct_values("Ağustos 2026 %40") == {"40"}
    assert pct_values("tcmb:DUY2026-53") == set()


def test_bilingual_mismatch_compares_percentages_only():
    assert not bilingual_mismatch(
        "Politika faizi yüzde 37'den yüzde 36'ya indirildi (22 Ekim 2026).",
        "The policy rate was cut from 37% to 36% (October 22, 2026).")
    assert bilingual_mismatch(
        "KOBİ kredilerinde büyüme sınırı yüzde 5,5.",
        "The growth cap for SME loans is 5%.")


def test_clean_bullets_requires_both_languages_and_matching_figures():
    from summarize_regulations import clean_bullets

    out = clean_bullets([
        {"text_tr": "Politika faizi yüzde 36.", "text": "The policy rate is 36%.", "source_ids": ["tcmb:DUY2026-53"]},
        {"text": "English only, 36%.", "source_ids": ["x"]},
        {"text_tr": "Sınır yüzde 3,5.", "text": "The cap is 3%.", "source_ids": ["y"]},
    ])
    assert out == [{"text": "The policy rate is 36%.", "text_tr": "Politika faizi yüzde 36.",
                    "source_ids": ["tcmb:DUY2026-53"]}]


# --- fact checklist from Turkish releases ------------------------------------

def _feed(ext, date, title, body):
    return {"id": f"tcmb:{ext}", "date": date, "title": title, "body": body}


def test_checklist_refreshes_from_turkish_releases():
    import copy

    items = [
        _feed("DUY2026-06", "2026-01-31", "Makroihtiyati Çerçeveye İlişkin Basın Duyurusu",
              "- Yabancı para kredilerde sekiz haftalık dönemler için yüzde 1 olan büyüme sınırı "
              "yüzde 0,5’e düşürülmüştür.\n- Tüketicilere tahsis edilen kredili mevduat hesabı "
              "limitlerine büyüme sınırı getirilerek sekiz haftalık dönemler için büyüme sınırı "
              "yüzde 2 olarak belirlenmiştir."),
        _feed("DUY2026-11", "2026-03-01", "Türk Lirası Likidite Yönetimine İlişkin Basın Duyurusu",
              "1 hafta vadeli repo ihalelerine bir süreliğine ara verilmesi kararlaştırılmıştır."),
        _feed("DUY2026-35", "2026-08-23", "Türk Lirası Likidite Yönetimine İlişkin Basın Duyurusu",
              "1 Mart 2026 tarihinde ara verilen bir hafta vadeli repo ihalelerine tekrar "
              "başlanmasına karar verilmiştir."),
        _feed("DUY2026-43", "2026-10-01", "Makroihtiyati Çerçeveye İlişkin Basın Duyurusu",
              "- KOBİ kredileri için yüzde 4,5 olan büyüme sınırı yüzde 5’e yükseltilmiştir."),
        _feed("DUY2026-45", "2026-10-22", "Faiz Oranlarına İlişkin Basın Duyurusu",
              "Kurul, politika faizi olan bir hafta vadeli repo ihale faiz oranının yüzde 37’den "
              "yüzde 36’ya indirilmesine karar vermiştir. Kurul, Merkez Bankası gecelik vadede borç "
              "verme faiz oranını yüzde 40’tan yüzde 39’a, gecelik vadede borçlanma faiz oranını ise "
              "yüzde 35,5’ten yüzde 34,5’e indirmiştir."),
        _feed("DUY2026-49", "2026-11-11", "Makroihtiyati Çerçeveye İlişkin Basın Duyurusu",
              tcmb.body_from_html(_page("DUY2026-49.html"))),
        _feed("DUY2026-51", "2026-11-26", "Türk Lirası Likidite Yönetimine İlişkin Basın Duyurusu",
              "Bir hafta vadeli repo ihalelerine geçici olarak ara verilmesi kararlaştırılmıştır."),
        _feed("DUY2026-53", "2026-12-10", "Faiz Oranlarına İlişkin Basın Duyurusu",
              tcmb.body_from_html(_page("DUY2026-53.html"))),
    ]
    facts = copy.deepcopy(briefing_facts.FACTS)
    briefing_facts.refresh_facts(items, facts)
    got = {f["id"]: (f["value"], f["stale"]) for f in facts}
    assert got["policy_rate"] == ("36", "37")
    assert got["on_lending"] == ("39", "40")
    assert got["on_borrowing"] == ("34.5", "35.5")
    assert got["loan_fx"] == ("0.5", "1")
    assert got["loan_overdraft"][0] in ("1", "2")   # 2% introduced; the hand list knows 1%
    assert got["loan_sme"] == ("5.5", "5")
    assert got["loan_nonsme"] == ("2.5", "2")
    assert got["loan_general"] == ("3.5", "3")
    assert got["loan_vehicle"] == ("3.5", "3")
    repo = next(f for f in facts if f["id"] == "repo_suspended")
    assert "suspended" in repo["source"] and "DUY2026-51" in repo["source"]


def test_english_title_with_turkiye_stays_on_the_english_path():
    """"Türkiye" has a ü; it must not route an English title to the Turkish reader."""
    obs = briefing_facts._observations([
        _feed("ANO2026-24", "2026-06-11", "Press Release on Interest Rates — Central Bank of the Republic of Türkiye",
              "The Committee has decided to keep the policy rate (the one-week repo auction rate) at 37 percent.")])
    assert [(o[0], o[2]) for o in obs] == [("policy_rate", "37")]
