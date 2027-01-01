"""TÜİK statistical-portal client — discover + download bulletin Excel tables.

The robust deterministic channel (reverse-engineered from the `emraher/tuikr`
R package; the SDMX `nsiws.tuik.gov.tr/rest` endpoint 401s without auth, and
the `data.tuik.gov.tr/Bulten` pages are JS-rendered):

  1. GET veriportali.tuik.gov.tr/<lang>/statistical-themes   → sets NSC_ESNS cookie
  2. GET .../api/<lang>/data/statistical-themes (Referer/Origin/X-Requested-With)
     → ~1 MB JSON theme tree; leaf `url` fields carry the exact Excel URLs
       (GIVEN, never constructed) and SDMX dataflow ids in databrowser URLs.
       The Excel form was `/api/<lang>/data/downloads?t=i&p=<encoded>` until
       December 2026 and is `/api/<lang>/data/statistical-table/<uuid>/download`
       since; `is_download` accepts both
  3. GET the download URL (same session) → .xls (OLE2/BIFF) → pandas/xlrd

A single `TuikClient` instance reuses one cookie session + one cached theme
tree, so each refresh fetches the tree once and resolves every table by name.
"""
from __future__ import annotations

import io
import re
from functools import lru_cache

import pandas as pd
import requests

BASE = "https://veriportali.tuik.gov.tr"
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


def is_download(url: str) -> bool:
    """Whether a theme-tree leaf is an Excel download (either URL form)."""
    return "downloads?" in url or (
        "/statistical-table/" in url and url.rstrip("/").endswith("/download")
    )


class TuikClient:
    def __init__(self, lang: str = "en", timeout: int = 60):
        self.lang = lang
        self.timeout = timeout
        self.s = requests.Session()
        self.s.headers.update(
            {
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "en-US,en;q=0.9,tr-TR;q=0.8,tr;q=0.7",
                "User-Agent": _UA,
            }
        )
        self._tree: list[tuple[str, str]] | None = None  # [(full_label, url)]
        self._press: list[tuple[str, str]] = []  # latest press release per theme

    # -- discovery ---------------------------------------------------------
    def _load_tree(self) -> list[tuple[str, str]]:
        if self._tree is not None:
            return self._tree
        page = f"{BASE}/{self.lang}/statistical-themes"
        self.s.get(page, timeout=self.timeout)  # sets NSC_ESNS cookie
        api = f"{BASE}/api/{self.lang}/data/statistical-themes"
        r = self.s.get(
            api,
            headers={"Referer": page, "Origin": BASE, "X-Requested-With": "XMLHttpRequest"},
            timeout=self.timeout,
        )
        r.raise_for_status()
        flat: list[tuple[str, str]] = []

        def walk(node: dict, path: list[str]) -> None:
            name = node.get("name", "")
            url = node.get("url", "")
            p = path + [name]
            if url and is_download(url):
                flat.append((" / ".join(p), url))
            elif url and "/press/" in url:
                self._press.append((" / ".join(p), url))
            for c in node.get("children", []) or []:
                walk(c, p)

        for n in r.json()["data"]:
            walk(n, [])
        if not flat:
            # An unrecognised URL form reads exactly like "every table was
            # removed": all four lookups miss and each blames its own table.
            raise RuntimeError(
                "TÜİK theme tree lists no Excel downloads — the portal's URL form changed"
            )
        self._tree = flat
        return flat

    def find_url(self, pattern: str, exclude: str | None = None) -> str:
        """First Excel-download URL whose theme path matches `pattern` (regex,
        case-insensitive) and not `exclude`. Raises if none."""
        rx = re.compile(pattern, re.I)
        ex = re.compile(exclude, re.I) if exclude else None
        for label, url in self._load_tree():
            if rx.search(label) and not (ex and ex.search(label)):
                return url
        raise LookupError(f"no TÜİK table matches {pattern!r}")

    def _press_data(self, page: str) -> dict:
        self.s.get(BASE + page, timeout=self.timeout)
        r = self.s.get(
            f"{BASE}/api{page}",
            headers={"Referer": BASE + page, "Origin": BASE, "X-Requested-With": "XMLHttpRequest"},
            timeout=self.timeout,
        )
        r.raise_for_status()
        return r.json()["data"]

    def find_press_url(self, press: str, pattern: str) -> str:
        """The Excel URL of a table attached to a theme's latest press release.

        Some tables leave the theme tree and stay attached to the bulletin
        itself: the D-PPI Main Industrial Groupings did, between the September
        and October 2026 releases. `press` names the theme (matched against the
        tree path from its start), `pattern` the attached table's title.

        The tree's own link can be months old (in December 2026 it still gave
        foreign trade's June bulletin while October's was out); such a page
        names the current one under `lastPress`, which is followed.
        """
        self._load_tree()
        page = next((u for label, u in self._press if re.match(press, label, re.I)), None)
        if page is None:
            raise LookupError(f"no TÜİK press release matches {press!r}")
        data = self._press_data(page)
        newer = (data.get("lastPress") or {}).get("url")
        if newer and newer != page:
            page, data = newer, self._press_data(newer)
        rx = re.compile(pattern, re.I)
        for t in data.get("tables") or []:
            if rx.search(t.get("title") or "") and t.get("url"):
                return t["url"]
        raise LookupError(f"no table in {page} matches {pattern!r}")

    # -- download ----------------------------------------------------------
    def download_table(self, pattern: str, exclude: str | None = None,
                       press: str | None = None) -> pd.DataFrame:
        """Resolve a table by name pattern, download its .xls, return the first
        sheet as a header-less DataFrame (raw cells — the parser handles layout).
        With `press`, look on that theme's latest press release instead."""
        url = self.find_press_url(press, pattern) if press else self.find_url(pattern, exclude)
        full = url if url.startswith("http") else BASE + url
        r = self.s.get(full, headers={"Accept": "*/*", "Referer": BASE + "/"}, timeout=self.timeout)
        r.raise_for_status()
        xl = pd.ExcelFile(io.BytesIO(r.content))  # xlrd (OLE2) / openpyxl by magic
        return xl.parse(xl.sheet_names[0], header=None)


@lru_cache(maxsize=1)
def get_client() -> TuikClient:
    return TuikClient()
