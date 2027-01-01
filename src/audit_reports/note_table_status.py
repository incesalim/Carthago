"""One line for every report of the dataset: is it there, was it read right, what is in doubt?

`status(database)` reads the merged dataset and returns what the admin page
(/admin/coverage, "Report tables") shows. It is stored next to the dataset as
`status.json`; the site reads that one object and no database.

The state of a report, the first that fits:

    unread   no table could be read; `reason` says why
    check    a main statement lacks a period the bank printed, or its TL, currency or total
             column; far fewer tables than the bank's other reports of that kind (a new
             bank's first four aside); or one figure in fifty or more is doubtful
    doubts   some figures are doubtful
    hand     nothing is doubtful, and a person's eye read or settled some of the figures
    clean    nothing is doubtful
"""

from __future__ import annotations

import collections
import sqlite3
import statistics
from pathlib import Path

SCHEMA = "report-dataset-status-1"
MOST_DOUBTFUL = 0.02
FEW_TABLES = 0.7  # of the median of the bank's reports for the same kind of quarter
WORST = 6  # tables with doubtful figures named for each report

# what a report must hold: (table, period) with any figure or dash in it
SPLIT = ("stmt-assets", "stmt-liabilities", "form-00")  # printed as TP, YP and Toplam, all three of them
STATEMENTS = [
    *((t, p) for t in (*SPLIT, "stmt-income", "stmt-cash") for p in ("current", "prior")),
    ("stmt-equity", "current"), ("stmt-equity-onceki", "prior"),
]
_INCOME, _CASH, _EQUITY = ("stmt-income", "prior"), ("stmt-cash", "prior"), ("stmt-equity-onceki", "prior")
_OFF_BALANCE = ("form-00", "prior")
# A bank in its first year has no prior period to print. Looked up on the page of each report.
NOT_PRINTED = {
    **{("DUNYAK", f"2024Q{q}"): {_INCOME, _CASH, _EQUITY} for q in (1, 2, 3, 4)},
    ("DUNYAK", "2025Q3"): {_INCOME},  # nine months and the last three, both of 2025
    **{("HAYATK", f"2023Q{q}"): {_INCOME, _CASH, _EQUITY, _OFF_BALANCE} for q in (1, 2)},
    ("TOMK", "2023Q3"): {_EQUITY},
}
FIRST_YEAR = 4  # reports of a new bank that hold fewer tables than its later ones


def _state(f: dict) -> str:
    if f["missing"] or f["tables"] < FEW_TABLES * f["usual_tables"] or f["doubtful"] >= MOST_DOUBTFUL * max(1, f["figures"]):
        return "check"
    if f["doubtful"]:
        return "doubts"
    return "hand" if f["by_eye"] else "clean"


def status(database: Path) -> dict:
    con = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    filings: dict[tuple, dict] = {}
    columns = "bank_ticker, period, kind, bank_group, source_file, tables_read, figures_as_printed, drawn_pages, figures_by_eye"
    for bank, period, kind, group, source, tables, other, drawn, by_eye in con.execute(f"SELECT {columns} FROM report_filings"):
        filings[bank, period, kind] = dict(
            bank=bank, period=period, kind=kind, group=group, source=source.split(":")[0], tables=tables, other_figures=other,
            drawn_pages=drawn, by_eye=by_eye, figures=0, proven=0, read=0, doubtful=0, missing=[], doubts=[],
        )
    for *key, verdict, n in con.execute(
        "SELECT bank_ticker, period, kind, verdict, count(*) FROM report_figures WHERE printed_value <> 0 GROUP BY 1, 2, 3, 4"
    ):
        f = filings[tuple(key)]
        f[verdict] = n
        f["figures"] += n
    there = collections.defaultdict(set)
    names = sorted({t for t, _ in STATEMENTS})
    wide = {
        (t, when): n for t, when, n in con.execute("SELECT table_id, period_type, count(*) FROM report_columns GROUP BY 1, 2") if t in SPLIT
    }
    for *key, table, when, n in con.execute(
        "SELECT bank_ticker, period, kind, table_id, period_type, count(DISTINCT column_no) FROM report_figures"
        f" WHERE table_id IN ({','.join('?' * len(names))}) GROUP BY 1, 2, 3, 4, 5",
        names,
    ):
        if n >= wide.get((table, when), 1):
            there[tuple(key)].add((table, when))
    for *key, table, n, page in con.execute(
        "SELECT bank_ticker, period, kind, table_id, count(*) AS n, min(source_page) FROM report_figures"
        " WHERE verdict = 'doubtful' AND printed_value <> 0 GROUP BY 1, 2, 3, 4 ORDER BY n DESC, 4"
    ):
        filings[tuple(key)]["doubts"].append([table, n, page])
    statements = [
        dict(bank=b, period=p, kind=k, table=t, doubtful=n, page=page)
        for (b, p, k), f in sorted(filings.items()) for t, n, page in f["doubts"] if t in names
    ]  # fmt: skip
    sizes = collections.defaultdict(list)  # a year-end report holds more tables than an interim one
    for (bank, period, kind), f in filings.items():
        sizes[bank, kind, period.endswith("Q4")].append(f["tables"])
    periods = collections.defaultdict(set)
    for bank, period, _ in filings:
        periods[bank].add(period)
    begins = min(map(min, periods.values()), default="")
    for (bank, period, kind), f in filings.items():
        absent = NOT_PRINTED.get((bank, period), ())
        f["missing"] = [[t, p] for t, p in STATEMENTS if (t, p) not in there[bank, period, kind] and (t, p) not in absent]
        f["usual_tables"] = round(statistics.median(sizes[bank, kind, period.endswith("Q4")]))
        if min(periods[bank]) > begins and period in sorted(periods[bank])[:FIRST_YEAR]:
            f["usual_tables"] = min(f["usual_tables"], f["tables"])
        f["tables_in_doubt"], f["doubts"] = len(f["doubts"]), f["doubts"][:WORST]
        f["state"] = _state(f)
    unread = [
        dict(bank=b, period=p, kind=k, state="unread", reason=reason)
        for b, p, k, reason in con.execute("SELECT bank_ticker, period, kind, reason FROM report_filings_unread")
    ]
    tables = dict(con.execute("SELECT table_id, table_name FROM report_tables"))
    built, version = con.execute("SELECT max(extracted_at), max(reader_version) FROM report_filings").fetchone()
    con.close()
    every = sorted([*filings.values(), *unread], key=lambda f: (f["bank"], f["period"], f["kind"]))
    named = {t for f in filings.values() for t, *_ in [*f["doubts"], *f["missing"]]}
    return dict(
        schema=SCHEMA, built_at=f"{built.replace(' ', 'T')}Z" if built else None, reader_version=version,
        tables={t: tables[t] for t in sorted(named) if t in tables}, filings=every, statements=statements,
    )


def summary(x: dict) -> list[str]:
    """For the log of the run: the states counted, and every report that needs a look with the reason, and the figures of main statements still in doubt."""
    n = collections.Counter(f["state"] for f in x["filings"])
    lines = [f"{len(x['filings'])} reports: " + ", ".join(f"{n[s]} {s}" for s in ("clean", "hand", "doubts", "check", "unread"))]
    for f in x["filings"]:
        if f["state"] == "check":
            lacks = "; ".join(" ".join(m) for m in f["missing"])
            lines.append(
                f"check: {f['bank']} {f['period']} {f['kind']}, {f['doubtful']} of {f['figures']} figures doubtful"
                f" (most: {' '.join(str(d) for d in f['doubts'][0]) if f['doubts'] else '-'}), {f['tables']} tables (usually {f['usual_tables']}), lacks: {lacks or '-'}"
            )
    where = collections.defaultdict(list)
    for f in x.get("statements", ()):
        where[f["bank"], f["table"]].append(f"{f['period']} {f['kind'][0]} {f['doubtful']} p.{f['page']}")
    return lines + [f"main statement in doubt: {bank} {table}: {'; '.join(w)}" for (bank, table), w in sorted(where.items())]
