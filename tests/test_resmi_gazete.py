"""Resmî Gazete scraper + banking filter (src/news/sources/resmi_gazete.py).

The labelled titles come from the full-2026 filter test Salim asked for
("Peki bizim yapacağın süzgeç doğru çalışacak mı?"): every row must land in
the category it was labelled with, or be dropped."""
import json
from datetime import date
from pathlib import Path

import pytest

from src.news.sources import resmi_gazete as rg

FIX = Path(__file__).parent / "fixtures" / "resmi_gazete"
LABELS = json.loads((FIX / "labels_2026.json").read_text(encoding="utf-8"))["rows"]


@pytest.mark.parametrize("row", LABELS, ids=lambda r: r["title"][:50])
def test_2026_labels(row):
    assert rg.classify(row["title"], row["issuer"]) == row["expect"]


def test_issuer_keeps_a_central_bank_act_with_no_banking_word():
    title = "Bazı Tebliğlerin Yürürlükten Kaldırılmasına Dair Tebliğ"
    assert rg.classify(title) is None
    assert rg.classify(title, "Türkiye Cumhuriyet Merkez Bankasından:") == "regulation"
    assert rg.classify(title, "Bankacılık Düzenleme ve Denetleme Kurumundan:") == "regulation"


def test_tmsf_regulation_stays_but_fund_board_needs_a_bank():
    reg = "Tasarruf Mevduatı Sigorta Fonu Tarafından Sigortalanan Mevduat ve Katılım Fonları ile Primlere İlişkin Yönetmelik"
    assert rg.classify(reg, "Tasarruf Mevduatı Sigorta Fonundan:") == "regulation"
    board = "Tasarruf Mevduatı Sigorta Fonu Fon Kurulunun 01/01/2027 Tarihli ve 2027/1 Sayılı Kararı"
    assert rg.classify(board) is None
    assert rg.classify(board + " (X Bankası A.Ş.)") == "tmsf"


def _index():
    return (FIX / "20261218.htm").read_bytes().decode(rg.ENCODING)


def test_parse_index_finds_acts_sections_and_issue():
    idx = rg.parse_index(_index(), "https://www.resmigazete.gov.tr/eskiler/2026/12/20261218.htm")
    assert idx["issue"] == 33464
    hrefs = [a["href"] for a in idx["acts"]]
    # Both link shapes (<a><font>–– title</font></a> and <font><a>–– title</a></font>),
    # PDFs included; the notices and the FX table are not acts.
    assert hrefs == ["20261218-1.htm", "20261218-2.htm", "20261218-7.htm", "20261218-8.htm",
                     "20261218-10.htm", "20261218-12.pdf", "20261218-13.pdf"]
    card = next(a for a in idx["acts"] if a["href"] == "20261218-8.htm")
    assert card["title"].startswith("Kredi Kartı İşlemlerinde Uygulanacak Azami Faiz")
    assert card["section"] == "TEBLİĞLER"
    assert card["url"] == "https://www.resmigazete.gov.tr/eskiler/2026/12/20261218-8.htm"
    assert next(a for a in idx["acts"] if a["href"] == "20261218-13.pdf")["section"] == "YARGITAY KARARLARI"


def test_issuer_and_body_from_an_act():
    lines = rg.act_lines((FIX / "20261218-8.htm").read_bytes().decode(rg.ENCODING))
    issuer = rg.issuer_of(lines)
    assert issuer == "Türkiye Cumhuriyet Merkez Bankasından:"
    body = rg.body_of(lines, issuer)
    assert body.startswith(issuer) and "Sayı : 33464" not in body and "MADDE 1-" in body


def test_external_ids():
    assert rg.external_id("20261218-8.htm") == "RG20261218-8"
    assert rg.external_id("20260630M1-1.pdf") == "RG20260630M1-1"
    assert rg.index_urls(date(2026, 6, 30))[:2] == [
        "https://www.resmigazete.gov.tr/eskiler/2026/06/20260630.htm",
        "https://www.resmigazete.gov.tr/eskiler/2026/06/20260630M1.htm"]


class _Resp:
    def __init__(self, status, content=b""):
        self.status_code, self.content = status, content
        self.ok = status == 200


class _Session:
    """Serves the fixtures; anything else is a 404."""
    def get(self, url, **_):
        name = url.rsplit("/", 1)[-1]
        p = FIX / name
        return _Resp(200, p.read_bytes()) if p.exists() else _Resp(404)


def test_fetch_day_end_to_end():
    items, stats = rg.fetch_day(date(2026, 12, 18), _Session(), workers=2)
    assert stats == {"issues": 1, "acts": 7, "kept": 2}
    assert [(i.external_id, i.category) for i in items] == [
        ("RG20261218-8", "regulation"), ("RG20261218-10", "regulation")]
    card = items[0]
    assert card.source == "resmigazete" and card.language == "tr"
    assert card.published_at == "2026-12-18T00:00:00+00:00"
    assert json.loads(card.raw_json)["issuer"] == "Türkiye Cumhuriyet Merkez Bankasından:"
    assert "otuz bin" in card.body_text


def test_no_issue_that_day_is_empty_not_an_error():
    items, stats = rg.fetch_day(date(2026, 12, 25), _Session())
    assert items == [] and stats["issues"] == 0


def test_fetch_window_counts_days(monkeypatch):
    seen = []
    monkeypatch.setattr(rg, "fetch_day", lambda d, s: (seen.append(d) or ([], {"issues": 1, "acts": 2, "kept": 0})))
    _, totals = rg.fetch(days_back=3, today=date(2026, 12, 18))
    assert sorted(seen) == [date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18)]
    assert totals == {"days": 3, "issues": 3, "acts": 6, "kept": 0}
