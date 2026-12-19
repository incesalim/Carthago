"""TEMPORARY (branch only): dump every TCMB release 2022-2026 in both languages
so the Turkish parsers can be checked against the English ones. Deleted before merge."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
from src.news.sources import tcmb  # noqa: E402

OUT = REPO_ROOT / "tests" / "fixtures" / "tcmb_tr"
RAW = {"DUY2026-52", "DUY2026-49", "DUY2026-53", "DUY2026-26"}


def get(url: str) -> str | None:
    try:
        r = requests.get(url, headers=tcmb.HEADERS, timeout=40)
    except requests.RequestException:
        return None
    if r.status_code != 200:
        return None
    r.encoding = r.encoding or "utf-8"
    return r.text


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    years = [2022, 2023, 2024, 2025, 2026]
    tr = tcmb.fetch(years=years, lang="tr")
    en = {i.external_id: i for i in tcmb.fetch(years=years, lang="en")}
    print(f"tr={len(tr)} en={len(en)}")

    def one(it):
        page = get(it.url)
        doc = json.loads(it.raw_json)["doc"]
        if page and doc in RAW:
            (OUT / f"{doc}.html").write_text(page, encoding="utf-8")
        e = en.get(it.external_id)
        epage = get(e.url) if e else None
        return {
            "id": it.external_id, "date": it.published_at[:10],
            "tr_title": it.title, "tr_url": it.url,
            "tr_body": tcmb.body_from_html(page) if page else None,
            "en_title": e.title if e else None,
            "en_body": tcmb.body_from_html(epage) if epage else None,
        }

    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(one, tr))
    lst = get(tcmb.BASE + tcmb.LIST_PATHS["tr"].format(year=2026))
    if lst:
        (OUT / "list-2026.html").write_text(lst, encoding="utf-8")
    (OUT / "bilingual_dump.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("empty tr bodies:", sum(1 for r in rows if not r["tr_body"]))


if __name__ == "__main__":
    main()
