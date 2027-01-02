"""The audit tables the site uses beside the dataset of every table (`state/report-tables/`).

Both read the same reports, with different programs. Every figure of the site's
tables is looked up in the dataset at the place that means the same: the
printed row of a statement, or the cell of a form (`NOTES`). What differs is
listed with the dataset's verdict, for a look at the page; what the dataset has
no table for is counted, not judged. Read only, from the SQLite copies in R2:
no D1 row is read.
"""

from __future__ import annotations

import collections
import functools
import re
import sqlite3
from pathlib import Path

from src.audit_reports import statement_tables as M
from src.audit_reports.note_table_headers import low

KEY = "bank_ticker = ? AND period = ? AND kind = ?"
_EQUITY = ["paid_in_capital", "share_premium", "share_cancellation_profits", "other_capital_reserves", "oci_not_reclassified_1", "oci_not_reclassified_2",
           "oci_not_reclassified_3", "oci_reclassified_1", "oci_reclassified_2", "oci_reclassified_3", "profit_reserves", "prior_period_profit_loss",
           "period_net_profit_loss", "total_equity", "minority_interest", "total_equity_incl_minority"]
_THREE = {"amount_tl": 2, "amount_fc": 3, "amount_total": 4}
# lane: (the site's table, which of its rows, its columns -> the dataset's, the dataset's table)
STATEMENTS = {
    "assets": ("bank_audit_balance_sheet", "statement = 'assets'", _THREE, "stmt-assets"),
    "liabilities": ("bank_audit_balance_sheet", "statement = 'liabilities'", _THREE, "stmt-liabilities"),
    "off balance": ("bank_audit_balance_sheet", "statement = 'off_balance'", _THREE, "form-00"),
    "profit and loss": ("bank_audit_profit_loss", "1", {"amount": 2}, "stmt-income"),
    "other comprehensive income": ("bank_audit_oci", "1", {"amount": 1}, "form-01"),
    "cash flow": ("bank_audit_cash_flow", "1", {"amount": 2}, "stmt-cash"),
    "equity": ("bank_audit_equity_change", "period_type = 'current'", {c: n + 2 for n, c in enumerate(_EQUITY)}, "stmt-equity"),
    "equity, prior": ("bank_audit_equity_change", "period_type = 'prior'", {c: n + 2 for n, c in enumerate(_EQUITY)}, "stmt-equity-onceki"),
}


def _both(table: str, rows: dict, columns: dict) -> dict:
    """{site column: ((current table, row, column), (prior table, row, column))} of a form with both periods side by side."""
    return {name: ((table, no, columns["current"]), (table, no, columns["prior"])) for name, no in rows.items()}


def _twins(table: str, prior: str, cells: dict) -> dict:
    """The prior period in a table of its own; where that one numbers its rows anew, the row at the same place (`_figures`)."""
    return {name: ((table, *at), (prior, *at)) for name, at in cells.items()}


_BUCKETS = {"lt_1m": 1, "1_3m": 2, "3_12m": 3, "1_5y": 4, "gt_5y": 5, "non_sensitive": 6, "total": 7}
_GROUPS = {"III": 1, "IV": 2, "V": 3}
_CURRENCIES = {"EUR": 1, "USD": 2, "OTHER": 3, "TOTAL": 4}
# site table: (the column that names the row, or None, {its value: {site column: (current cell, prior cell)}})
NOTES = {
    "bank_audit_capital": (None, {None: _both("form-03", {
        "cet1_capital": 42, "additional_tier1_capital": 59, "tier1_capital": 60, "tier2_capital": 73, "total_capital": 84, "total_rwa": 85, "cet1_ratio": 87,
        "tier1_ratio": 88, "capital_adequacy_ratio": 89, "total_buffer_requirement_ratio": 91, "capital_conservation_buffer_ratio": 92,
        "countercyclical_buffer_ratio": 93, "systemic_buffer_ratio": 94, "cet1_available_buffer_ratio": 95}, {"current": 1, "prior": 2})}),
    "bank_audit_liquidity": (None, {None: {
        **_twins("form-16", "form-18", {"lcr_hqla_total": (421, 3), "lcr_hqla_fc": (421, 4), "lcr_net_cash_outflows_total": (422, 3),
                                        "lcr_net_cash_outflows_fc": (422, 4), "lcr_total": (423, 3), "lcr_fc": (423, 4)}),
        **_twins("form-15", "form-17", {"lcr_cash_outflows_total": (414, 3), "lcr_cash_outflows_fc": (414, 4), "lcr_cash_inflows_total": (419, 3), "lcr_cash_inflows_fc": (419, 4)}),
        **_twins("form-20", "form-21", {"nsfr": (543, 5)}),
        "leverage_ratio": (("form-22", 622, 2), ("form-22", 622, 1)),
    }}),
    "bank_audit_fx_position": ("currency", {currency: {
        name: (("form-10", now, c), ("form-10", before, c))
        for name, (now, before) in {"on_bs_assets": (261, 281), "on_bs_liab": (272, 282), "net_on_balance": (274, 283), "net_off_balance": (275, 284),
                                    "off_bs_receivable": (276, 285), "off_bs_payable": (277, 286)}.items()
    } for currency, c in _CURRENCIES.items()}),
    "bank_audit_repricing": ("bucket", {bucket: _twins("form-11", "form-12", {"rate_sensitive_assets": (303, c), "rate_sensitive_liab": (313, c)}) for bucket, c in _BUCKETS.items()}),
    "bank_audit_npl_movement": ("group_code", {group: _twins("form-42", "form-42-onceki", {
        name: (no, c) for name, no in {"opening_balance": 235, "additions": 236, "transfers_in": 237, "transfers_out": 238, "collections": 239, "write_offs": 240,
                                       "sold": 241, "closing_balance": 246, "provision": 247, "net_balance": 248}.items()
    }) for group, c in _GROUPS.items()}),
    "bank_audit_profile": ("", {"": {c: (("text", c, "value"),) * 2 for c in ("branches_domestic", "branches_foreign", "branches_total", "personnel")}}),
    "bank_audit_free_provision": ("", {"": {"free_provision": (("text", "free_provision", "value"),) * 2, "free_provision_prior": (("text", "free_provision", "before"),) * 2}}),
}
# rows found by their name: site table, its columns -> the form's, the form and its prior twin
SECTORS = {
    "bank_audit_loans_by_sector": ({"stage2_amount": 1, "stage3_amount": 2, "ecl_amount": 4}, "form-08", "form-08-onceki"),
    "bank_audit_risk_profile": ({"tl_amount": 18, "fc_amount": 19, "total": 20}, "form-05", "form-05-onceki"),
}
# the site's names of the sectors, in the order of the form's rows
_SECTOR_ROWS = ["agri_total", "agri_farming", "agri_forestry", "agri_fishery", "mfg_total", "mfg_mining", "mfg_production", "mfg_utilities", "construction",
                "svc_total", "svc_trade", "svc_hospitality", "svc_transport", "svc_financial", "svc_realestate", "svc_professional", "svc_education", "svc_health",
                "other", "total"]
# tables whose cells stand in no one place of the dataset: are their figures in it at all?
ELSEWHERE = {
    "bank_audit_credit_quality": ["stage1_amount", "stage2_amount", "stage3_amount", "total_amount"],
    "bank_audit_loans_currency": ["tl_amount", "fc_amount"],
}
# the site's table: why the dataset cannot take its place
NO_TABLE = {"bank_audit_opinion": "the auditor's opinion, words", "bank_audit_prose": "the text of the notes"}
ACTS = ("same", "sign", "rounding", "different", "only on the site", "only in the dataset")


@functools.lru_cache(maxsize=None)
def _form(label: str) -> tuple[str, str]:
    return M._code(label), M._name(label)


@functools.lru_cache(maxsize=None)
def _alike(form: tuple, said: tuple, row: tuple) -> float:
    """How well a row of the site carries the form's name of a row, or the bank's own words for it."""
    return max(M._score(dict(code=c, name=n), dict(code=row[0], names=[row[1]])) for c, n in {form, said} if n or c) if form[1] else 0.0


def _pairs(form: tuple, said: tuple, rows: tuple, same) -> list[tuple[int, int]]:
    """Rows of the dataset and of the site that are one printed row, in the order of both: by name, and by figures
    (`same(i, j)`), because the site holds some reports in English. What stands between two such pairs is paired by its
    code where the codes around it agree, and in its order where as many rows stand there on both sides."""
    n, m = len(form), len(rows)
    score = [[_alike(form[i], said[i], rows[j]) + (1.0 if same(i, j) else 0.0) for j in range(m)] for i in range(n)]
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = score[i - 1][j - 1]
            best[i][j] = max(best[i - 1][j], best[i][j - 1], best[i - 1][j - 1] + s - 0.3 if s >= 0.55 else 0.0)
    pairs, i, j = [], n, m
    while i and j:
        s = score[i - 1][j - 1]
        if s >= 0.55 and abs(best[i][j] - (best[i - 1][j - 1] + s - 0.3)) < 1e-9:
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif best[i][j] == best[i - 1][j]:
            i -= 1
        else:
            j -= 1
    ends = [(-1, -1), *pairs[::-1], (n, m)]
    codes = lambda i, j: 0 <= i < n and 0 <= j < m and rows[j][0] and rows[j][0] in (form[i][0], said[i][0])  # noqa: E731
    for (a, b), (c, d) in zip(ends, ends[1:]):
        left = [j for j in range(b + 1, d) if not _NO_ROW.match(rows[j][1])]
        in_order = len(left) == c - a - 1
        for i in range(a + 1, c):
            j = left[0] if in_order and left else next((j for j in left if (codes(a, b) or codes(c, d)) and codes(i, j)), None)
            if j is not None:
                pairs.append((i, j))
                left = [k for k in left if k > j]
    return sorted(pairs)


_MONTH = r"(ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik|january|march|april|june|july|september|october|december)"
_NO_ROW = re.compile(rf"^[\W\d]*{_MONTH}?[\W\d]*{_MONTH}?[\W\d]*$")  # "1 OCAK - 31 MART": the heading of a column


def judge(site: float | None, new: float | None, ratio: bool = False) -> str | None:
    """None where both print nothing: a dash is 0 on one side and absent on the other."""
    if not site and not new:
        return None
    if not site:
        return "only in the dataset"
    if not new:
        return "only on the site"
    if abs(site - new) <= 0.5 * (0 if ratio else 1) or site == new:
        return "same"
    if abs(site + new) <= 0.5:
        return "sign"
    if abs(abs(site) - abs(new)) <= (0.011 if ratio else 1.01):
        return "rounding"
    return "different"


_RENUMBERED = {"form-12": "form-11", "form-17": "form-15", "form-18": "form-16", "form-21": "form-20"}


def _figures(con: sqlite3.Connection, key: tuple, layout: dict) -> dict:
    at = {(t, no): layout[of][n][0] for t, of in _RENUMBERED.items() for n, (no, _) in enumerate(layout[t])}
    F = {
        (t, at.get((t, no), no), c): (v if amount is None else amount, verdict, evidence, page)
        for t, no, c, v, amount, verdict, evidence, page in con.execute(
            f"SELECT table_id, row_no, column_no, printed_value, amount_tl_thousand, verdict, evidence, source_page FROM report_figures WHERE {KEY}", key)
    }
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'report_sentence_figures'").fetchone():
        for item, *values, verdict, evidence, page in con.execute(
            f"SELECT item, value, year_end_before, verdict, evidence, source_page FROM report_sentence_figures WHERE {KEY}", key
        ):
            F |= {("text", item, name): (v, verdict, evidence, page) for name, v in zip(("value", "before"), values) if v is not None}
    # the form prints "Kaldıraç oranı" twice, as the heading of its part and as its row: a bank's figure stands in one of them
    return {("form-22", 622, c): x for (t, no, c), x in F.items() if (t, no) == ("form-22", 623)} | F


def _rows(con: sqlite3.Connection, key: tuple, layout: dict) -> dict:
    """{table: [(row no, the bank's words for it or the form's)]} in the printed order."""
    said = {(t, no): s for t, no, s in con.execute(f"SELECT table_id, row_no, printed_label FROM report_row_labels WHERE {KEY}", key)}
    return {t: [(no, label, said.get((t, no))) for no, label in rows] for t, rows in layout.items()}


def _select(con: sqlite3.Connection, table: str, names: list[str], where: str, key: tuple, order: str = "1") -> list[tuple]:
    have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
    return con.execute(f"SELECT {', '.join(n if n in have else 'NULL' for n in names)} FROM {table} WHERE {KEY} AND ({where}) ORDER BY {order}", key).fetchall()


def _statement(lane: str, site: sqlite3.Connection, key: tuple, rows: dict, F: dict):
    """(what, site figure, place in the dataset) of one statement; rows are paired by code, name and order."""
    table, where, columns, of = STATEMENTS[lane]
    mine = _select(site, table, ["hierarchy", "item_name", *columns], where, key, "item_order")
    if not mine or not any(t == of for t, *_ in F):
        return "in the dataset" if mine else "on the site"
    names = [" ".join(filter(None, (h, n))) for h, n, *_ in mine]
    theirs = [(no, label) for no, label, _ in rows[of]]

    def same(i: int, j: int) -> bool:
        a, b = [F.get((of, theirs[i][0], c), (None,))[0] or 0 for c in columns.values()], [v or 0 for v in mine[j][2:]]
        return any(a) and all(abs(v - w) < 1.01 for v, w in zip(a, b))

    pairs = _pairs(tuple(_form(label) for _, label in theirs), tuple(_form(said or "") for *_, said in rows[of]), tuple(_form(n) for n in names), same)
    out, taken = [], set()
    for i, j in pairs:
        taken.add(j)
        for c, v in zip(columns, mine[j][2:]):
            out.append((f"{names[j][:60]} {c}", v, (of, theirs[i][0], columns[c])))
    found = {i for i, _ in pairs}
    for i, (no, label) in enumerate(theirs):
        if i not in found and "isse ba" not in label:  # the site leaves the earnings per share out
            out += [(f"[no such row on the site] {label[:60]} {c}", None, (of, no, n)) for c, n in columns.items()]
    for j in sorted(set(range(len(mine))) - taken):
        what = "a heading kept as a row" if _NO_ROW.match(_form(names[j])[1]) else "no such row in the dataset"
        out += [(f"[{what}] {names[j][:60]} {c}", v, None) for c, v in zip(columns, mine[j][2:])]
    return out


def _note(table: str, site: sqlite3.Connection, key: tuple, F: dict):
    by, cells = NOTES[table]
    out, kept = [], False
    for name, metrics in cells.items():
        columns = list(metrics)
        for period_type, *values in _select(site, table, ["period_type", *columns], f"{by} = '{name}'" if by else "1", key):
            side, kept = 0 if period_type == "current" else 1, True
            out += [(f"{name or ''} {c} {period_type}".strip(), v, metrics[c][side]) for c, v in zip(columns, values) if any(t == metrics[c][side][0] for t, *_ in F)]
    return out or ("in the dataset" if kept else "on the site")


def _sector(table: str, site: sqlite3.Connection, key: tuple, rows: dict, F: dict):
    columns, now, before = SECTORS[table]
    out, kept = [], False
    for period_type, of in (("current", now), ("prior", before)):
        mine = _select(site, table, ["raw_label", "sector", *columns], f"period_type = '{period_type}'", key)
        kept |= bool(mine)
        if not mine or not any(t == of for t, *_ in F):
            continue
        place = {re.sub(r"[^a-z]", "", low(label))[:14]: no for no, label, _ in rows[of]}
        if len(rows[of]) == len(_SECTOR_ROWS):
            place = dict(zip(_SECTOR_ROWS, (no for no, *_ in rows[of])))
        for raw, sector, *values in mine:
            no = place.get(sector) or place.get(re.sub(r"[^a-z]", "", low(raw or ""))[:14])
            if no is not None:
                # the provisions stand under TFRS 9 or, in a form of the old regulation, one column further
                out += [(f"{sector} {c} {period_type}", v, (of, no, 5 if c == "ecl_amount" and (of, no, 4) not in F else n)) for (c, n), v in zip(columns.items(), values)]
    return out or ("in the dataset" if kept else "on the site")


def _elsewhere(v: float, at: tuple | None, place: dict, name: dict, other: set) -> str:
    """Where else in the same report the dataset holds the site's figure, the same table first."""
    found = sorted(place.get(round(abs(v), 4), ()), key=lambda x: (at is None or x[0] != at[0], x))
    if found:
        t, no, c = found[0]
        return f"stands in {t} row {no} column {c}: {(name.get(t, {}).get(no) or '')[:40]}"
    return "stands outside the forms" if abs(v) in other else ""


def _row_sums(F: dict) -> set:
    """What two to four neighbouring cells of a printed row add up to: the site keeps the close-watch loans as one figure, the form in three columns."""
    rows = collections.defaultdict(dict)
    for (t, no, c), (v, *_) in F.items():
        if v is not None and t != "text":  # a figure out of a sentence has no neighbours
            rows[t, no][c] = v
    out = set()
    for cells in rows.values():
        for c in cells:
            total = cells[c]
            for d in range(c + 1, c + 4):
                if d not in cells:
                    break
                total += cells[d]
                out.add(round(abs(total)))
    return out


def _found(v: float | None, place: dict, other: set, added: set) -> str:
    if not v:
        return ""
    if round(abs(v), 4) in place or abs(v) in other:
        return "in the dataset"
    return "a sum the site makes" if round(abs(v)) in added else "not found"


def compare(site_db: Path, dataset: Path) -> dict:
    site, new = (sqlite3.connect(f"file:{p}?mode=ro", uri=True) for p in (site_db, dataset))
    mine = {tuple(k) for k in site.execute("SELECT DISTINCT bank_ticker, period, kind FROM bank_audit_extractions WHERE success = 1")}
    theirs = {tuple(k) for k in new.execute("SELECT bank_ticker, period, kind FROM report_filings")}
    layout = collections.defaultdict(list)
    for t, no, label in new.execute("SELECT table_id, row_no, label FROM report_rows ORDER BY table_id, position"):
        layout[t].append((no, label))
    tables = {r[0] for r in site.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    n, verdicts, list_, reports, elsewhere = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), [], collections.defaultdict(set), collections.defaultdict(collections.Counter)
    for key in sorted(mine & theirs):
        F, rows = _figures(new, key, layout), _rows(new, key, layout)
        name = {t: {no: said or label for no, label, said in r} for t, r in rows.items()}
        place = collections.defaultdict(list)
        for (t, no, c), (v, *_) in F.items():
            if v:
                place[round(abs(v), 4)].append((t, no, c))
        unit = new.execute(f"SELECT printed_unit FROM report_filings WHERE {KEY}", key).fetchone()[0]
        scale = 1000 if "mil" in low(unit or "") else 1
        other = {abs(v) * s for v, in new.execute(f"SELECT printed_value FROM report_other_figures WHERE {KEY}", key) for s in {1, scale}}
        lanes = {lane: lambda lane=lane: _statement(lane, site, key, rows, F) for lane in STATEMENTS if STATEMENTS[lane][0] in tables}
        lanes |= {t: lambda t=t: _note(t, site, key, F) for t in NOTES if t in tables}
        lanes |= {t: lambda t=t: _sector(t, site, key, rows, F) for t in SECTORS if t in tables}
        for lane, read in lanes.items():
            cells = read()
            if isinstance(cells, str):
                n[lane][f"without the table {cells}"] += 1
                if cells == "in the dataset":
                    list_.append((lane, "no table", *key, "[the whole table]", None, None, "-", "", None, ""))
                continue
            n[lane]["reports"] += 1
            for what, v, at in cells:
                w, verdict, evidence, page = F.get(at, (None, "-", "", None))
                if lane == "bank_audit_npl_movement" and v and w:
                    v, w = abs(v), abs(w)  # the site keeps what leaves the group without its minus
                act = judge(v, w, ratio="ratio" in what or "nsfr" in what or "lcr_total" in what or "lcr_fc" in what)
                if act is None:
                    continue
                n[lane][act] += 1
                if act != "same":
                    verdicts[lane, act][verdict] += 1
                    reports[lane].add(key)
                    list_.append((lane, act, *key, what, v, w, verdict, evidence, page, _elsewhere(v, at, place, name, other) if v else ""))
        added = _row_sums(F)
        for table, columns in ELSEWHERE.items():
            if table in tables:
                more = ["section", "period_type", "source_page"] if table == "bank_audit_credit_quality" else []
                for *about, last in ((*r[: len(more)], r[len(more):]) for r in _select(site, table, [*more, *columns], "1", key)):
                    where = [_found(v, place, other, added) for v in last]
                    # a total the page does not print: the site adds its stages up
                    if len(last) == 4 and where[3] == "not found" and abs((last[3] or 0) - sum(v or 0 for v in last[:3])) < 0.5 and "not found" not in where[:3]:
                        where[3] = "a sum the site makes"
                    for c, v, w in zip(columns, last, where):
                        if w:
                            elsewhere[table][w] += 1
                            if w == "not found" and more:
                                list_.append((table, w, *key, f"{about[0]} {c} {about[1]}", v, None, "-", "", about[2], ""))
    for con in (site, new):
        con.close()
    return dict(both=len(mine & theirs), only_site=sorted(mine - theirs), only_dataset=sorted(theirs - mine), counts={k: dict(v) for k, v in n.items()},
                verdicts={k: dict(v) for k, v in verdicts.items()}, reports={k: len(v) for k, v in reports.items()}, list=list_, elsewhere={k: dict(v) for k, v in elsewhere.items()})


def report(x: dict, most: int = 25000) -> list[str]:
    since = [k for k in x["only_dataset"] if k[1] >= "2022"]
    lines = [f"{x['both']} reports in both; on the site only: {len(x['only_site'])}; in the dataset only: {len(x['only_dataset'])}, of them {len(since)} since 2022"]
    lines += [f"only on the site: {' '.join(k)}" for k in x["only_site"]] + [f"only in the dataset: {' '.join(k)}" for k in since]
    for lane, n in x["counts"].items():
        compared = sum(n.get(a, 0) for a in ACTS)
        lines.append(f"lane {lane}: {n.get('reports', 0)} reports, {compared} figures, " + ", ".join(f"{n.get(a, 0)} {a}" for a in ACTS) + f"; {x['reports'].get(lane, 0)} reports with a difference; "
                     f"{n.get('without the table on the site', 0)} reports without the table on the site, {n.get('without the table in the dataset', 0)} in the dataset")
        for act in ACTS[1:]:
            if v := x["verdicts"].get((lane, act)):
                lines.append(f"   {act}: " + ", ".join(f"{k} {c}" for k, c in sorted(v.items())))
    lines += [f"elsewhere {t}: " + ", ".join(f"{c} {k}" for k, c in sorted(v.items())) for t, v in x["elsewhere"].items()] + [f"no table for {t}: {why}" for t, why in NO_TABLE.items()]
    show = lambda v: "-" if v is None else f"{v:.10g}"  # noqa: E731
    # what only the dataset holds is listed for the statements alone: a note the site never read would fill the log
    listed = [d for d in x["list"] if d[1] != "only in the dataset" or d[0] in STATEMENTS]
    for lane, act, bank, period, kind, what, v, w, verdict, evidence, page, seen in listed[:most]:
        lines.append(f"diff|{lane}|{act}|{bank}_{period}_{kind[0]}|{what}|{show(v)}|{show(w)}|{verdict}|{evidence}|p.{page}|{seen}")
    if len(x["list"]) > len(listed[:most]):
        lines.append(f"{len(x['list']) - len(listed[:most])} more differences are not listed")
    return lines
