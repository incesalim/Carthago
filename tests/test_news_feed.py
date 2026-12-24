"""The /news headline feed: KAP rules, TCMB's weekly lines, D1 writes, alerts."""
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts import sync_news_feed as job
from src.news.feed import kap_rules, weekly_data
from src.news.feed.model import FeedLine
from src.news.feed.store import SOURCE_SQL, UPSERT_SQL, line_params
from src.news.feed.weekly_data import BONDS, EQUITY, GOLD, RESERVES, Obs
from src.news.loader import NewsItem

ROOT = Path(__file__).resolve().parents[1]
DEBT = "Pay Dışında Sermaye Piyasası Aracı İşlemlerine İlişkin Bildirim (Faiz İçeren)"

# Real filings of 20 Nov – 24 Dec 2026 (form, subject), labelled by hand.
BANK_NEWS = [
    ("Özel Durum Açıklaması", "Bankasürans iş birliğine ilişkin ihale sürecinin başlatılması"),
    ("Özel Durum Açıklaması", "International Finance Corporation (IFC) ile imzalanan kredi sözleşmesi hk."),
    ("Özel Durum Açıklaması (Genel)", "Tahsili gecikmiş alacak portföy satışı hk. "),
    ("Özel Durum Açıklaması (Genel)", "Sendikasyon Kredisi Hakkında "),
    ("Özel Durum Açıklaması (Genel)", "Genel Müdür Yardımcısı Ataması"),
    ("Özel Durum Açıklaması (Genel)", "Bağımsız Yönetim Kurulu Üyesi İstifası ve Ataması"),
    ("Özel Durum Açıklaması", "Toplu İş Sözleşmesi görüşmelerine başlanması"),
    ("Finansal Duran Varlık Satışı", "Yapı Kredi Portföy Yönetimi A.Ş. paylarının satışının tamamlanması"),
    ("Kredi Derecelendirmesi", "JCR Eurasia Rating Notu Hakkında"),
    ("Payların Geri Alınmasına İlişkin Bildirim", "Pay Geri Alım Programı Başlatılması"),
    ("Ortaklık Aleyhine Dava Açılması veya Davaya İlişkin Gelişmeler", "Genel kurul kararı aleyhine açılan dava hk."),
    ("Finansal Rapor", None),
    (DEBT, "Yurtdışı Piyasalara Tahvil İhracı"),
    (DEBT, "Yurtdışında borçlanma aracı ihracının tamamlanması"),
    ("Hiç Görmediğimiz Bir Form", "Beklenmedik bir gelişme"),
]
BANK_ROUTINE = [
    (DEBT, "Yurtiçinde Nitelikli Yatırımcılara Sermaye Benzeri Tahvil Kupon İtfası"),
    (DEBT, "XS3101396961 ISIN Kodlu Tahvilin Kupon Ödemesi"),
    (DEBT, "Yurtdışı Piyasalara Tahvil İhracı SPK Onayı "),
    (DEBT, "GMTN Programı Çerçevesinde Türkiye Dışında Sürdürülebilir Borçlanma Aracı İhracı SPK Onayı"),
    (DEBT, "Nitelikli Yatırımcı Tahvili  Dağıtım Sonucu"),
    (DEBT, "Nitelikli Yatırımcılara Yapılan Tahvil İhracı"),
    (DEBT, "TRFVKFBA2622 ISIN kodlu T. Vakıflar Bankası T.A.O. Finansman Bonosunun İtfası"),
    ("İhraç Tavanına İlişkin Bildirim", "Yurtdışı borçlanma aracı ihraç limitine ilişkin SPK başvurusu"),
    ("İzahname (Özet-SPK Onayına Sunulan)", "İzahname   Özet"),
    ("Payların Geri Alınmasına İlişkin Bildirim", "Günlük Pay Geri Alım İşlemleri"),
    ("Payların Geri Alınmasına İlişkin Bildirim", "Pay Geri Alım Bildirimi"),
    ("Şirket Genel Bilgi Formu", None),
    ("Kurumsal Yönetim Bilgi Formu (Güncelleme) - Yönetim Kurulu-1", "Kurumsal Yönetim Bilgi Formu\n"),
    ("Yönetim Kurulu Komiteleri", "Komite Üyeliğine Atama"),
    ("Kayıtlı Sermaye Tavanı İşlemlerine İlişkin Bildirim", "Kayıtlı Sermaye Tavanı Süresinin Uzatılması İçin SPK Başvurusu"),
    ("Hak Kullanım Süreç İptal Bildirimi", None),
    ("Finansal Takvim", "Finansal Takvim (2026 Yıl Sonu)"),
    ("Kurumsal Yönetim İlkelerine Uyum Derecelendirmesi", "Bankamız Kurumsal Yönetim İlkelerine Uyum Notu Hakkında"),
    ("Özel Durum Açıklaması", "Yatırımcı İlişkileri Bölümü Yöneticisi"),
]


@pytest.mark.parametrize(("form", "subject"), BANK_NEWS)
def test_bank_filings_that_are_news(form, subject):
    assert kap_rules.bank_line_is_news(form, subject)


@pytest.mark.parametrize(("form", "subject"), BANK_ROUTINE)
def test_routine_bank_filings_are_hidden(form, subject):
    assert not kap_rules.bank_line_is_news(form, subject)


@pytest.mark.parametrize(("member", "form", "subject", "news"), [
    ("ÖRNEK ÇELİK SANAYİ A.Ş.", "Özel Durum Açıklaması (Genel)", "Konkordato Başvurusu Hakkında", True),
    ("ÖRNEK ÇELİK SANAYİ A.Ş.", "Özel Durum Açıklaması (Genel)", "Bankalarla Finansal Yeniden Yapılandırma Sözleşmesi", True),
    ("ÖRNEK ÇELİK SANAYİ A.Ş.", DEBT, "Finansman bonosunun itfa ödemesinin yapılamaması", True),
    ("ÖRNEK VARLIK YÖNETİM A.Ş.", "Özel Durum Açıklaması (Genel)", "Tahsili Gecikmiş Alacak Portföyü Alımı", True),
    ("ÖRNEK ÇELİK SANAYİ A.Ş.", "Özel Durum Açıklaması (Genel)", "Yeni İş İlişkisi", False),
    ("ÖRNEK ÇELİK SANAYİ A.Ş.", DEBT, "Kupon Ödemesi", False),
    ("İSTANBUL TAKAS VE SAKLAMA BANKASI A.Ş.", "Özel Durum Açıklaması", "Temerrüt Yönetimi", False),
    # Both reached the first dry run (24 Dec 2026).
    ("COSMOS YATIRIM HOLDİNG A.Ş.", "Özel Durum Açıklaması (Genel)", "Temettü Ödenmemesi Kararlaştırılmıştır.", False),
    ("EMİNİŞ AMBALAJ SANAYİ A.Ş.", "Özel Durum Açıklaması (Genel)", "Konkordato 61. Taksit Ödemesi", False),
    ("ÖRNEK ÇELİK SANAYİ A.Ş.", "Özel Durum Açıklaması (Genel)", "Konkordato Taksit Ödemesinin Yapılamaması", True),
])
def test_other_companies_only_for_debt_trouble(member, form, subject, news):
    assert kap_rules.company_line_is_news(member, form, subject) is news


def _row(idx, member, form, subject, at="24.12.2026 15:50:00"):
    return {"disclosureIndex": idx, "kapTitle": member, "subject": form, "summary": subject,
            "publishDate": at}


def test_a_filing_becomes_a_line_with_its_own_words():
    (line,) = kap_rules.lines_from_rows([
        _row(9, "KUVEYT TÜRK KATILIM BANKASI A.Ş.", "Özel Durum Açıklaması (Genel)",
             "Tahsili Gecikmiş Alacak  Satışı Hk.")])
    assert line.title == "Kuveyt Türk: Tahsili Gecikmiş Alacak Satışı"
    assert line.published_at == "2026-12-24T12:50:00+00:00"
    assert line.bank_tickers == ("KUVEYT",)
    assert line.url.endswith("/Bildirim/9")


def test_company_names_are_readable():
    assert kap_rules.member_name("UŞAK SERAMİK SANAYİ A.Ş.") == "Uşak Seramik Sanayi"
    assert kap_rules.headline("Uşak Seramik", "x", "KONKORDATO GEÇİCİ MÜHLET SÜRESİNİN UZATILMASI") == (
        "Uşak Seramik: Konkordato Geçici Mühlet Süresinin Uzatılması")
    assert kap_rules.member_name("ISPARTA GIDA VE İÇECEK ANONİM ŞİRKETİ") == "Isparta Gıda ve İçecek"


def test_the_same_act_filed_twice_is_one_line_with_a_stable_id():
    a = _row(12, "AKBANK T.A.Ş.", DEBT, "Yurtdışı Piyasalara Tahvil İhracı")
    b = _row(11, "AKBANK T.A.Ş.", DEBT, "Yurtdışı Piyasalara Tahvil İhracı")
    next_day = _row(20, "AKBANK T.A.Ş.", DEBT, "Yurtdışı Piyasalara Tahvil İhracı", "25.12.2026 09:00:00")
    assert [x.external_id for x in kap_rules.lines_from_rows([a, b, next_day])] == ["11", "20"]


def test_bank_names_match_the_site():
    ts = (ROOT / "web/app/lib/bank_names.ts").read_text(encoding="utf-8")
    block = ts[ts.index("BANK_NAMES"):ts.index("};")]
    assert dict(re.findall(r'(\w+): "([^"]+)"', block)) == kap_rules.BANK_NAMES


# --- TCMB weekly figures ----------------------------------------------------

W1, W2 = date(2026, 12, 11), date(2026, 12, 18)
# EVDS as stored on 24 Dec 2026.
SERIES = {
    RESERVES: [Obs(W1, 144300.5157), Obs(W2, 143259.6426)],
    GOLD: [Obs(W1, 87604.9158), Obs(W2, 86181.7548)],
    EQUITY: [Obs(W1, 298.41), Obs(W2, 68.02)],
    BONDS: [Obs(W1, -235.46), Obs(W2, -16.13)],
}
AT = "2026-12-24T11:30:00+00:00"


def test_weekly_lines_read_as_published():
    lines = weekly_data.lines_from_series(SERIES, AT)
    assert [x.title for x in lines] == [
        "TCMB brüt rezervleri 18 Aralık haftasında 1,0 milyar dolar azaldı: 143,3 milyar dolar (altın 86,2)",
        "Yurt dışı yerleşikler 18 Aralık haftasında net 68 milyon dolarlık hisse senedi aldı",
        "Yurt dışı yerleşikler 18 Aralık haftasında net 16 milyon dolarlık devlet iç borçlanma senedi sattı",
    ]
    assert lines[0].title_en == ("CBRT gross reserves fell $1.0bn in the week to 18 December: "
                                 "$143.3bn (gold 86.2)")
    assert lines[2].title_en == ("Non-residents sold a net $16m of government bonds "
                                 "in the week to 18 December")


def test_a_skipped_week_is_not_called_a_week():
    gap = [Obs(date(2026, 12, 4), 140249.0), Obs(W2, 143259.6)]
    assert weekly_data.reserve_line(gap, [], AT) is None


def test_a_unit_change_stops_the_line():
    with pytest.raises(weekly_data.ImplausibleValue):
        weekly_data.lines_from_series({RESERVES: [Obs(W1, 144.3), Obs(W2, 143.2)]}, AT)


@pytest.mark.parametrize(("utc", "friday"), [
    (datetime(2026, 12, 24, 11, 29), date(2026, 12, 11)),   # Thursday 14:29
    (datetime(2026, 12, 24, 11, 30), date(2026, 12, 18)),   # Thursday 14:30
    (datetime(2026, 12, 28, 8, 0), date(2026, 12, 18)),     # Monday
])
def test_which_week_is_due(utc, friday):
    assert weekly_data.expected_week(utc.replace(tzinfo=timezone.utc)) == friday


# --- writes and alerts ------------------------------------------------------

def _db():
    conn = sqlite3.connect(":memory:")
    conn.executescript((ROOT / "web/migrations/0063_news_feed.sql").read_text(encoding="utf-8"))
    return conn


def test_an_unchanged_line_is_not_written_again():
    conn = _db()
    line = FeedLine("press", "a", AT, True, "Dünya", "Başlık", "https://x", None, ("AKBNK", "GARAN"))
    conn.execute(UPSERT_SQL, line_params(line))
    before = conn.total_changes
    later = FeedLine("press", "a", "2026-12-24T12:00:00+00:00", True, "Dünya", "Başlık", "https://x",
                     None, ("AKBNK", "GARAN"))
    conn.execute(UPSERT_SQL, line_params(later))
    assert conn.total_changes == before
    conn.execute(UPSERT_SQL, line_params(FeedLine("press", "a", AT, True, "Dünya", "Yeni", "https://x")))
    assert conn.execute("SELECT title, published_at, bank_tickers FROM news_feed").fetchall() == [
        ("Yeni", AT, None)]


def test_one_alert_per_outage_and_one_on_recovery():
    conn = _db()
    conn.row_factory = sqlite3.Row
    feed = job.Feed("kap", "KAP", lambda: ([], 0), alert_after=3)
    now = datetime(2026, 12, 24, 8, tzinfo=timezone.utc)
    alerts = []
    for error in [None, "x", "x", "x", "x", None, None]:
        row = conn.execute("SELECT * FROM news_feed_sources").fetchone()
        state, alert = job.outcome(feed, dict(row) if row else None, error, now)
        conn.execute(SOURCE_SQL, state)
        alerts.append(alert[0] if alert else None)
    assert alerts == [None, None, None, "⚠", None, "✅", None]


def test_the_kap_window_reaches_back_over_an_outage():
    now = datetime(2026, 12, 28, 8, tzinfo=timezone.utc)
    assert job.kap_window(None, now) == 7
    assert job.kap_window({"ok_at": (now - timedelta(hours=1)).isoformat()}, now) == 2
    assert job.kap_window({"ok_at": (now - timedelta(days=5)).isoformat()}, now) == 7


def test_date_only_announcements_enter_at_first_sight():
    now = datetime(2026, 12, 24, 13, 0, tzinfo=timezone.utc)

    def item(i, day):
        return NewsItem("bddk", i, f"{day}T00:00:00+00:00", f"Duyuru {i}", "https://x", "tr")

    lines = job.announcement_lines(
        [item("1", "2026-12-24"), item("2", "2026-12-22"), item("3", "2026-11-01"),
         NewsItem("bddk", "4", "2026-12-24T00:00:00+00:00", "BDDK Dergisinin 40. sayısı", "https://x", "tr")],
        "BDDK", now)
    assert [(x.external_id, x.published_at, x.has_time) for x in lines] == [
        ("1", "2026-12-24T13:00:00+00:00", False), ("2", "2026-12-22T09:00:00+00:00", False)]
