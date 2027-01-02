"""Branches, staff and the free provision, which the reports state in a sentence and in no table."""

from __future__ import annotations

import sqlite3

import pytest

from src.audit_reports import note_table_sentences as S

KEY = ("AKBNK", "2025Q4", "unconsolidated")


def counts(*pages):
    return {f["item"]: f for f in S.read_counts(dict(enumerate(pages, 1)))}


def provision(text, factor=1, key=KEY):
    return S.read_free_provision({1: "Kapak", 7: text}, key, factor)


def test_each_count_keeps_its_page_its_sentence_and_the_year_end_before():
    got = counts(
        "Kapak",
        "Banka’nın hizmet türü ve faaliyet alanları. Banka, 30 Haziran 2021 tarihi itibarıyla yurt içinde 228 (31 Aralık 2020: 227),"
        " yurt dışında 2 (31 Aralık 2020: 2) şubesi ve 3.390 (31 Aralık 2020: 3.680) personeli ile faaliyet göstermektedir. Başka bir cümle.",
    )
    assert {k: (f["value"], f["before"], f["page"]) for k, f in got.items()} == {
        "branches_domestic": (228, 227, 2), "branches_foreign": (2, 2, 2), "personnel": (3390, 3680, 2),
    }  # the total is not printed, so it is not stated
    assert got["personnel"]["sentence"].startswith("Banka, 30 Haziran") and got["personnel"]["sentence"].endswith("göstermektedir.")


def test_the_branches_of_a_subsidiary_are_not_the_banks():
    """İşbank's report names its 1,201 branches and then one branch of a subsidiary in the Netherlands."""
    got = counts(
        "Şube ve Personel Bilgileri: 30.09.2021 itibarıyla Banka’nın toplam şube sayısı 1.201, toplam personel sayısı ise 22.890’dır."
        " 1.201 şubenin 1.179’u yurt içi, 22’si ise yurt dışı şubedir. İşbank AG Almanya’da 9, Hollanda’da 1 şube ile faaliyet göstermektedir."
    )
    assert {k: f["value"] for k, f in got.items()} == {"branches_domestic": 1179, "branches_foreign": 22, "branches_total": 1201, "personnel": 22890}


def test_a_bank_that_states_nothing_has_nothing():
    assert counts("Banka’nın şubeleri hakkında açıklama yapılmamıştır.") == {}


@pytest.mark.parametrize(("text", "value", "before"), [
    ("serbest karşılık tutarının 400,000 TL’si cari dönemde ve 1,072,000 TL’si geçmiş dönemlerde kayıtlara alınmış olup toplam tutar 1,472,000 TL’dir (31 Aralık 2020: 1,072,000 TL).", 1472000, 1072000),
    ("(*) 1,017,664 Bin TL tutarında muhtemel riskler için ayrılan serbest karşılığı içermektedir (31 Aralık 2024 – 1,414,064 Bin TL).", 1017664, 1414064),
    ("olmak üzere toplam 3,100,000 TL (31 Aralık 2019: 2,500,000 TL) Muhtemel Riskler için Ayrılan Serbest Karşılık tutarını içermektedir.", 3100000, 2500000),
    ("390.000 TL ile (31 Aralık 2023: Bulunmamaktadır) muhtelif riskler için ayrılan serbest karşılıklardan oluşmaktadır.", 390000, 0),
    ("Muhtemel riskler için ayrılan serbest karşılık - 20,000 İkramiye karşılığı 21,483 17,800", 0, 20000),
    ("56.378 bin TL tutarındaki kısmı cari dönemde iptal edilen 138.622 bin TL tutarındaki serbest karşılığı içermektedir.", 138622, None),
    ("tamamı geçmiş yıllarda ayrılan 10.000.000 bin TL tutarındaki serbest karşılık cari yılda iptal edilmiştir.", 0, None),
])  # fmt: skip
def test_the_stock_is_told_from_what_was_added_or_cancelled(text, value, before):
    got = provision(text)
    assert (got["value"], got["before"], got["page"]) == (value, before, 7)


def test_an_amount_in_millions_is_stored_in_thousands_and_silence_is_no_zero():
    text = "toplam 1.250 TL tutarında serbest karşılığı içermektedir (31 Aralık 2025: 1.100 TL)."
    assert provision(text, factor=1000)["value"] == 1_250_000
    assert provision("Banka’nın diğer karşılıkları aşağıdadır.") is None


def report(period, kind="unconsolidated", **figures):
    said = [dict(item=k, value=v, before=b, page=1, sentence="") for k, (v, b) in figures.items()]
    return dict(bank="AKBNK", period=period, kind=kind, said=said)


def verdicts(*filings):
    S.judge_sentences(list(filings))
    return {(x["period"], f["item"]): (f["verdict"], f["evidence"]) for x in filings for f in x["said"]}


def test_a_later_report_confirms_a_year_end_or_contradicts_it():
    got = verdicts(report("2024Q4", personnel=(3000, None)), report("2025Q1", personnel=(3050, 3000)))
    assert got["2024Q4", "personnel"] == ("proven", "report") and got["2025Q1", "personnel"][0] == "read"
    assert verdicts(report("2024Q4", personnel=(3000, None)), report("2025Q2", personnel=(3050, 2800)))["2024Q4", "personnel"] == ("doubtful", "!report")


def test_branches_add_up_and_a_leap_between_two_like_neighbours_is_doubtful():
    whole = dict(branches_domestic=(997.0, None), branches_foreign=(22.0, None), branches_total=(1019.0, None))
    assert verdicts(report("2026Q1", **whole))["2026Q1", "branches_total"] == ("proven", "sum")
    leap = verdicts(*(report(p, branches_total=(v, None)) for p, v in (("2025Q3", 1029), ("2025Q4", 1), ("2026Q1", 1019))))
    assert leap["2025Q4", "branches_total"] == ("doubtful", "!neighbours") and leap["2026Q1", "branches_total"][0] == "read"


def test_the_pages_are_read_from_the_capture(tmp_path):
    con = sqlite3.connect(tmp_path / "c.db")
    con.execute("create table bank_audit_document_lines (bank_ticker, period, kind, page, line_order, text)")
    con.executemany("insert into bank_audit_document_lines values (?,?,?,?,?,?)", [(*KEY, 9, 2, "şubesi bulunmaktadır."), (*KEY, 9, 1, "Banka’nın yurt içinde 76")])
    con.commit()
    (got, total) = S.read_sentences(str(tmp_path / "c.db"), KEY, None)
    assert (got["item"], got["value"], got["page"], got["sentence"]) == ("branches_domestic", 76, 9, "Banka’nın yurt içinde 76 şubesi bulunmaktadır.")
    assert total["item"] == "branches_total"
