"""Tables a filing prints as photographs (`pictured_tables.py`)."""

import json

import fitz
import numpy as np
import pytest

from src.audit_reports import drawn_tables as W
from src.audit_reports import pictured_tables as P

PICTURE = {"box": [85.0, 150.0, 385.0, 250.0], "size": [600, 200]}
TABLE = {
    "page": 9, **PICTURE, "high": 5.0,
    "lines": [
        [170.0, [90.0, 190.0, "Cari Dönem"]],
        [180.0, [90.0, 190.0, "Nakit krediler"], [300.0, 340.0, "1.234.567"]],
        [190.0, [90.0, 190.0, "Gayrinakdi krediler"], [330.0, 340.0, "-"]],
        [200.0, [90.0, 190.0, "Toplam"], [300.0, 340.0, "1.234.567"]],
    ],
}  # fmt: skip


@pytest.fixture
def filing(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "can_read", lambda: False)
    file = tmp_path / "FIBA_2025Q4_u.pdf"
    with fitz.open() as doc:
        for _ in range(9):
            page = doc.new_page()
        page.insert_text((60, 60), "Risk")
        page.insert_image(fitz.Rect(PICTURE["box"]), pixmap=fitz.Pixmap(fitz.csGRAY, 600, 200, bytes([255]) * 120_000, 0))
        doc.save(file)
    return file


@pytest.mark.parametrize(
    ("read", "meant"),
    [("48,739,127", "48.739.127"), ("$100", "%100"), ("%0.33", "%0,33"), ("(1.257)", "(1.257)"), ("12,5", "12,5"), ("4).676.473", None), ("Toplam", None)],
)
def test_a_reading_as_a_figure(read, meant):
    assert P.figure(read) == meant


def test_kept_words_are_written_where_they_stand(filing, monkeypatch):
    monkeypatch.setattr(P, "_file", lambda: {"FIBA_2025Q4_u": [TABLE]})
    assert W.write_words(filing, "FIBA_2025Q4_u") == {9: []}
    with fitz.open(filing) as doc:
        words = {w[4]: w for w in doc[8].get_text("words")}
    assert {"Risk", "Nakit", "krediler", "1.234.567", "-", "Toplam"} <= set(words)
    x0, _, x1, _ = words["1.234.567"][:4]
    assert abs(x0 - 300) < 1 and abs(x1 - 340) < 1


def test_another_copy_of_the_filing_does_not_get_them(filing, monkeypatch):
    """The words belong to one picture: a page that holds another one stays as it is."""
    monkeypatch.setattr(P, "_file", lambda: {"FIBA_2025Q4_u": [TABLE | {"size": [601, 200]}]})
    assert W.write_words(filing, "FIBA_2025Q4_u") == {}


def test_a_stamp_and_the_contents_are_no_tables():
    assert P.is_table(TABLE)
    assert not P.is_table({"lines": TABLE["lines"][:1]})
    contents = [[10.0 * n, [90.0, 190.0, text], [300.0, 310.0, str(n)]] for n, text in enumerate(("BİRİNCİ BÖLÜM", "Genel Bilgiler", "İKİNCİ BÖLÜM", "Bilanço", "Nazım"))]
    assert not P.is_table({"lines": contents})


def test_a_figure_without_enough_readings_stays_out():
    word = P.Word((1, 2, 3, 4), (0, 0, 0, 0), "w", None)
    word.others = ["100.725", "160.725"]
    kept = P.as_kept({}, [[word]], 5.0)
    assert P.unsettled(kept) == [(0, 0)]
    assert W._pictured_words(kept) == []


def test_percent_signs_of_the_headings():
    """A row of risk weights: the sign is read as a digit more often than not."""
    line = []
    for n, readings in enumerate((["40", "%0"], ["42", "2"], ["410", "%10"], ["420", "%20"], ["450", "%50"], ["875", "%75"], ["$100", "4100"], ["9150", "%150"])):
        w = P.Word((n, 0, n + 1, 1), (0, 0, 0, 0), "w", None)
        w.others, w.text = readings, None
        line.append(w)
    P._settle_headings(line)
    assert [w.text for w in line] == ["%0", "%2", "%10", "%20", "%50", "%75", "%100", "%150"]


def test_pieces_and_scaling():
    dark = np.zeros((12, 20), bool)
    dark[2:5, 3:6] = dark[4:8, 5:7] = dark[9, 15] = True
    number, box = P._pieces(dark)
    assert sorted(map(tuple, box.tolist())) == [(2, 3, 8, 7), (9, 15, 10, 16)]
    assert (number >= 0).sum() == dark.sum()
    grown = P._spread(dark, 1, 5)
    assert grown[9].nonzero()[0].tolist() == [13, 14, 15, 16, 17]
    flat = P._scaled(np.full((10, 30), 200, np.uint8), 77, 25)
    assert flat.shape == (25, 77) and set(np.unique(flat)) == {200}


def test_the_kept_file():
    """Every figure in it is one, and every table says which picture it is."""
    kept = json.loads(P.KEPT.read_text(encoding="utf-8"))
    for name, tables in kept.items():
        assert name.startswith("FIBA_")
        for t in tables:
            assert P.is_table(t) and len(t["size"]) == 2 and not P.unsettled(t), (name, t["page"])


def test_usual_names_misread_in_every_quarter():
    lines = [[10.0, [94.0, 198.0, "Dönem Sonu Serma e Katılma Pa"], [209.0, 214.0, "6"], [344.0, 348.0, "-"]], [20.0, [108.0, 220.0, "Alışlar ve Sermaye Artırımları (4) (4)"], [350.0, 367.0, "15.000"]]]
    assert [[w[2] for w in words] for _, *words in P._well_named({"lines": lines})["lines"]] == [
        ["Dönem Sonu Sermaye Katılma Payı (%)", "-"], ["Alışlar ve Sermaye Artırımları", "15.000"]]


def test_a_piece_of_a_rule_is_no_dash():
    """The rules of Fibabanka's tables stop short of each word of their line: the pieces between two words were read as dashes."""
    dark = np.zeros((400, 2000), bool)
    dark[100:103, 100:900] = dark[100:103, 950:966] = True  # a rule, and what is left of it after a word
    dark[200:203, 950:966] = True  # a dash
    marks = W.letters_of(dark)[1]
    assert [(m.x0, m.y0) for m in marks] == [(950, 200)]


def test_a_blurred_rule_is_no_row_of_dashes():
    """The rules of a photographed table are grey and dark in places only (FIBA 2024Q4: "Vadeli - İşlemler - - -284.141")."""
    import fitz

    grey = np.full((842, 595), 255, np.uint8)
    grey[400:401, 60:540] = 150
    grey[400:401, 100:104] = grey[400:401, 300:304] = 120
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, pixmap=fitz.Pixmap(fitz.csGRAY, 595, 842, grey.tobytes(), 0))
    assert not W.letters_of(W.page_bits(page))[1]
