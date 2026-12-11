"""BDDK FinTürk scraper → `bddk_province_stats`.

FinTürk (bddk.org.tr/BultenFinTurk) is a jqGrid page backed by one JSON
endpoint. A POST of ``tabloNo``, ``donem`` ('YYYY-M'), the bank groups and the
provinces returns every requested cell at once, so a quarter is seven requests:
one per table, every group and every province in each.

Each response row is ``[group_code, year, month, province, group_name, v1…]``
with the value columns named in ``colNames``. Columns are mapped by name, never
by position, and an unknown column refuses the whole quarter.

Before a quarter is stored it must pass the identities BDDK's own numbers obey
exactly (checked on the 2026-9 release, 0 misses in 4,509 cells):
- cash loans = performing + non-performing;
- savings = TL + FX, other = TL + FX, total deposits = savings + other;
- gold deposits = real persons + legal persons;
- for every additive column, sector = deposit + dev_inv + participation =
  state + private + foreign;
- FinTürk's own loan-to-deposit, loan-to-savings and NPL ratios equal the
  quotients of the stored columns.
A quarter that fails is reported and not written.
"""
from __future__ import annotations

import re
import sqlite3
import time
from html import unescape

import requests

from src.finturk.schema import COLUMNS, STORED_COLUMNS, init_schema
from src.scrapers._http import bddk_verify

PAGE_URL = "https://www.bddk.org.tr/BultenFinTurk"
DATA_URL = "https://www.bddk.org.tr/BultenFinturk/tr/Home/VeriGetir"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; carthago-data/1.0)"}
REQUEST_PAUSE = 0.5
RATIO_TABLE = 5
# The gold table (7) answers HTTP 500 for the early quarters it does not cover.
OPTIONAL_TABLES = {7}

# FinTürk's own group codes → our slugs. These codes mean different groups from
# the monthly bulletin's 1000x codes, which is why the table stores a slug.
GROUPS = {
    "10001": "sector",
    "10002": "deposit",
    "10003": "dev_inv",
    "10004": "participation",
    "10005": "foreign",
    "10006": "state",
    "10007": "private",
}
GROUP_BY_NAME = {
    "SEKTÖR": "sector", "MEVDUAT": "deposit", "KALKINMA VE YATIRIM": "dev_inv",
    "KATILIM": "participation", "YABANCI": "foreign", "KAMU": "state",
    "YERLİ ÖZEL": "private",
}
BY_TYPE = ("deposit", "dev_inv", "participation")
BY_OWNER = ("state", "private", "foreign")

# Licence-plate numbers, keyed by the province names FinTürk prints.
PLATES = {
    "ADANA": "01", "ADIYAMAN": "02", "AFYONKARAHİSAR": "03", "AĞRI": "04",
    "AMASYA": "05", "ANKARA": "06", "ANTALYA": "07", "ARTVİN": "08",
    "AYDIN": "09", "BALIKESİR": "10", "BİLECİK": "11", "BİNGÖL": "12",
    "BİTLİS": "13", "BOLU": "14", "BURDUR": "15", "BURSA": "16",
    "ÇANAKKALE": "17", "ÇANKIRI": "18", "ÇORUM": "19", "DENİZLİ": "20",
    "DİYARBAKIR": "21", "EDİRNE": "22", "ELAZIĞ": "23", "ERZİNCAN": "24",
    "ERZURUM": "25", "ESKİŞEHİR": "26", "GAZİANTEP": "27", "GİRESUN": "28",
    "GÜMÜŞHANE": "29", "HAKKARİ": "30", "HATAY": "31", "ISPARTA": "32",
    "MERSİN": "33", "İSTANBUL": "34", "İZMİR": "35", "KARS": "36",
    "KASTAMONU": "37", "KAYSERİ": "38", "KIRKLARELİ": "39", "KIRŞEHİR": "40",
    "KOCAELİ": "41", "KONYA": "42", "KÜTAHYA": "43", "MALATYA": "44",
    "MANİSA": "45", "KAHRAMANMARAŞ": "46", "MARDİN": "47", "MUĞLA": "48",
    "MUŞ": "49", "NEVŞEHİR": "50", "NİĞDE": "51", "ORDU": "52",
    "RİZE": "53", "SAKARYA": "54", "SAMSUN": "55", "SİİRT": "56",
    "SİNOP": "57", "SİVAS": "58", "TEKİRDAĞ": "59", "TOKAT": "60",
    "TRABZON": "61", "TUNCELİ": "62", "ŞANLIURFA": "63", "UŞAK": "64",
    "VAN": "65", "YOZGAT": "66", "ZONGULDAK": "67", "AKSARAY": "68",
    "BAYBURT": "69", "KARAMAN": "70", "KIRIKKALE": "71", "BATMAN": "72",
    "ŞIRNAK": "73", "BARTIN": "74", "ARDAHAN": "75", "IĞDIR": "76",
    "YALOVA": "77", "KARABÜK": "78", "KİLİS": "79", "OSMANİYE": "80",
    "DÜZCE": "81", "YURT DIŞI": "abroad",
}

# Columns that add up across groups and provinces. Ratios, per-capita figures
# and persons-per-branch do not.
NON_ADDITIVE = {"population_per_branch", "loans_per_capita", "npl_per_capita",
                "savings_per_capita", "deposits_per_capita"}
ADDITIVE = tuple(c for c in STORED_COLUMNS if c not in NON_ADDITIVE)

# Row identities: (total, parts). Values are integers in thousand TL, so they
# hold exactly; the tolerance absorbs a one-unit rounding in BDDK's sums.
IDENTITIES = (
    ("loans_total", ("loans_performing", "loans_npl")),
    ("deposits_savings", ("deposits_savings_tl", "deposits_savings_fc")),
    ("deposits_other", ("deposits_other_tl", "deposits_other_fc")),
    ("deposits_total", ("deposits_savings", "deposits_other")),
    ("gold_deposits_total", ("gold_deposits_real", "gold_deposits_legal")),
)
TOLERANCE = 2.0
# FinTürk ratio column → (numerator, denominator) of stored columns, in %.
RATIOS = {
    "Toplam Nakdi Kredi Toplam Mevduat Oranı": ("loans_total", "deposits_total"),
    "Toplam Nakdi Kredi Tasarruf Mevduatı Oranı": ("loans_total", "deposits_savings"),
    "Takipteki Alacaklar Toplam Nakdi Kredi Oranı": ("loans_npl", "loans_total"),
}
RATIO_TOLERANCE = 0.01  # percentage points; BDDK prints four decimals


class FinturkError(RuntimeError):
    """The source answered with something this scraper must not store."""


# --------------------------------------------------------------------------- #
# periods
# --------------------------------------------------------------------------- #
def to_period(donem: str) -> str:
    """FinTürk's '2026-9' → our '2026-09'."""
    y, m = donem.split("-")
    return f"{int(y):04d}-{int(m):02d}"


def to_donem(period: str) -> str:
    y, m = period.split("-")
    return f"{int(y)}-{int(m)}"


def parse_periods(page_html: str) -> list[str]:
    """Quarters the page offers, oldest first, as 'YYYY-MM'."""
    m = re.search(r'id="ddlDonem"(.*?)</select>', page_html, flags=re.S)
    if not m:
        raise FinturkError("the FinTürk page has no period list")
    values = re.findall(r'<option value="(\d{4}-\d{1,2})"', m.group(1))
    return sorted({to_period(v) for v in values})


# --------------------------------------------------------------------------- #
# fetching
# --------------------------------------------------------------------------- #
def open_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


def fetch_page(session: requests.Session) -> str:
    # verify per request: a REQUESTS_CA_BUNDLE in the environment would
    # override a session-level setting and drop BDDK's missing intermediate.
    r = session.get(PAGE_URL, timeout=60, verify=bddk_verify())
    r.raise_for_status()
    return r.text


def fetch_table(session: requests.Session, table: int, period: str) -> dict | None:
    """One FinTürk table for one quarter, every group and province.

    Returns ``{"columns": [...], "rows": [[...], ...]}``, or None when the table
    is optional and the source has nothing for that quarter."""
    data = {"tabloNo": str(table), "donem": to_donem(period), "sehirList[0]": "HEPSİ"}
    for i, code in enumerate(GROUPS):
        data[f"tarafList[{i}]"] = code
    r = session.post(DATA_URL, data=data, timeout=90, verify=bddk_verify())
    if r.status_code != 200:
        if table in OPTIONAL_TABLES:
            return None
        raise FinturkError(f"table {table} {period}: HTTP {r.status_code}")
    try:
        payload = r.json()["Json"]
    except (ValueError, KeyError, TypeError) as exc:
        raise FinturkError(f"table {table} {period}: not the expected JSON") from exc
    if payload.get("uyari"):
        raise FinturkError(f"table {table} {period}: source warning {payload['uyari']!r}")
    names = [unescape(c) for c in payload.get("colNames") or []]
    grid = payload.get("data") or {}
    rows = [row.get("cell") for row in grid.get("rows") or []]
    return {"columns": names, "rows": rows}


# --------------------------------------------------------------------------- #
# parsing
# --------------------------------------------------------------------------- #
_KEY_COLUMNS = ("Eftodu", "Yıl", "Ay", "Şehir", "Grup")


def _num(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    raise FinturkError(f"non-numeric cell {value!r}")


def parse_table(table: int, payload: dict, period: str) -> dict[tuple[str, str], dict]:
    """Cells of one table keyed by (province_code, bank_group)."""
    names = payload["columns"]
    if tuple(names[:5]) != _KEY_COLUMNS:
        raise FinturkError(f"table {table}: unexpected key columns {names[:5]}")
    value_names = names[5:]
    if table == RATIO_TABLE:
        mapping = {n: n for n in value_names}
    else:
        known = dict(COLUMNS[table])
        unknown = [n for n in value_names if n not in known]
        if unknown:
            raise FinturkError(f"table {table}: unknown columns {unknown}")
        mapping = known
    want_y, want_m = (int(p) for p in period.split("-"))
    out: dict[tuple[str, str], dict] = {}
    for cell in payload["rows"]:
        if not cell or len(cell) != len(names):
            raise FinturkError(f"table {table}: a row of the wrong width")
        code, year, month, province, group_name = cell[:5]
        if (int(year), int(month)) != (want_y, want_m):
            raise FinturkError(f"table {table}: asked for {period}, got {year}-{month}")
        group = GROUPS.get(str(code))
        if group is None or GROUP_BY_NAME.get(group_name) != group:
            raise FinturkError(f"table {table}: unknown group {code} {group_name!r}")
        plate = PLATES.get(province)
        if plate is None:
            raise FinturkError(f"table {table}: unknown province {province!r}")
        values = {mapping[n]: _num(v) for n, v in zip(value_names, cell[5:])}
        values["province_name"] = province
        out[(plate, group)] = values
    return out


def build_rows(period: str, tables: dict[int, dict]) -> list[dict]:
    """Merge the parsed tables into one row per (province, group)."""
    keys: set[tuple[str, str]] = set()
    for t, cells in tables.items():
        if t != RATIO_TABLE:
            keys.update(cells)
    rows = []
    for plate, group in sorted(keys):
        row = {"period": period, "province_code": plate, "bank_group": group}
        name = None
        for col in STORED_COLUMNS:
            row[col] = None
        for t, cells in tables.items():
            if t == RATIO_TABLE:
                continue
            cell = cells.get((plate, group))
            if cell:
                name = name or cell["province_name"]
                for col, v in cell.items():
                    if col != "province_name":
                        row[col] = v
        row["province_name"] = name
        for col in ("branches", "population_per_branch"):
            if row[col] is not None:
                row[col] = int(round(row[col]))
        rows.append(row)
    return rows


# --------------------------------------------------------------------------- #
# validation
# --------------------------------------------------------------------------- #
def _close(a, b, tol=TOLERANCE) -> bool:
    return abs(a - b) <= tol


def validate(rows: list[dict], ratios: dict[tuple[str, str], dict] | None) -> list[str]:
    """Every identity the quarter breaks, as readable lines. Empty = clean."""
    problems: list[str] = []
    for r in rows:
        where = f"{r['period']} {r['province_code']} {r['bank_group']}"
        for total, parts in IDENTITIES:
            vals = [r[total]] + [r[p] for p in parts]
            if any(v is None for v in vals):
                continue            # a column BDDK left empty is not a break
            if not _close(vals[0], sum(vals[1:])):
                problems.append(f"{where}: {total} {vals[0]} != {' + '.join(parts)} {sum(vals[1:])}")
    by_key = {(r["province_code"], r["bank_group"]): r for r in rows}
    for plate in sorted({r["province_code"] for r in rows}):
        sector = by_key.get((plate, "sector"))
        if sector is None:
            problems.append(f"{plate}: no sector row")
            continue
        for split in (BY_TYPE, BY_OWNER):
            members = [by_key.get((plate, g)) for g in split]
            for col in ADDITIVE:
                if sector[col] is None:
                    continue
                parts = [m[col] for m in members if m is not None and m[col] is not None]
                if not _close(sector[col], sum(parts)):
                    problems.append(f"{plate} {col}: sector {sector[col]} != {'+'.join(split)} {sum(parts)}")
    if ratios:
        for key, printed in ratios.items():
            r = by_key.get(key)
            if r is None:
                continue
            for name, (num, den) in RATIOS.items():
                p = printed.get(name)
                if p is None or r[num] is None or not r[den]:
                    continue
                if abs(r[num] / r[den] * 100 - p) > RATIO_TOLERANCE:
                    problems.append(f"{key}: {name} printed {p}, columns give {r[num] / r[den] * 100:.4f}")
    return problems


# --------------------------------------------------------------------------- #
# storing
# --------------------------------------------------------------------------- #
_WRITE_COLS = ("period", "province_code", "bank_group", "province_name") + STORED_COLUMNS


def store_rows(conn: sqlite3.Connection, rows: list[dict]) -> dict[str, int]:
    """'new' / 'changed' / 'same'. An unchanged row keeps its `downloaded_at`,
    so re-reading a settled quarter writes nothing to D1."""
    counts = {"new": 0, "changed": 0, "same": 0}
    value_cols = ("province_name",) + STORED_COLUMNS
    select = (f"SELECT {', '.join(value_cols)} FROM bddk_province_stats "
              "WHERE period = ? AND province_code = ? AND bank_group = ?")
    insert = (f"INSERT INTO bddk_province_stats ({', '.join(_WRITE_COLS)}) "
              f"VALUES ({', '.join('?' for _ in _WRITE_COLS)})")
    update = (f"UPDATE bddk_province_stats SET {', '.join(f'{c} = ?' for c in value_cols)}, "
              "downloaded_at = CURRENT_TIMESTAMP WHERE period = ? AND province_code = ? AND bank_group = ?")
    for r in rows:
        key = (r["period"], r["province_code"], r["bank_group"])
        values = tuple(r[c] for c in value_cols)
        held = conn.execute(select, key).fetchone()
        if held is None:
            conn.execute(insert, key + values)
            counts["new"] += 1
        elif tuple(held) != values:
            conn.execute(update, values + key)
            counts["changed"] += 1
        else:
            counts["same"] += 1
    return counts


def held_periods(conn: sqlite3.Connection) -> list[str]:
    return [p for (p,) in conn.execute(
        "SELECT DISTINCT period FROM bddk_province_stats ORDER BY period")]


def scrape_period(session: requests.Session, period: str) -> tuple[list[dict], list[str]]:
    """Fetch, parse and check one quarter. Returns (rows, problems)."""
    tables: dict[int, dict] = {}
    for t in sorted(set(COLUMNS) | {RATIO_TABLE}):
        payload = fetch_table(session, t, period)
        time.sleep(REQUEST_PAUSE)
        if payload is None:
            continue
        tables[t] = parse_table(t, payload, period)
    rows = build_rows(period, tables)
    return rows, validate(rows, tables.get(RATIO_TABLE))


def open_db(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    init_schema(conn)
    return conn
