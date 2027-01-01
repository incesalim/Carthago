"""What happened at the bank, from the sentences of its report. Made-up names, the reports' own ways of saying it."""

import pytest

from src.analyst.roots.events import dates, end_of, events
from src.analyst.roots.report import quote
from src.analyst.roots.text import Sentence

NOW = "2026Q3"


def told(*texts, page=20, heading="", before=()):
    return events([Sentence(page, heading, t) for t in texts], NOW, [([Sentence(page, heading, t) for t in before], "2026Q2")] if before else [])


def kinds(*texts, **more):
    return [e.kind for e in told(*texts, **more)]


def test_days_are_read_in_words_and_in_figures():
    assert [d.isoformat() for d in dates("24 eylül 2026 ve 07.08.2026 ile 31.02.2026")] == ["2026-09-24", "2026-08-07"]
    assert [end_of(p).isoformat() for p in ("2026Q1", "2026Q2", "2026Q3", "2025Q4")] == ["2026-03-31", "2026-06-30", "2026-09-30", "2025-12-31"]


@pytest.mark.parametrize(("kind", "text"), [
    ("people", "(*) Sn. Ali Veli, 24 Eylül 2026 tarihi itibarıyla Yönetim Kurulu Başkanlığı görevinden istifaen ayrılmıştır."),
    ("people", "15 Nisan 2026 tarihli Yönetim Kurulu Kararı ile Ayşe Veli'nin Genel Müdür Yardımcısı olarak atanmasına karar verilmiştir."),
    ("capital", "Banka'nın 9.680 TL olan ödenmiş sermayesi, 13 Ağustos 2026 tarihinde yapılan Genel Kurul'da alınan karara istinaden 14.464 TL'ye yükseltilmiştir."),
    ("subsidiary", "Banka'nın bağlı ortaklığı olan Örnek Finansal Kiralama A.Ş.'nin sermayesi 2 Eylül 2026 tarihinde 2.000 TL nakden artırılmıştır."),
    ("npl_exit", "Banka, takipteki krediler portföyünün 10.115 TL tutarındaki kısmını varlık yönetim firmalarına satmıştır."),
    ("npl_exit", "Takipteki alacak portföy satışının takibe dönüşüm oranına olan etkisi 128 baz puandır."),
    ("deal", "Banka ortaklarının sahip olduğu payların devrine ilişkin 7 Ekim 2026 tarihli Pay Devir Sözleşmesi imzalanmıştır, pay devri sürmektedir."),
    ("legal", "12 Ekim 2026 tarihinde Rekabet Kurulu kararı uyarınca soruşturmanın uzlaşma usulüyle sonlandırılmasına karar verilmiştir."),
    ("funding", "Avrupa Yatırım Bankası ile 5 Haziran 2026 tarihinde 100 milyon Avro tutarında kredi anlaşması imzalanmıştır."),
    ("rating", "Fitch Ratings, 10 Mart 2026 tarihinde Banka'nın Finansal Kapasite notunu b+'dan bb-'ye yükselttiğini açıklamıştır."),
    ("dividend", "26 Mart 2026 tarihinde yapılan Olağan Genel Kurul toplantısında net dönem kârından 540 TL yasal yedek akçe ayrılmasına karar verilmiştir."),
    ("rule", "Düzenleme değişikliği 31 Aralık 2025 tarihi itibarı ile hesaplanan sermaye yeterliliğine uygulanması durumunda oran %17,65 olacaktı."),
    ("valuation", "Kâr zarar ortaklığı yatırımları için 30 Eylül 2026 itibari ile herhangi bir değerleme yapılmamıştır."),
    ("after", "İhraç tavanı başvuruları 9 Kasım 2026 tarihinde yapılmıştır."),
])
def test_each_kind_is_told_by_its_sentence(kind, text):
    assert kinds(text) == [kind]


@pytest.mark.parametrize("text", [
    "Çalışanın emeklilik veya istifa nedeniyle ayrılması halinde 1 Temmuz 2026 tarihinden itibaren kıdem tazminatı tavanı ödenir, yönetim kurulu belirlemiştir.",
    "Takipteki alacakların aktiften silinmesinde Bankanın genel politikası karşılık oranı %100 olan 50 TL üstü alacakların silinmesi yönündedir.",
    "Enflasyon muhasebesi şartlarının gerçekleşmesi sebebiyle vergi açısından yeniden değerleme yapılmamıştır.",
    "TÜİK tarafından 5 Ekim 2026 tarihinde açıklanan verilere göre tüketici fiyatları aylık %1,84 artmıştır.",
    "Fitch, 17 Temmuz 2026 tarihinde Türkiye'nin kredi notunu 'BB-' seviyesinde teyit etmiştir.",
    "Banka'nın finansal tabloları sınırlı denetime tabi tutulmuş olup 10 Kasım 2026 tarihli denetim raporu tabloların önünde sunulmuştur.",
    "Banka 1992 yılında tüm aktif ve pasifiyle devralınmış ve birleşme tamamlanmıştır.",
])
def test_habit_history_and_the_economy_are_no_events(text):
    assert kinds(text) == []


def test_the_basis_of_the_opinion_is_quoted_not_its_conclusion():
    basis = "Beşinci Bölümde belirtildiği üzere ilişikteki finansal tablolar, geçmiş dönemlerde gider yazılan 2.100 milyon TL tutarındaki serbest karşılığı içermektedir."
    end = "Sınırlı denetimimize göre, şartlı sonucun dayanağı paragrafında belirtilen hususun etkileri hariç olmak üzere tablolar gerçeğe uygundur."
    (e,) = told(basis, end, page=2)
    assert e.kind == "opinion" and "2.100" in e.text


def test_an_event_an_earlier_report_told_is_not_news():
    june = "(*) Sn. Ayşe Can, 3 Nisan 2026 tarihi itibarıyla Yönetim Kurulu Üyeliği görevinden ayrılmıştır."
    fresh = "(**) Sn. Ali Veli, 24 Eylül 2026 tarihi itibarıyla Yönetim Kurulu Üyeliği görevinden ayrılmıştır."
    assert [(e.when, e.new) for e in told(june, fresh, before=(june,))] == [("2026-09-24", True), ("2026-04-03", False)]


def test_sales_to_date_are_news_when_the_amount_grew():
    say = "Banka, takipteki krediler portföyünün {} TL tutarındaki kısmını varlık yönetim firmalarına satmıştır.".format
    assert [e.new for e in told(say("10.115"), before=(say("1.991"),))] == [True]
    assert [e.new for e in told(say("1.991"), before=(say("1.991"),))] == [False]


def test_an_event_is_told_once_though_the_activity_report_repeats_it():
    a = "Sn. Ali Veli 24 Eylül 2026 tarihi itibarıyla Yönetim Kurulu Üyeliği görevinden istifa etmiştir."
    assert len(told(a, "Yönetim Kurulu Üyeliği görevinden Sn. Ali Veli 24 Eylül 2026 tarihi itibarıyla istifa etmiştir.")) == 1


def test_a_sentence_that_begins_with_its_date_is_cut_from_the_one_before():
    run = "Fitch Banka'nın notunu 3 Temmuz 2026 tarihinde teyit etmiştir. 7 Ağustos 2026 tarihli Yönetim Kurulu kararıyla Banka'nın çıkarılmış sermayesi 8.981 TL'ye yükseltilmiştir."
    assert sorted(kinds(run)) == ["capital", "rating"]


def test_an_undated_deal_counts_only_where_an_earlier_report_shows_it_is_new():
    say = "Banka, Örnek Portföy A.Ş. paylarını uluslararası bir gruba satmak üzere anlaşmaya varmış ve hisse devri için izin istemiştir."
    assert kinds(say) == []
    assert kinds(say, before=("Başka bir cümle.",)) == ["deal"]


def test_an_amount_printed_in_full_gets_no_unit():
    assert quote("ceza 1.713.897.558 TL, bedel 897 TL", True) == "ceza 1.713.897.558 TL, bedel 897 [milyon] TL"
