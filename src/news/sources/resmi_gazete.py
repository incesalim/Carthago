"""Resmî Gazete (Official Gazette): the banking acts among everything it prints.

Salim (2026-12-19): some rules reach banks only through the Gazette, and most of
the Gazette is not about banking, so the selection has to be automatic and shown
to be right. Tested on every 2026 issue before it was wired in: 2,969 acts, 74
kept (report: /mnt/project-files/regulation-turkish/resmi-gazete-suzgec-2026.md;
the labelled titles are tests/fixtures/resmi_gazete/labels_2026.json).

Pages (windows-1254, unchanged since the FrontPage era):
  /eskiler/YYYY/MM/YYYYMMDD.htm      the day's index
  /eskiler/YYYY/MM/YYYYMMDDM1.htm    a mükerrer (extra) issue, M2… rarely
  act links: YYYYMMDD-N.htm|pdf, YYYYMMDDM1-N.htm|pdf, link text "––  title"

The filter, in order (`classify`):
  1. NOISE drops staff/discipline/inspection rules, İller Bankası and
     development-bank project agreements, whoever issued them.
  2. The issuer — read from an .htm act's "…Bankasından:" line — keeps
     everything TCMB, BDDK or TMSF publishes.
  3. Otherwise a narrow banking term in the title keeps it. PDF acts have no
     readable issuer, so for them the title is the only evidence.
  TMSF fund-board decisions are kept only when they name a bank: most concern
  seized companies.

Each kept act gets a category the page groups by: regulation, bddk_board,
payment_licence, tmsf.
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import requests
from lxml import html as lxml_html

from src.news.loader import NewsItem

BASE = "https://www.resmigazete.gov.tr"
ENCODING = "windows-1254"
BODY_MAX_CHARS = 20000
MAX_EXTRA_ISSUES = 3          # M1..M3; 2026 had seven M1 and no M2
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; carthago-regulation-feed)"}

_ACT_HREF_RE = re.compile(r"^(\d{8}(?:M\d)?)-(\d+)\.(htm|pdf)$", re.I)
_ISSUE_NO_RE = re.compile(r"Tarihli\s+ve\s+(\d+)\s+Sayılı", re.I)
# "Türkiye Cumhuriyet Merkez Bankasından:" — the line that names the issuer.
_ISSUER_LINE_RE = re.compile(r"^(.{3,160}?(?:dan|den|tan|ten)):$")


def tr_fold(text: str) -> str:
    """Turkish-aware lower case: İ→i, I→ı before lower(), whitespace collapsed."""
    return re.sub(r"\s+", " ", text.replace("İ", "i").replace("I", "ı").lower()).strip()


# ---------------------------------------------------------------- the filter

ISSUERS = {
    "türkiye cumhuriyet merkez bankasından": "tcmb",
    "bankacılık düzenleme ve denetleme kurumundan": "bddk",
    "tasarruf mevduatı sigorta fonundan": "tmsf",
}

# A banking term in the title. Narrow on purpose: "faiz", "kredi" or
# "finansman" alone keep tax, procurement and student-loan acts.
KEYWORDS = [
    "bank", "kredi kart", "kredi kuruluş", "finansal kiralama", "faktoring",
    "finansman şirket", "tasarruf finansman", "ödeme hizmet", "elektronik para",
    "ödeme ve menkul", "ödeme kuruluşu", "mevduat", "katılım fonu",
    "zorunlu karşılık", "merkez bankası", "tasarruf mevduatı sigorta",
    "finansal tüketici", "kaynak kullanımını destekleme", "kkdf",
    "muameleleri vergisi", "bsmv", "gider vergileri kanunu", "geçici 67",
    "kur korumalı", "türk parası kıymetini", "kredi garanti", "reeskont",
    "azami faiz", "ticari müşteri", "finansal istikrar", "kredi kayıt",
    "risk merkezi", "yurt dışı kaynaklı dövizlerinin",
    "fiziki varlıkların finansal sisteme", "kıymetli maden",
    "suç gelirlerinin aklanması", "terörün finansmanı", "terörizmin finansmanı",
    "yeşil finans",
]

NOISE = [re.compile(p) for p in (
    r"personel", r"insan kaynakları", r"disiplin", r"performans değerlendirme",
    r"teftiş kurulu", r"görevde yükselme", r"iller bankası",
    # Loan/grant agreements with development banks (KfW, IBRD …): a ministry's
    # project financing, not a rule for Turkish banks.
    r"kalkınma bankası.*(?:anlaşma|mektup)",
)]

_BOARD_RE = re.compile(r"bankacılık düzenleme ve denetleme kurulunun")
_LICENCE_RE = re.compile(r"faaliyet izn")
_PAYMENT_RE = re.compile(r"ödeme|elektronik para")
_TMSF_BOARD_RE = re.compile(r"tasarruf mevduatı sigorta fonu fon kurulu")


def issuer_key(issuer_line: str | None) -> str | None:
    if not issuer_line:
        return None
    return ISSUERS.get(tr_fold(issuer_line).rstrip(":"))


def classify(title: str, issuer_line: str | None = None) -> str | None:
    """The act's category if it is a banking act, else None."""
    t = tr_fold(title)
    if any(p.search(t) for p in NOISE):
        return None
    issuer = issuer_key(issuer_line)
    if not issuer and not any(k in t for k in KEYWORDS):
        return None
    if _TMSF_BOARD_RE.search(t):
        # Fund-board decisions: kept only when a bank is the subject. (TMSF's
        # own regulations, e.g. on insured deposits, stay regulations.)
        return "tmsf" if re.search(r"\bbank", t.replace("tasarruf mevduatı sigorta fonu", "")) else None
    if _LICENCE_RE.search(t) and _PAYMENT_RE.search(t):
        return "payment_licence"
    if _BOARD_RE.search(t):
        return "bddk_board"
    return "regulation"


# ---------------------------------------------------------------- the pages

def _decode(content: bytes) -> str:
    return content.decode(ENCODING, errors="replace")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def index_urls(day: date) -> list[str]:
    stem = f"{BASE}/eskiler/{day:%Y}/{day:%m}/{day:%Y%m%d}"
    return [f"{stem}.htm"] + [f"{stem}M{i}.htm" for i in range(1, MAX_EXTRA_ISSUES + 1)]


def parse_index(page: str, base_url: str) -> dict:
    """One index page → {"issue": number|None, "acts": [{href, url, title, section}]}.
    Notices (ilanlar) and the daily FX table link elsewhere and are not acts."""
    doc = lxml_html.fromstring(page)
    section = None
    acts: list[dict] = []
    for p in doc.iter("p"):
        links = [a for a in p.iter("a") if _ACT_HREF_RE.match((a.get("href") or "").strip())]
        if not links:
            text = _clean(p.text_content())
            # Section headings are short upper-case lines: YÖNETMELİKLER, TEBLİĞLER…
            if 3 <= len(text) <= 60 and text == text.upper() and re.search(r"[A-ZÇĞİÖŞÜ]{3}", text):
                section = text
            continue
        for a in links:
            href = a.get("href").strip()
            title = _clean(a.text_content()).lstrip("–- ").strip()
            if title:
                acts.append({"href": href, "url": base_url.rsplit("/", 1)[0] + "/" + href,
                             "title": title, "section": section})
    issue = _ISSUE_NO_RE.search(_clean(doc.text_content()))
    return {"issue": int(issue.group(1)) if issue else None, "acts": acts}


def act_lines(page: str) -> list[str]:
    """The act's paragraphs as text lines, in order."""
    doc = lxml_html.fromstring(page)
    lines = [_clean(p.text_content()) for p in doc.iter("p")]
    return [ln for ln in lines if ln]


def issuer_of(lines: list[str]) -> str | None:
    """The "…'ndan:" line near the top names who issued the act."""
    for ln in lines[:15]:
        if _ISSUER_LINE_RE.match(ln):
            return ln
    return None


def body_of(lines: list[str], issuer: str | None) -> str:
    """The act's text from its issuer line on (the masthead dropped)."""
    start = lines.index(issuer) if issuer in lines else 0
    return "\n".join(lines[start:])[:BODY_MAX_CHARS]


def external_id(href: str) -> str:
    m = _ACT_HREF_RE.match(href)
    return f"RG{m.group(1)}-{m.group(2)}" if m else f"RG{href}"


# ---------------------------------------------------------------- fetching

def _get(session: requests.Session, url: str, timeout: int = 30) -> requests.Response:
    last: Exception | None = None
    for attempt in range(3):
        try:
            r = session.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code == 404 or r.ok:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {url}")
        except requests.RequestException as e:
            last = e
        time.sleep(2 ** attempt)
    raise RuntimeError(f"Resmî Gazete unreachable: {last}")


def fetch_day(day: date, session: requests.Session | None = None, workers: int = 6) -> tuple[list[NewsItem], dict]:
    """Every banking act of one day's issue(s), and counts for the run log.
    Raises if the main index cannot be read (a 404 just means no issue)."""
    s = session or requests.Session()
    stats = {"issues": 0, "acts": 0, "kept": 0}
    acts: list[dict] = []
    for i, url in enumerate(index_urls(day)):
        r = _get(s, url)
        if r.status_code == 404:
            if i == 0:
                return [], stats          # no Gazette that day
            break                          # no further extra issue
        idx = parse_index(_decode(r.content), url)
        stats["issues"] += 1
        acts += [{**a, "issue": idx["issue"]} for a in idx["acts"]]
    stats["acts"] = len(acts)

    def read(act: dict) -> dict:
        if not act["href"].lower().endswith(".htm"):
            return {**act, "issuer": None, "lines": []}
        r = _get(s, act["url"])
        lines = act_lines(_decode(r.content)) if r.ok else []
        return {**act, "issuer": issuer_of(lines), "lines": lines}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        read_acts = list(pool.map(read, acts))

    out: list[NewsItem] = []
    for a in read_acts:
        cat = classify(a["title"], a["issuer"])
        if not cat:
            continue
        out.append(NewsItem(
            source="resmigazete",
            external_id=external_id(a["href"]),
            published_at=f"{day.isoformat()}T00:00:00+00:00",
            title=a["title"],
            url=a["url"],
            language="tr",
            category=cat,
            body_text=body_of(a["lines"], a["issuer"]) if a["lines"] else None,
            raw_json=json.dumps({"issue": a["issue"], "section": a["section"],
                                 "issuer": a["issuer"]}, ensure_ascii=False),
        ))
    stats["kept"] = len(out)
    return out, stats


def fetch(days_back: int = 3, today: date | None = None,
          day_workers: int = 4) -> tuple[list[NewsItem], dict]:
    """The last `days_back` days, today included. A day that fails raises:
    the caller logs it, and the next run reads the window again. Days are read
    a few at a time so a year's backfill fits in the daily job's budget."""
    end = today or datetime.now(timezone.utc).date()
    days = [end - timedelta(days=n) for n in range(days_back)]
    s = requests.Session()
    with ThreadPoolExecutor(max_workers=max(1, min(day_workers, len(days)))) as pool:
        results = list(pool.map(lambda d: fetch_day(d, s), days))
    items: list[NewsItem] = []
    totals = {"days": len(days), "issues": 0, "acts": 0, "kept": 0}
    for got, st in results:
        items += got
        for k in ("issues", "acts", "kept"):
            totals[k] += st[k]
    return items, totals
