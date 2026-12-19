"""English titles for the Turkish regulator feed (`news_item_translations`).

Since 2026-12-19 the regulation lane holds one language — the Turkish original
of every TCMB and BDDK release — and the English page shows a translation
(Salim: "Kaynağımız tek dilli olmalı"). The bodies, the parsers and the weekly
briefing all read the Turkish text; this table exists only so the English page
does not print Turkish headlines.

Two kinds of translation, in order of preference:

1. OFFICIAL — TCMB publishes its own English version of most releases under the
   same number (DUY2026-53 ↔ ANO2026-53). Its title is the regulator's own
   translation and needs no model. `model = 'official:tcmb'`.
2. MODEL — everything else (all of BDDK, and the few TCMB releases with no
   English version) is translated once by the LLM the briefing uses.

A translation is DISPLAY TEXT ONLY. Nothing classifies, parses or cites from
it. Checked before it is stored: every digit run in the original must appear in
the translation the same number of times (a decision number, a date or a ratio
that changes in translation is a wrong title, and the Turkish one is shown
instead). A failed translation is simply absent — the page falls back to the
original title, so a model outage costs language, never data.

Each row records the original title it translated (`source_title`). When a
regulator edits a title the stored translation no longer matches and is redone.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter

from src.news import kimi

TARGET = "en"
SOURCES = ("tcmb", "bddk", "resmigazete")
OFFICIAL_TCMB = "official:tcmb"
BATCH = 30


_DIGITS = re.compile(r"\d+")


def digit_runs(text: str) -> Counter:
    """Digit runs as a multiset. "%4,5" and "4.5%" both give {4, 5}; "12 Kasım
    2026" and "November 12, 2026" both give {12, 2026}."""
    return Counter(_DIGITS.findall(text or ""))


def faithful(original: str, translated: str | None) -> bool:
    if not translated or not translated.strip():
        return False
    return digit_runs(original) == digit_runs(translated)


def pending(conn: sqlite3.Connection, limit: int | None = None) -> list[tuple[str, str, str]]:
    """(source, external_id, title) of Turkish regulator rows with no current
    translation — never translated, or translated from a title since edited."""
    sql = f"""SELECT n.source, n.external_id, n.title
                FROM news_items n
                LEFT JOIN news_item_translations t
                  ON t.source = n.source AND t.external_id = n.external_id AND t.language = ?
               WHERE n.source IN ({','.join('?' * len(SOURCES))})
                 AND n.language = 'tr'
                 AND (t.title IS NULL OR t.source_title <> n.title)
               ORDER BY n.published_at DESC"""
    if limit is not None:
        sql += f" LIMIT {int(limit)}"
    return [tuple(r) for r in conn.execute(sql, (TARGET, *SOURCES))]


def store(conn: sqlite3.Connection, rows: list[tuple[str, str, str, str, str]]) -> int:
    """rows: (source, external_id, title, source_title, model). Skips a row
    identical to the stored one, so a re-run writes nothing (fetched_at drives
    the D1 push)."""
    n = 0
    for source, ext, title, source_title, model in rows:
        old = conn.execute(
            "SELECT title, source_title, model FROM news_item_translations "
            "WHERE source = ? AND external_id = ? AND language = ?",
            (source, ext, TARGET)).fetchone()
        if old is not None and tuple(old) == (title, source_title, model):
            continue
        conn.execute(
            "INSERT OR REPLACE INTO news_item_translations "
            "(source, external_id, language, title, source_title, model, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
            (source, ext, TARGET, title, source_title, model))
        n += 1
    conn.commit()
    return n


def store_official_tcmb(conn: sqlite3.Connection, english_titles: dict[str, str]) -> int:
    """TCMB's own English titles (external_id → title) for the Turkish rows
    that have one. A release TCMB did not translate is left for the model."""
    rows = []
    for ext, tr_title in conn.execute(
            "SELECT external_id, title FROM news_items WHERE source = 'tcmb' AND language = 'tr'"):
        en = english_titles.get(ext)
        if en and en.strip():
            rows.append(("tcmb", ext, en.strip(), tr_title, OFFICIAL_TCMB))
    return store(conn, rows)


_SYSTEM = """You translate the titles of Turkish banking-regulator announcements
(TCMB = Central Bank of the Republic of Türkiye, "CBRT"; BDDK = Banking
Regulation and Supervision Agency, "BRSA") into English, in the regulator's own
official style ("Press Release on Interest Rates", "Board Decision on ...").

RULES
- Translate faithfully. Add nothing, drop nothing, explain nothing.
- Keep EVERY number exactly: dates, decision numbers, ratios, amounts, years.
  Keep the "(DD.MM.YYYY - NNNNN)" prefix of a board decision as it is.
- Keep proper names (companies, banks, people) exactly as written, including
  "A.Ş.".
- Use "Türkiye", not "Turkey".

INPUT: a JSON object {"items": [{"i": 0, "tr": "..."}, ...]}
OUTPUT: a JSON object {"items": [{"i": 0, "en": "..."}, ...]} with one entry per
input item, same "i". Valid JSON only."""


def translate_batch(titles: list[str]) -> tuple[list[str | None], str]:
    """Translate a batch; returns (translations aligned with input, model id).
    A translation that loses or invents a number comes back as None."""
    payload = {"items": [{"i": i, "tr": t} for i, t in enumerate(titles)]}
    resp = kimi.chat_completion(
        [{"role": "system", "content": _SYSTEM},
         {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        temperature=0.0, json_object=True, seed=20261219)
    parsed = kimi.extract_json(resp)
    got: dict[int, str] = {}
    for it in (parsed.get("items") if isinstance(parsed, dict) else None) or []:
        if isinstance(it, dict) and isinstance(it.get("i"), int) and isinstance(it.get("en"), str):
            got[it["i"]] = it["en"].strip()
    out = [got.get(i) if faithful(t, got.get(i)) else None for i, t in enumerate(titles)]
    return out, resp.get("model", "") or "llm"
