"""Turkish financial-press headlines: Bloomberg HT, Dünya, Anadolu Ajansı.

Headline and link only (Salim, 2026-12-24). The outlets' terms do not allow
their text to be republished, so the RSS description is read by the relevance
rule and then dropped: it is never stored. The headlines are collected for our
own use and shown nowhere on the site (web/app/lib/news-feed.ts). Ekonomim (bans reuse even
with attribution), NTV (personal use only, and nothing relevant in 160 items)
and Google News left the lane the same day.

The feeds carry an outlet's whole economy desk. `is_banking_relevant` keeps
what is about Turkish banks. The previous rule kept anything that contained
"kredi" or "faiz", and 38 of its last 100 items were about the sector: Fed and
ECB decisions, "deposit return" service pieces and bank CEOs' career advice
made up the rest. This rule keeps 49 of the same 100, read by hand: about 45
are on topic, and it still misses about 8 that name no bank or regulator
("4,5 milyon kişi kredi takibinde").

lxml in recover mode: it reads RSS and Atom, and AA's feed has unbalanced tags.
"""
from __future__ import annotations

import hashlib
import html as html_lib
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests
from lxml import etree

from src.news.bank_tagger import match_banks
from src.news.feed.model import FeedLine
from src.news.textnorm import normalize_tr

REPO_ROOT = Path(__file__).resolve().parents[3]
FEEDS_FILE = REPO_ROOT / "data" / "news" / "press_feeds.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}

# A feed is a rolling window; past this the outlet is serving something else.
MAX_ITEMS_PER_FEED = 60


def _rx(*stems: str) -> re.Pattern[str]:
    """Stems matched at a LEFT word boundary only. Turkish adds suffixes, so
    "banka" must catch "bankaların", while "akreditasyon" must not match
    "kredi". A stem that needs a right edge carries its own `\\b`."""
    return re.compile(r"(?<!\w)(?:" + "|".join(stems) + ")")


_BANK = _rx(
    "akbank", "garanti bbva", "garanti bankas", "yapı kredi", "yapıkredi", "iş bankas",
    "ziraat bankas", "ziraat katılım", "vakıfbank", "vakıf katılım", "halkbank", "şekerbank",
    "denizbank", r"qnb\b", "albaraka", "kuveyt türk", "fibabanka", "odeabank", "anadolubank",
    r"tskb\b", "eximbank", "türkiye finans", "emlak katılım", "hayat finans", "enpara",
    "ing türkiye", r"teb\b", "hsbc türkiye")
_REGULATOR = _rx(
    "bddk", "tcmb", "tmsf", r"spk\b", "türkiye cumhuriyet merkez bankas", "bankacılık sektör",
    r"kkm\b", "hazine ve maliye", "katılım fonu")
# "Merkez Bankası" with no country is the CBRT in the Turkish press.
_CENTRAL_BANK = _rx("merkez bankas")
_POLICY = _rx("kredi", "rezerv", "faiz", "mevduat", "zorunlu karşılık", "enflasyon", "likidite")
_SOVEREIGN = _rx("fitch", "moody", r"s&p\b", "standard & poor")
_TOPIC = _rx(
    "mevduat", "kredi", "banka", "faiz", "rezerv", "takip", "tahvil", "swap", "sendikasyon",
    "konkordato", "yeniden yapılandırma", "yabancı yatırımc", "yabancılar")
_DOMESTIC = _rx(
    "türkiye", r"türk\b", "yurt içi", r"tl\b", "liralık", r"lira\b", r"hazine\b", "çiftçi",
    "ihtiyaç kredi", "kredi kart", "ticari kredi", "borsada", "yabancı yatırımc", "yabancılar",
    "döviz mevduat")
_FOREIGN = _rx(
    r"fed\b", r"amb\b", r"ecb\b", "abd", "japon", r"boj\b", "rusya", r"çin\b", "çinli",
    "avrupa merkez", "avrupa'", "bundesbank", "almanya", "fransa", "malezya", "avustur", "imf",
    "nvidia", "volkswagen", "bitcoin", "altın", "petrol", "emtia", "küresel piyasa",
    "ingiltere", "orta doğu", "bis genel")
_SERVICE = _rx(
    "aylık getirisi", r"ne kadar\?", "nasıl yapılır", "hesaplama", "kariyer tavsiye",
    "60 saniyede", "haftalık özet", "başlıkla geçen hafta", "son dakika altın")


def is_banking_relevant(title: str, summary: str | None = None) -> bool:
    """True if the item is news about Turkish banks or their regulation.

    The headline decides; the summary only settles which country an otherwise
    neutral headline is about, or names the bank the headline leaves out.
    """
    t = normalize_tr(title)
    both = f"{t} {normalize_tr(summary)}"
    if _SERVICE.search(t):
        return False
    if _BANK.search(t) or _REGULATOR.search(t):
        return True
    if _FOREIGN.search(t):
        return False
    if _BANK.search(both) or _REGULATOR.search(both):
        return True
    if _CENTRAL_BANK.search(t) and _POLICY.search(t):
        return True
    if _SOVEREIGN.search(t) and _DOMESTIC.search(t):
        return True
    return bool(_TOPIC.search(t) and _DOMESTIC.search(both))


def _clean_text(raw: str | None) -> str | None:
    """Strip HTML tags + CDATA, unescape entities, collapse whitespace."""
    if not raw:
        return None
    text = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", raw, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def _canonical_link(url: str | None) -> str | None:
    """Drop tracking query params + fragment + trailing slash so the same
    article from the same feed yields a stable id across runs."""
    if not url:
        return None
    url = url.strip()
    url = url.split("#", 1)[0]
    url = re.sub(r"[?&](utm_[^=]+|fbclid|gclid)=[^&]*", "", url)
    url = re.sub(r"\?$", "", url)
    return url.rstrip("/") or url


def _external_id(canonical_link: str) -> str:
    """Short, stable id for the (source, external_id) primary key. Same link
    → same id, so re-scrapes upsert in place and a story syndicated to the
    same URL never duplicates."""
    return hashlib.sha1(canonical_link.encode("utf-8")).hexdigest()[:16]


def _to_iso(raw: str | None) -> str | None:
    """RSS pubDate (RFC 822) or Atom timestamp (ISO-8601) → ISO-8601 UTC, or
    None. A line with no readable time is dropped: stamping it "now" would put
    an old story at the top of a feed ordered by time."""
    raw = (raw or "").strip()
    dt = None
    try:
        dt = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _child_text(el, *local_names: str) -> str | None:
    """First non-empty child by local-name (namespace-agnostic). For <link>
    with no text (Atom), fall back to its href attribute."""
    for nm in local_names:
        for child in el.xpath(f"./*[local-name()='{nm}']"):
            if child.text and child.text.strip():
                return child.text.strip()
            href = child.get("href")
            if href and href.strip():
                return href.strip()
    return None


def parse_feed(content: bytes, outlet: str) -> tuple[list[FeedLine], int]:
    """One feed's bytes → (relevant headlines, items the feed held).

    Pure, no network. The second number tells an outlet with nothing on banks
    today from an outlet whose feed came back empty.
    """
    parser = etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False)
    try:
        root = etree.fromstring(content, parser=parser)
    except etree.XMLSyntaxError:
        return [], 0
    if root is None:
        return [], 0

    entries = root.xpath("//*[local-name()='item'] | //*[local-name()='entry']")
    lines: dict[str, FeedLine] = {}
    for el in entries[:MAX_ITEMS_PER_FEED]:
        title = _clean_text(_child_text(el, "title"))
        link = _canonical_link(_child_text(el, "link", "guid", "id"))
        published = _to_iso(_child_text(el, "pubDate", "published", "updated", "date"))
        if not title or not published or not (link or "").startswith("https://"):
            continue
        summary = _clean_text(_child_text(el, "description", "summary", "content"))
        if not is_banking_relevant(title, summary):
            continue
        ext_id = _external_id(link)
        lines.setdefault(ext_id, FeedLine(
            source="press", external_id=ext_id, published_at=published, has_time=True,
            outlet=outlet, title=title, url=link,
            bank_tickers=tuple(sorted(match_banks(title)))))
    return list(lines.values()), len(entries)


def feeds() -> list[dict[str, str]]:
    """The enabled feeds of data/news/press_feeds.json."""
    data = json.loads(FEEDS_FILE.read_text(encoding="utf-8"))
    return [f for f in data["feeds"] if f["enabled"]]


def fetch_feed(feed: dict[str, str], request_timeout: int = 25) -> tuple[list[FeedLine], int]:
    """Fetch and parse one outlet. Raises when the outlet does not answer."""
    r = requests.get(feed["url"], headers=HEADERS, timeout=request_timeout)
    r.raise_for_status()
    return parse_feed(r.content, feed["outlet"])
