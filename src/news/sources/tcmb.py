"""TCMB (Türkiye Cumhuriyet Merkez Bankası) press-release scraper.

The source is the TURKISH site. TCMB writes its press releases in Turkish and
publishes an English translation beside them; since 2026-12-19 the regulation
lane holds one language only — the original — and the English page is a
translation of it (Salim: "Kaynağımız tek dilli olmalı"). Until then this
scraper read the English site while BDDK was read in Turkish, so /regulation
mixed the two languages.

Annual archive page returns server-rendered HTML with all press releases
for a year. Stable URL pattern:

  list:    /wps/wcm/connect/TR/TCMB+TR/Main+Menu/Duyurular/Basin/{year}
  detail:  /wps/wcm/connect/TR/TCMB+TR/Main+Menu/Duyurular/Basin/{year}/DUY{year}-{nn}

Each list row is structured as:

  <a class="collection-title" href=".../DUY{year}-{nn}"...>Title (year-nn)</a>
  …whitespace…
  <div class="collection-tag">DD/MM/YYYY</div>

IDENTITY. `external_id` is the Turkish release's own number, DUY{year}-{nn}.
Its English translation is published separately as ANO{year}-{nn}, but the
numbers are NOT the same document everywhere: the Turkish list carries a few
releases with no English version, and from November 2025 the two sequences
are offset by two (DUY2025-61 is the 2 December macroprudential release,
ANO2025-61 the 11 December rate decision). The English rows this lane held
until 2026-12-19 (ANO…) are retired by sync_news.py once the Turkish rows are
stored; the English TITLES are matched by date (`pair_english_titles`), never
by number.
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone

import requests
from lxml import html as lh

from src.news.loader import NewsItem
from src.news._htmltext import extract_body

BASE = "https://www.tcmb.gov.tr"
LIST_PATHS = {
    "tr": "/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Duyurular/Basin/{year}",
    "en": "/wps/wcm/connect/EN/TCMB+EN/Main+Menu/Announcements/Press+Releases/{year}",
}
DOC_PREFIX = {"tr": "DUY", "en": "ANO"}
LANGUAGE = "tr"

HEADERS = {"User-Agent": "Mozilla/5.0", "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5"}

# Cap stored body length so unusually long press releases don't bloat D1.
# 8 KB is enough for every TCMB release sampled (MPC meetings are ~3-4 KB).
BODY_MAX_CHARS = 8000

# Title anchor followed by the date div, with arbitrary whitespace + sibling
# markup between them. DOTALL lets `.*?` span newlines; non-greedy so we don't
# overrun into the next row.
_ROW_RE = re.compile(
    r'<a\s+class="collection-title"[^>]+href="(?P<href>/wps/[^"]*(?:ANO|DUY)(?P<year>\d{4})-(?P<num>\d+))"[^>]*>'
    r'(?P<label>[^<]+)</a>'
    r'.*?'
    r'<div\s+class="collection-tag">\s*(?P<date>\d{2}/\d{2}/\d{4})\s*</div>',
    re.IGNORECASE | re.DOTALL,
)


def _to_iso(raw: str) -> str:
    """TCMB publish dates are 'DD/MM/YYYY' (Turkey time, date-only)."""
    try:
        d = datetime.strptime(raw, "%d/%m/%Y")
    except ValueError:
        return datetime.now(timezone.utc).isoformat()
    return d.replace(tzinfo=timezone.utc).isoformat()


# Footer markers end the body at the page's boilerplate. "Türkiye Cumhuriyet
# Merkez Bankası" must NOT be one: it was, for the English pages, where it only
# appeared in the address footer — but most Turkish releases OPEN with it
# ("Türkiye Cumhuriyet Merkez Bankası (TCMB), makrofinansal istikrarı…"), so it
# would cut every Turkish body at its first paragraph. The body is scoped to the
# page's content block instead (`_content_html`), which keeps the address footer
# out without a marker that the text itself uses.
_FOOTER_MARKERS = (
    "Address:", "Adres:",
    "© Central Bank", "© Türkiye Cumhuriyet",
)


def _content_html(page: str) -> str:
    """The release's own block (`div.tcmb-content`), or the whole page when the
    template drifts — a missing wrapper must cost precision, not the body."""
    try:
        root = lh.fromstring(page)
    except (ValueError, lh.etree.ParserError):
        return page
    blocks = root.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' tcmb-content ')]")
    if not blocks:
        return page
    return "\n".join(lh.tostring(b, encoding="unicode") for b in blocks)


def body_from_html(page: str) -> str | None:
    """Extract the press-release body from a detail page's HTML.

    Captures <p> prose and any <table> blocks (rendered as Markdown) in
    document order — TCMB macroprudential releases put the caps/ratios in a
    table, so dropping tables would discard the substance of the release.
    include_lists: TCMB sometimes puts rate changes in a <ul> rather than a
    table; the content block holds no nav menus, so this is safe."""
    return extract_body(_content_html(page), _FOOTER_MARKERS, BODY_MAX_CHARS, include_lists=True)


def fetch_body(url: str, timeout: int = 30) -> str | None:
    """Fetch a TCMB detail page and extract the press-release body."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
    except requests.RequestException:
        return None
    if r.status_code != 200:
        return None
    r.encoding = r.encoding or "utf-8"
    return body_from_html(r.text)


def parse_list(page: str, lang: str = LANGUAGE) -> list[NewsItem]:
    """Every release a year's archive page lists, newest first."""
    items: list[NewsItem] = []
    seen: set[str] = set()
    for m in _ROW_RE.finditer(page):
        ext_id = f"{DOC_PREFIX[lang]}{m.group('year')}-{m.group('num')}"
        if ext_id in seen:
            continue
        seen.add(ext_id)
        # The list escapes its titles ("Karahan&rsquo;ın", "EVDS-MCP&#39;nin").
        label = re.sub(r"\s+", " ", html.unescape(m.group("label"))).strip()
        # Strip the trailing "(YYYY-NN)" tag that duplicates the ID
        label = re.sub(r"\s*\(\d{4}-\d+\)\s*$", "", label)
        date_str = m.group("date")
        items.append(NewsItem(
            source="tcmb",
            external_id=ext_id,
            published_at=_to_iso(date_str),
            ticker=None,
            category="press_release",
            title=label or ext_id,
            summary=None,
            url=BASE + m.group("href"),
            language=lang,
            raw_json=json.dumps(
                {"doc": ext_id, "label": label, "date": date_str},
                ensure_ascii=False,
            ),
        ))
    items.sort(key=lambda x: x.published_at, reverse=True)
    return items


def fetch(years: list[int] | None = None, years_back: int = 5,
          lang: str = LANGUAGE) -> list[NewsItem]:
    """Fetch press releases for the given years (defaults to current year
    and the prior `years_back-1` years). TCMB publishes ~50-70 press
    releases per year, so 5 years = ~300 items. Items returned
    newest-first by publish date."""
    if years is None:
        current = datetime.now(timezone.utc).year
        years = list(range(current, current - years_back, -1))
    items: list[NewsItem] = []
    for year in years:
        url = BASE + LIST_PATHS[lang].format(year=year)
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code != 200:
            continue
        r.encoding = r.encoding or "utf-8"
        items.extend(parse_list(r.text, lang))
    items.sort(key=lambda x: x.published_at, reverse=True)
    return items


def _num(ext_id: str) -> tuple[int, int]:
    m = re.search(r"(\d{4})-(\d+)$", ext_id)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def pair_english_titles(tr_items: list[NewsItem], en_items: list[NewsItem]) -> dict[str, str]:
    """TCMB's own English title for each Turkish release it translated, as
    {DUY id: English title}.

    Matched on the PUBLICATION DATE, in number order within the day — and only
    for a day on which both lists carry the same number of releases. Numbers
    cannot be used (the sequences drift apart; see the module docstring), and a
    day where the Turkish list has a release the English one lacks cannot be
    paired safely, so that day's releases are left for the model to translate.
    """
    def by_day(items: list[NewsItem]) -> dict[str, list[NewsItem]]:
        out: dict[str, list[NewsItem]] = {}
        for it in items:
            out.setdefault(it.published_at[:10], []).append(it)
        for v in out.values():
            v.sort(key=lambda it: _num(it.external_id))
        return out

    tr_days, en_days = by_day(tr_items), by_day(en_items)
    out: dict[str, str] = {}
    for day, trs in tr_days.items():
        ens = en_days.get(day) or []
        if len(ens) != len(trs):
            continue
        for t, e in zip(trs, ens):
            if e.title and e.title.strip():
                out[t.external_id] = e.title.strip()
    return out
