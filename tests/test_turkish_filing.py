"""Reports are read from the Turkish filing: an English copy in R2 is replaced by the regulator's own."""

from __future__ import annotations

import io
import zipfile

import fitz
import pytest

from src.audit_reports import turkish_filing as F

TURKISH = "Bu tablo ile ilgili bilgiler ve notlar, banka olarak "
ENGLISH = "The notes and tables of the bank for the period "


def pdf(text, times=30):
    doc = fitz.open()
    page = doc.new_page()
    for n in range(times):
        page.insert_text((40, 40 + 12 * n), text, fontsize=8)
    return doc.tobytes()


def zipped(name, body):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(name, body)
    return out.getvalue()


def test_a_translation_and_a_page_without_text_are_not_turkish(tmp_path):
    for body, expected in ((pdf(TURKISH), True), (pdf(ENGLISH), False), (pdf("", 1), False)):
        path = tmp_path / "x.pdf"
        path.write_bytes(body)
        assert F.is_turkish(path) is expected


@pytest.fixture
def stores(monkeypatch):
    """R2 and the registry, without a network."""
    held: dict = {}
    from src.audit_reports import r2_storage

    monkeypatch.setattr(r2_storage, "download_to", lambda key, target: target.write_bytes(held[key]))

    class Answer:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            pass

    monkeypatch.setattr(F.requests, "get", lambda url, **_: Answer(held[url]))
    return held


def test_r2_serves_when_its_copy_is_turkish(stores, tmp_path):
    stores["a.pdf"] = pdf(TURKISH)
    assert F.fetch_turkish("a.pdf", "https://registry/b.zip", tmp_path / "t.pdf") == "r2:a.pdf"


def test_the_registry_serves_when_r2_holds_a_translation_or_nothing(stores, tmp_path):
    stores["a.pdf"] = pdf(ENGLISH)
    stores["https://registry/b.zip"] = zipped("inner.zip", zipped("rapor.pdf", pdf(TURKISH)))  # a zip in a zip
    for key in ("a.pdf", None):
        assert F.fetch_turkish(key, "https://registry/b.zip", tmp_path / "t.pdf") == "bddk:b.zip"
        assert F.is_turkish(tmp_path / "t.pdf")


def test_no_turkish_copy_anywhere_is_an_error_not_a_guess(stores, tmp_path):
    stores["a.pdf"] = pdf(ENGLISH)
    with pytest.raises(ValueError, match="registry does not list"):
        F.fetch_turkish("a.pdf", None, tmp_path / "t.pdf")
