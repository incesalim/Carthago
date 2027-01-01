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
    assert F.fetch_turkish("a.pdf", "https://www.bddk.org.tr/b.zip", tmp_path / "t.pdf") == "r2:a.pdf"


def test_the_registry_serves_when_r2_holds_a_translation_or_nothing(stores, tmp_path):
    stores["a.pdf"] = pdf(ENGLISH)
    stores["https://www.bddk.org.tr/b.zip"] = zipped("inner.zip", zipped("rapor.pdf", pdf(TURKISH)))  # a zip in a zip
    for key in ("a.pdf", None):
        assert F.fetch_turkish(key, "https://www.bddk.org.tr/b.zip", tmp_path / "t.pdf") == "bddk:b.zip"
        assert F.is_turkish(tmp_path / "t.pdf")


def test_no_turkish_copy_anywhere_is_an_error_not_a_guess(stores, tmp_path):
    stores["a.pdf"] = pdf(ENGLISH)
    with pytest.raises(ValueError, match="registry does not list"):
        F.fetch_turkish("a.pdf", None, tmp_path / "t.pdf")


def test_a_filing_the_registry_does_not_deliver_comes_from_the_banks_page(stores, tmp_path, monkeypatch):
    from src.audit_reports import bddk_registry_source as registry

    filed = [("HAYATK", "2025Q2", "unconsolidated", "https://www.bddk.org.tr/x.zip"), ("HAYATK", "2025Q3", "unconsolidated", "broken")]
    monkeypatch.setattr(registry, "bddk_registry_targets", lambda known, since: filed)
    links = F.registry_links(["HAYATK"])
    assert links["HAYATK", "2025Q2", "unconsolidated"] == "https://www.bddk.org.tr/x.zip"
    url = links["HAYATK", "2025Q3", "unconsolidated"]
    assert url.startswith("https://hayatfinans.com.tr/") and not any(b == "QNBFB" for b, *_ in links)
    stores[url] = pdf(TURKISH)
    assert F.fetch_turkish(None, url, tmp_path / "t.pdf") == "bank:" + url.rsplit("/", 1)[-1]


def test_a_bank_whose_site_does_not_answer_is_read_from_the_copy_kept(stores, tmp_path, monkeypatch):
    """HALKB 2026Q2 was lost from the second published run because halkbank.com.tr timed out."""
    from src.audit_reports import r2_storage

    url, target = F.BANK_PAGES["HALKB", "2026Q2", "unconsolidated"], tmp_path / "HALKB_2026Q2_unconsolidated.pdf"
    copy = f"{F.SOURCES}/{target.name}"
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "test")
    monkeypatch.setattr(r2_storage, "exists", lambda key: key in stores)
    monkeypatch.setattr(r2_storage, "upload_file", lambda path, key: stores.__setitem__(key, path.read_bytes()))
    monkeypatch.setattr(F.time, "sleep", lambda _: None)
    stores[url] = pdf(TURKISH)
    F.fetch_turkish(None, url, target)
    assert copy in stores and F.is_turkish(target)

    def down(*_, **__):
        raise F.requests.ConnectTimeout("halkbank.com.tr")

    monkeypatch.setattr(F.requests, "get", down)
    target.unlink()
    assert F.fetch_turkish(None, url, target).startswith("bank:") and F.is_turkish(target)
    del stores[copy]
    with pytest.raises(F.requests.ConnectTimeout):
        F.fetch_turkish(None, url, target)


def test_the_listing_is_asked_again_when_the_registry_is_slow(monkeypatch):
    """2027-01-01: one read timeout ended a whole part of a published run."""
    from src.audit_reports import bddk_registry_source as registry

    answers, waited = [["ReadTimeout"], []], []

    def targets(banks, since):
        registry.BDDK_REGISTRY_FAILURES[:] = answers.pop(0)
        return [] if registry.BDDK_REGISTRY_FAILURES else [("AKBNK", "2025Q4", "consolidated", "https://x")]

    monkeypatch.setattr(registry, "bddk_registry_targets", targets)
    monkeypatch.setattr(F.time, "sleep", waited.append)
    assert ("AKBNK", "2025Q4", "consolidated") in F.registry_links(["AKBNK"]) and waited == [30]
    answers[:] = [["ReadTimeout"]] * 3
    with pytest.raises(RuntimeError, match="ReadTimeout"):
        F.registry_links(["AKBNK"])
    registry.BDDK_REGISTRY_FAILURES.clear()
