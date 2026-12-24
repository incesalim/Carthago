"""src/news/sources/press.py: which headlines are about Turkish banks, and how
a feed's bytes become lines. No network.

The headlines are written for these tests in the outlets' style; each pair is a
confusion the rule met on 160 real items in December 2026.
"""
import pytest

from src.news.sources import press

KEEP = [
    ("Bankacılık sektörünün net kârı 75 milyar TL oldu", None),
    ("BDDK'dan yeni karşılık düzenlemesi", None),
    ("Garanti BBVA bilançosunu açıkladı", None),
    ("İŞ BANKASI KÂRINI AÇIKLADI", None),
    ("Takipteki krediler Türkiye'de yükseliyor", None),
    ("Yabancılar geçen hafta tahvil sattı", None),
    ("Mevduat faizi geriledi", "Türk lirası mevduatta ortalama faiz düştü."),
    ("Merkez Bankasından kredi büyümesine ilişkin karar", None),
    ("Merkez Bankası rezervleri arttı", None),
    ("Fitch'ten Türkiye için 2027 beklentileri", None),
    # The headline leaves the bank out, the summary names it.
    ("Dev bankadan sendikasyon", "Akbank 700 milyon dolarlık sendikasyon kredisi aldı."),
]
DROP = [
    ("Fed faiz kararını açıkladı", None),
    ("Japonya Merkez Bankası faiz artırdı", None),
    ("Avrupa Merkez Bankası'ndan enflasyon uyarısı", "Türkiye'de de yakından izleniyor."),
    ("1 milyon TL'nin aylık getirisi ne kadar?", "Banka banka mevduat faizleri"),
    ("Banka CEO'sundan gençlere kariyer tavsiyesi", None),
    ("Altın fiyatları canlı grafik", None),
    ("Kırmızı ette yeni dönem üreticiye güvence", None),
    # Left word boundary: neither is "garanti" the bank nor "kredi".
    ("Gelir Garantili Besicilik Projesi et fiyatları", None),
    ("TAV havalimanları Karbon Akreditasyonu aldı", None),
    # Right word boundary: "TEB" is not "tebliğ".
    ("Tebliğ taslağı görüşe açıldı", None),
]


@pytest.mark.parametrize(("title", "summary"), KEEP)
def test_keeps_turkish_banking_news(title, summary):
    assert press.is_banking_relevant(title, summary)


@pytest.mark.parametrize(("title", "summary"), DROP)
def test_drops_the_rest(title, summary):
    assert not press.is_banking_relevant(title, summary)


def test_only_the_three_outlets_salim_kept():
    assert [f["outlet"] for f in press.feeds()] == ["Bloomberg HT", "Dünya", "Anadolu Ajansı"]


RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title><![CDATA[Akbank'ın net kârı arttı]]></title>
    <link>https://example.com/haber/akbank-kar?utm_source=rss#yorum</link>
    <pubDate>Sat, 06 Jun 2026 11:20:07 +0300</pubDate>
    <description><![CDATA[<p>Metnin kendisi saklanmaz.</p>]]></description>
  </item>
  <item>
    <title>Kırmızı et fiyatları yükseldi</title>
    <link>https://example.com/haber/et</link>
    <pubDate>Sat, 06 Jun 2026 10:00:00 +0300</pubDate>
  </item>
</channel></rss>"""


def test_a_feed_becomes_headline_and_link_only():
    lines, held = press.parse_feed(RSS.encode(), "Example")
    assert held == 2
    (line,) = lines
    assert line.title == "Akbank'ın net kârı arttı"
    assert line.url == "https://example.com/haber/akbank-kar"
    assert line.published_at == "2026-06-06T08:20:07+00:00"
    assert (line.outlet, line.bank_tickers) == ("Example", ("AKBNK",))
    assert "saklanmaz" not in repr(line)


def test_the_same_article_is_one_line():
    item = RSS[RSS.index("<item>"):RSS.index("</item>") + 7].replace("utm_source=rss#yorum", "")
    lines, _ = press.parse_feed(RSS.replace("</channel>", item + "</channel>").encode(), "Example")
    assert len(lines) == 1


def test_an_item_without_a_readable_time_is_dropped():
    # Stamped "now" it would sit at the top of a feed ordered by time.
    bad = RSS.replace("Sat, 06 Jun 2026 11:20:07 +0300", "dün")
    assert press.parse_feed(bad.encode(), "Example")[0] == []


def test_unsafe_links_are_dropped():
    bad = RSS.replace("https://example.com/haber/akbank-kar", "javascript:alert(1)//")
    assert press.parse_feed(bad.encode(), "Example")[0] == []


def test_atom_and_broken_xml_are_read():
    atom = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <title>TCMB faiz kararı açıklandı</title><link href="https://example.com/faiz"/>
      <updated>2026-05-25T10:38:59+03:00</updated></entry></feed>"""
    assert press.parse_feed(atom.encode(), "Example")[0][0].published_at == "2026-05-25T07:38:59+00:00"
    broken = ("<rss><channel><item><title>BDDK kararı</title><link>https://x.com/1</link>"
              "<pubDate>Mon, 25 May 2026 10:00:00 +0300</pubDate></item></rss>")
    assert len(press.parse_feed(broken.encode(), "Example")[0]) == 1
    assert press.parse_feed(b"", "Example") == ([], 0)
