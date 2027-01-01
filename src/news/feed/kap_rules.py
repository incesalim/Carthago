"""Which KAP filings become a line on /news, and what the line says.

Two populations, two defaults:

* **A bank's filing** is shown unless it is provably routine. 206 bank filings
  of 20 Nov – 24 Dec 2026 were read to write the rules: about four in five are
  coupon notices, issuance paperwork, daily buyback reports and company-information
  forms. An unrecognised form stays visible, so a filing type we have never
  seen is a surplus line, not a missing one.
* **Any other company's filing** is hidden unless it names a debt problem or a
  restructuring: konkordato, bankruptcy, default, debt restructuring, a
  bad-loan sale. That is what a bank's credit risk reads from KAP.

The headline is KAP's own subject line after the member's name. Only an
all-capitals subject has its case changed; no word is rewritten, so a line can be checked against the filing it links to.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from src.news.feed.model import FeedLine
from src.news.sources.kap import DETAIL_URL, _member_title_map, _normalise_title, _to_iso

# Printed names; mirrors web/app/lib/bank_names.ts (tests/test_news_feed.py diffs them).
BANK_NAMES = {
    "AKBNK": "Akbank", "AKTIF": "Aktif Yatırım Bankası", "ALBRK": "Albaraka Türk",
    "ALNTF": "Alternatifbank", "ANADOLU": "Anadolubank", "ATBANK": "Arap Türk Bankası",
    "BURGAN": "Burgan Bank", "COLENDI": "Colendi Bank", "DENIZ": "Denizbank",
    "DUNYAK": "Dünya Katılım", "EMLAK": "Emlak Katılım", "ENPARA": "Enpara Bank",
    "EXIM": "Türk Eximbank", "FIBA": "Fibabanka", "GARAN": "Garanti BBVA",
    "HALKB": "Halkbank", "HAYATK": "Hayat Finans", "HSBC": "HSBC Türkiye",
    "ICBCT": "ICBC Turkey", "ING": "ING Türkiye", "ISCTR": "İş Bankası",
    "KLNMA": "Kalkınma ve Yatırım Bk.", "KUVEYT": "Kuveyt Türk", "ODEA": "Odea Bank",
    "PASHA": "Pasha Yatırım", "QNBFB": "QNB", "SKBNK": "Şekerbank", "TAKAS": "Takasbank",
    "TEB": "TEB", "TFKB": "Türkiye Finans", "TOMK": "Hadi Katılım", "TSKB": "TSKB",
    "VAKBN": "VakıfBank", "VAKIFK": "Vakıf Katılım", "YKBNK": "Yapı Kredi",
    "ZIRAAT": "Ziraat Bankası", "ZIRAATD": "Ziraat Dinamik", "ZIRAATK": "Ziraat Katılım",
}


def fold(s: str | None) -> str:
    """Lowercase ASCII fold, the same one kap-actions.ts applies."""
    s = (s or "").replace("İ", "i").replace("I", "i").lower()
    return s.translate(str.maketrans("ışçğüöâî", "iscguoai"))


# Filing forms that never carry news about a bank.
_ROUTINE_FORM = re.compile(
    r"sirket genel bilgi formu|kurumsal yonetim bilgi formu|kurumsal yonetim ilkelerine uyum"
    r"|kurumsal yonetim uyum|izahname|ihrac belgesi|ihrac tavani|tasarruf sahiplerine satis"
    r"|fiyat tespit rapor|analist rapor|varant|sertifika"
    r"|hak kullanim surec|kayitli sermaye tavani|finansal takvim|sorumluluk beyani"
    r"|faaliyet raporu|surdurulebilirlik|yonetim kurulu komiteleri|genel kurul"
    r"|bagimsiz denetim kurulusu|katilim finans|pay alim teklif.*bilgi form")
_ROUTINE_SUBJECT = re.compile(
    r"yatirimci iliskileri|komite uye|komite atama|komitesi|bilgi guncelleme|kaydilesti"
    r"|faaliyet raporu|genel kurul|esas sozlesme")
_DEBT_FORM = re.compile(r"pay disinda sermaye piyasasi araci")
# A debt filing is news once money is raised abroad or as bank capital, and
# only at the issue itself: not its application, coupon or redemption.
_DEBT_NEWS = re.compile(r"yurt ?disi|turkiye disinda|sermaye benzeri|katki sermaye|surdurulebilir"
                        r"|yesil|sendikasyon|sekuritizasyon")
_DEBT_STEP = re.compile(r"kupon|itfa|anapara|onay|basvuru|yetki|faiz|limit|tavan|kar payi|ilk talep")
_BUYBACK_FORM = re.compile(r"paylarin geri alin")
_BUYBACK_NEWS = re.compile(r"program|karar|sonlan|tamamlan")

_DISTRESS = re.compile(
    r"konkordato|\biflas|temerru[dt]|yeniden yapilandir|borc yapilandir|yapilandirma sozlesme"
    r"|finansal yeniden|odenmeme|odenememe|odeme gucluk|odeyeme|gerceklestirileme.{0,40}(kupon|itfa|odeme)"
    r"|(kupon|itfa|anapara).{0,60}(yapilama|odeneme|gerceklestirileme)"
    r"|takipteki kredi|tahsili gecikmis|sorunlu alacak|\btmsf|kayyum|kayyim")
# The same words where nothing went wrong: a dividend that will not be paid, an
# instalment of a concordat plan that was.
_NOT_DISTRESS = re.compile(r"temettu|kar payi|taksit odemesi\W*$")
# Members whose filings use those words as boilerplate: the clearing house and
# the exchanges publish default-management bulletins for others.
_NOT_A_COMPANY = re.compile(r"takas ve saklama|merkezi kayit|borsa istanbul|portfoy yonetimi|\bfonu?\b")

# A lawsuit or a penalty is news whatever form it arrives on.
_LEGAL = re.compile(r"\bdava|ceza|sorusturma|el konul|ofac")

_LEGAL_SUFFIX = re.compile(r"\s+(?:ANON[İI]M Ş[İI]RKET[İI]|A\.?\s?Ş\.?|T\.?A\.?Ş\.?|T\.?A\.?O\.?)\s*$")
_TAIL = re.compile(r"\s+(?:hk|hakkında)\s*\.?\s*$", re.I)


def bank_line_is_news(form: str, subject: str | None) -> bool:
    f, s = fold(form), fold(subject)
    if _DEBT_FORM.search(f):
        return bool(_DEBT_NEWS.search(s)) and not _DEBT_STEP.search(s)
    if _BUYBACK_FORM.search(f):
        return bool(_BUYBACK_NEWS.search(s))
    if _DISTRESS.search(s) or _LEGAL.search(f"{f} · {s}"):
        return True
    return not (_ROUTINE_FORM.search(f) or _ROUTINE_SUBJECT.search(s))


def company_line_is_news(member: str, form: str, subject: str | None) -> bool:
    if _NOT_A_COMPANY.search(fold(member)):
        return False
    if _NOT_DISTRESS.search(fold(subject)):
        return False
    return bool(_DISTRESS.search(f"{fold(form)} · {fold(subject)}"))


def _tr_title(s: str) -> str:
    """'USAK SERAMİK SANAYİ' → 'Usak Seramik Sanayi', keeping short acronyms."""
    out = []
    for w in s.split():
        if len(w) <= 3 and w.isupper() and w not in {"VE", "İLE"}:
            out.append(w)
            continue
        low = w.replace("İ", "i").replace("I", "ı").lower()
        if low in {"ve", "ile"}:
            out.append(low)
            continue
        first = {"i": "İ", "ı": "I"}.get(low[0], low[0].upper())
        out.append(first + low[1:])
    return " ".join(out)


def member_name(member: str) -> str:
    return _tr_title(_LEGAL_SUFFIX.sub("", member.strip()))


def headline(name: str, form: str, subject: str | None) -> str:
    text = re.sub(r"\s+", " ", subject or "").strip() or re.sub(r"\s+", " ", form).strip()
    text = _TAIL.sub("", text).strip()
    if text.isupper() and " " in text:
        text = _tr_title(text)
    return f"{name}: {text}"


def lines_from_rows(rows: list[dict]) -> list[FeedLine]:
    """KAP API rows → feed lines, oldest filing first."""
    banks = _member_title_map()
    kept: dict[tuple, FeedLine] = {}
    for row in sorted((r for r in rows if r.get("disclosureIndex") is not None),
                      key=lambda r: int(r["disclosureIndex"])):
        member = row.get("kapTitle") or ""
        form = row.get("subject") or ""
        subject = row.get("summary")
        ticker = banks.get(_normalise_title(member))
        if ticker:
            if not bank_line_is_news(form, subject):
                continue
            name = BANK_NAMES.get(ticker, member_name(member))
        else:
            if not company_line_is_news(member, form, subject):
                continue
            name = member_name(member)
        published = _to_iso(row.get("publishDate"))
        title = headline(name, form, subject)
        # A bank files one act several times (consolidated and not, one per
        # ISIN). The same headline on the same Istanbul day is one line; the
        # lowest filing number wins, so every later run picks the same one.
        day = (datetime.fromisoformat(published).astimezone(timezone(timedelta(hours=3)))).date()
        key = (title, day)
        if key in kept:
            continue
        kept[key] = FeedLine(
            source="kap", external_id=str(row["disclosureIndex"]), published_at=published,
            has_time=True, outlet="KAP", title=title,
            url=DETAIL_URL.format(idx=row["disclosureIndex"]),
            bank_tickers=(ticker,) if ticker else ())
    return list(kept.values())


def hidden_bank_filings(rows: list[dict]) -> list[tuple[str, int]]:
    """Bank filings the rules drop, most frequent first: the dry run prints
    them so a rule that hides real news can be seen."""
    banks = _member_title_map()
    hidden = Counter(
        f"{row.get('subject')} | {row.get('summary')}" for row in rows
        if banks.get(_normalise_title(row.get("kapTitle") or ""))
        and not bank_line_is_news(row.get("subject") or "", row.get("summary")))
    return hidden.most_common()
