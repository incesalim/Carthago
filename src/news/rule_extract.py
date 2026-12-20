"""TCMB rule parameters read by a model, gated before anything is published.

Salim (2026-12-19): "Bence bu işi de yapay zekâya havale etmeliyiz. DeepSeek'e."
The rule-based parsers in web/app/lib/regulation.ts read TCMB's fixed phrasings;
a new phrasing reads as nothing. A model reads any phrasing, but it does not
signal doubt (AGENTS.md: three confidently wrong figures in 80 calls, every one
`found=true`), so abstention is structural. Every extraction passes through
`problems()` before it can reach the page:

1. LITERAL — every number must appear as a number in the release's own text
   ("yüzde 3,5", "%3,5"). Catches an invented figure; it does NOT catch a real
   figure put on the wrong row (KOBİ ↔ KOBİ dışı both appear in one table).
2. CONTINUITY — a stated previous value ("yüzde 4,5 olan…", "Önceki Oran")
   must equal the value in force before this release, when we know it. A
   swapped row fails here, because each row's old value is a different number.
3. SHAPE — keys and periods come from closed lists; a ratio is within 0–100;
   a cap's new value differs from its old one unless the release says so.

The third eye is the existing parser: the page shows a figure the parser and
the model agree on; a model-only figure only when it passed 1–3; and on a
disagreement it keeps the last agreed value and alerts. That comparison lives
next to the parsers, in TypeScript.
"""
from __future__ import annotations

import hashlib
import json
import re

from src.news import kimi

# Part of body_hash, so bumping it re-reads every release on the next run.
# v2 (2026-12-20): the prompt is unchanged; the daily lane gained a second
# read when the model returns none of the figures the parser found (the first
# stored run missed the 2026-12-10 rate decision a backtest had read the night
# before: the same request does not always return the same answer).
PROMPT_VERSION = "2026-12-20.v2"
SEED = 20261219

CAP_KEYS = ("gpl", "vehicle", "overdraft", "sme", "nonsme", "fx")
CAP_PERIODS = ("eight_week", "monthly")
REPO_STATES = ("suspended", "resumed")

SYSTEM = """Sen Türkiye Cumhuriyet Merkez Bankası (TCMB) basın duyurularından
yürürlüğe giren düzenleme parametrelerini çıkaran bir okuyucusun. Metin
Türkçedir; ondalık ayırıcı virgüldür ("yüzde 3,5" = 3.5).

KURALLAR
- Yalnızca BU duyurunun KARAR VERDİĞİ ya da DEĞİŞTİRDİĞİ parametreleri yaz.
  Duyuruda geçmişe dönük anlatılan, tahmin edilen ya da başka bir kararı
  özetleyen rakamları yazma (ör. enflasyon, kredi büyümesi gerçekleşmeleri,
  mevduat faizleri, rezervler).
- Bir rakamı metinde YAZMIYORSA uydurma; alanı null bırak ya da listeye ekleme.
- "Önceki oran"/"… olan"/"…'ten" ile verilen eski değeri prev'e, yeni değeri
  new'e yaz. Eski değer metinde yoksa prev null.
- Sayıları ondalık NOKTA ile JSON sayısı olarak yaz (3,5 → 3.5).
- Kredi türü anahtarları: gpl = tüketicilere ihtiyaç kredileri, vehicle =
  taşıt kredileri, overdraft = kredili mevduat hesabı limitleri, sme = KOBİ'lere
  TL krediler, nonsme = KOBİ dışı işletmelere TL krediler, fx = yabancı para
  krediler. "İhtiyaç ve taşıt" tek satırda geçiyorsa İKİ ayrı kayıt yaz.
- period: "eight_week" (sekiz haftalık) ya da "monthly" (aylık).
- Zorunlu karşılık oranları için liability (yükümlülük, metindeki gibi) ve
  maturity (vade, metindeki gibi) yaz.
- binds_on: yeni oranların tesis/yürürlük tarihi (YYYY-AA-GG), yoksa null.
- repo_auctions: bir hafta vadeli repo ihalelerine ara verildiyse "suspended",
  yeniden başlandıysa "resumed", konu değilse null.

ÇIKTI (yalnızca geçerli JSON):
{"policy_rate": {"prev": number|null, "new": number}|null,
 "overnight_lending": {"prev": number|null, "new": number}|null,
 "overnight_borrowing": {"prev": number|null, "new": number}|null,
 "reserve_ratios": [{"liability": str, "maturity": str, "prev": number|null, "new": number}],
 "terminated": [{"label": str, "was": number}],
 "growth_caps": [{"key": str, "period": str, "prev": number|null, "new": number}],
 "binds_on": str|null,
 "repo_auctions": str|null}"""


def body_hash(body: str) -> str:
    return hashlib.sha256((PROMPT_VERSION + "\n" + body).encode()).hexdigest()[:16]


def extract(title: str, body: str, seed: int = SEED) -> tuple[dict, str]:
    """One release → (extraction, model id). Temperature 0, fixed seed."""
    resp = kimi.chat_completion(
        [{"role": "system", "content": SYSTEM},
         {"role": "user", "content": f"BAŞLIK: {title}\n\nMETİN:\n{body}"}],
        temperature=0.0, json_object=True, seed=seed)
    parsed = kimi.extract_json(resp)
    return (parsed if isinstance(parsed, dict) else {}), resp.get("model", "") or "llm"


# --- gates -------------------------------------------------------------------

# A number token in the release: "3,5", "%3,5", "yüzde 35", "16 Ocak 2026".
_NUM_RE = re.compile(r"(?<![\d.,])(\d+(?:,\d+)?)(?![\d])")


def numbers_in(body: str) -> set[float]:
    found = {float(t.replace(",", ".")) for t in _NUM_RE.findall(body or "")}
    # "yüzde sıfır" — TCMB writes a zero ratio as a word.
    if re.search(r"\bsıfır", (body or "").replace("I", "ı").lower()):
        found.add(0.0)
    return found


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _pairs(ext: dict):
    """(key, prev, new) for every figure the extraction states."""
    for k in ("policy_rate", "overnight_lending", "overnight_borrowing"):
        v = ext.get(k)
        if isinstance(v, dict):
            yield k, v.get("prev"), v.get("new")
    for r in ext.get("reserve_ratios") or []:
        if isinstance(r, dict):
            yield f"rr:{r.get('liability')}|{r.get('maturity')}", r.get("prev"), r.get("new")
    for c in ext.get("growth_caps") or []:
        if isinstance(c, dict):
            yield f"cap:{c.get('key')}:{c.get('period')}", c.get("prev"), c.get("new")
    for t in ext.get("terminated") or []:
        if isinstance(t, dict):
            yield f"terminated:{t.get('label')}", None, t.get("was")


def problems(ext: dict, body: str, prior: dict[str, float] | None = None) -> list[str]:
    """Every reason this extraction must not be published as it is. Empty
    list = it passed. `prior` maps a key ("policy_rate", "cap:sme:eight_week")
    to the value in force before this release."""
    out: list[str] = []
    present = numbers_in(body)
    prior = prior or {}
    for c in ext.get("growth_caps") or []:
        if not isinstance(c, dict) or c.get("key") not in CAP_KEYS or c.get("period") not in CAP_PERIODS:
            out.append(f"shape: unknown cap {c!r}")
    if ext.get("repo_auctions") not in (None, *REPO_STATES):
        out.append(f"shape: repo_auctions={ext.get('repo_auctions')!r}")
    b = ext.get("binds_on")
    if b is not None and not (isinstance(b, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", b)):
        out.append(f"shape: binds_on={b!r}")
    for key, prev, new in _pairs(ext):
        if key.startswith("terminated:") and new is None:
            continue    # a rule ended with no figure stated is still a rule ended
        n, p = _num(new), _num(prev)
        if n is None or (prev is not None and p is None):
            out.append(f"shape: {key} not a number ({prev!r} → {new!r})")
            continue
        for v in (p, n):
            if v is not None and not 0 <= v <= 100:
                out.append(f"shape: {key} {v} outside 0–100")
            if v is not None and v not in present:
                out.append(f"literal: {key} {v:g} is not in the text")
        if p is not None and key in prior and abs(prior[key] - p) > 1e-9:
            out.append(f"continuity: {key} says previous {p:g}, in force was {prior[key]:g}")
    return out


def advance(prior: dict[str, float], ext: dict) -> dict[str, float]:
    """The values in force after this release (for the next one's continuity)."""
    state = dict(prior)
    for key, _prev, new in _pairs(ext):
        n = _num(new)
        if n is not None and not key.startswith("terminated:"):
            state[key] = n
    return state


def to_json(ext: dict) -> str:
    return json.dumps(ext, ensure_ascii=False, sort_keys=True)


# --- the third eye: the rule-based parser -------------------------------------

# Model key → the parser's fact id (src/news/briefing_facts._observations_tr).
PARSER_IDS = {"policy_rate": "policy_rate", "overnight_lending": "on_lending",
              "overnight_borrowing": "on_borrowing", "cap:gpl": "loan_general",
              "cap:vehicle": "loan_vehicle", "cap:overdraft": "loan_overdraft",
              "cap:sme": "loan_sme", "cap:nonsme": "loan_nonsme", "cap:fx": "loan_fx"}


def model_values(ext: dict) -> dict[str, float]:
    """{parser fact id: new value} for what both readers can state."""
    out: dict[str, float] = {}
    for key, _prev, new in _pairs(ext):
        base = ":".join(key.split(":")[:2]) if key.startswith("cap:") else key
        fid = PARSER_IDS.get(base)
        if fid and _num(new) is not None:
            out[fid] = float(new)
    return out


def compare(model: dict[str, float], parser: dict[str, float]) -> dict[str, list[str]]:
    """agree / disagree / model_only / parser_only, by fact id."""
    out: dict[str, list[str]] = {"agree": [], "disagree": [], "model_only": [], "parser_only": []}
    for fid in sorted(set(model) | set(parser)):
        if fid in model and fid in parser:
            out["agree" if abs(model[fid] - parser[fid]) < 1e-9 else "disagree"].append(fid)
        else:
            out["model_only" if fid in model else "parser_only"].append(fid)
    return out
