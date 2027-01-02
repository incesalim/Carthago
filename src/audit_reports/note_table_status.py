"""One line for every report of the dataset: is it there, was it read right, what is in doubt?

`status(database)` reads the merged dataset and returns what the admin page
(/admin/coverage, "Report tables") shows. It is stored next to the dataset as
`status.json`; the site reads that one object and no database. `table_lists(database)`
gives, bank by bank, every table of every report and how it was read; the page asks
for a bank's list (`tables/<BANK>.json`) when one of its reports is opened.

The state of a report, the first that fits:

    unread   no table could be read; `reason` says why
    check    a main statement lacks a period the bank printed, or its TL, currency or total
             column, or a row that nearly every report has (`lost`); far fewer tables than the bank's other reports of that kind (a new
             bank's first four aside); or one figure in fifty or more is doubtful
    doubts   some figures are doubtful, or the report prints a note that was not read, or a note whose rows are set by law
             (own funds, liquidity, funding, leverage) lacks some that nearly every report has (`lost_rows`)
    hand     nothing is doubtful, and a person's eye read or settled some of the figures
    clean    nothing is doubtful

The state of one table of a report:

    verified  every figure is proven
    read      read, and some of its figures have no second witness
    hand      a person's eye read or settled some of its figures
    doubtful  some of its figures are doubtful
    partial   rows that nearly every report has were not read from it
    own       read under the bank's own column headings, which the layout does not have
    unread    the report prints it and the reader did not take it
    expected  the bank's other reports or its peers print it, and nothing of it is found in this one
"""

from __future__ import annotations

import collections
import sqlite3
import statistics
from pathlib import Path

from src.audit_reports.note_tables import BY_LAW

SCHEMA = "report-dataset-status-1"
MOST_DOUBTFUL = 0.02
USUAL_ROW = 0.95  # the share of the group's reports that print a row, for its absence to mean something
OWN_HABIT = 0.5  # a row that half of the bank's own reports lack is one the bank does not print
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
ROW_NOT_PRINTED: set[tuple] = {  # (bank, period, kind, table, row no): looked up on the page, the bank left the row out
    ("ICBCT", "2020Q1", "consolidated", "stmt-income", 67),  # "XXIV." is the net profit of the period there
    ("TAKAS", "2023Q1", "unconsolidated", "stmt-cash", 27),  # "1.2.7" is the other deposits there
}
USUAL_TABLE = 0.9  # the share of the group's reports in one quarter that hold a note, for its absence to mean something
FEW_PEERS = 5  # reports of a group in one quarter, for a share of them to mean something
_LEFT_OUT = {  # bank, tables: reports that were looked through and do not print them
    ("AKTIF", "form-17 form-18"): "2021Q1c 2021Q1u 2021Q2c 2021Q2u 2021Q3c 2021Q3u 2021Q4c 2021Q4u",  # the liquidity ratio of this period only
    ("DUNYAK", "form-86"): "2024Q2u 2024Q3u 2024Q4u",  # the risk group's loans of this period only
    ("ISCTR", "form-42-onceki"): "2021Q1u 2021Q3u 2022Q3c 2022Q3u 2023Q3c 2023Q3u 2024Q3c 2024Q3u 2025Q1c 2025Q1u 2025Q3c 2025Q3u",
    ("KUVEYT", "form-24-onceki"): "2022Q2c 2023Q2u 2024Q2c 2024Q2u",
    ("TAKAS", "form-80"): "2023Q1u 2024Q3u 2025Q1u 2025Q3u",
}
TABLE_NOT_PRINTED = {
    (bank, x[:6], {"c": "consolidated", "u": "unconsolidated"}[x[6]], table)
    for (bank, tables), reports in _LEFT_OUT.items()
    for table in tables.split()
    for x in reports.split()
}
NOTE_NOT_PRINTED: set[tuple] = set()  # (bank, table): looked up, the bank never prints the note
FIRST_YEAR = 4  # reports of a new bank that hold fewer tables than its later ones


def _rows_lost(con: sqlite3.Connection, groups: dict[tuple, str], names: list[str]) -> tuple[dict, dict]:
    """Rows of the tables `names` that nearly every report has and this one lacks.

    No other check sees these: a row that was never read leaves no figure to doubt, and a sum with a part missing is
    not counted against the others (ING 2025Q4 had no "II. İTFA EDİLMİŞ MALİYETİ İLE ÖLÇÜLEN FİNANSAL VARLIKLAR").
    Returns the rows lost by report, and by bank those it never has: its own layout, or a name the reader does not know.
    """
    have, of_group, of_bank = collections.defaultdict(set), collections.Counter(), collections.Counter()
    for *key, table, no in con.execute(
        " UNION ".join(  # a row the bank names and leaves empty has a label and no figures
            f"SELECT bank_ticker, period, kind, table_id, row_no FROM {t} WHERE table_id IN ({','.join('?' * len(names))})"
            for t in ("report_figures", "report_row_labels")
        ),
        names * 2,
    ):
        have[*key, table].add(no)
    absent = set(con.execute(f"SELECT bank_ticker, period, kind, table_id, row_no FROM report_rows_not_printed WHERE table_id IN ({','.join('?' * len(names))})", names))
    printed, by_bank = collections.Counter(), collections.Counter()
    for (bank, period, kind, table), rows in have.items():
        group = groups[bank, period, kind]
        of_group[group, table] += 1
        of_bank[bank, kind, table] += 1
        printed.update((group, table, no) for no in rows)
        by_bank.update((bank, kind, table, no) for no in rows)
    usual = collections.defaultdict(set)
    for (group, table, no), n in printed.items():
        if n >= USUAL_ROW * of_group[group, table]:
            usual[group, table].add(no)
    lost, never = collections.defaultdict(list), collections.Counter()
    for (bank, period, kind, table), rows in sorted(have.items()):
        for no in sorted(usual[groups[bank, period, kind], table] - rows):
            if by_bank[bank, kind, table, no] < OWN_HABIT * of_bank[bank, kind, table]:
                never[bank, table, no] += 1
            elif (bank, period, kind, table, no) not in absent:
                lost[bank, period, kind].append([table, no])
    return lost, never


def _tables_lost(con: sqlite3.Connection, groups: dict[tuple, str]) -> tuple[dict, dict]:
    """Notes that this report should have and that were not read from it.

    A table that was never read leaves nothing behind: no figure, no doubt (the own funds of 173 reports were missed that way until the
    site's data was laid beside the dataset). It is looked for where the bank's own reports of the same quarter print it both before and
    after this one, or where nearly all reports of the group in the same quarter do. Returns the tables by report, and by bank those
    that none of its reports for that kind of quarter holds: a layout the reader does not know, or a note the bank does not have.
    """
    have = collections.defaultdict(set)
    for *key, table in con.execute("SELECT DISTINCT bank_ticker, period, kind, table_id FROM report_figures WHERE printed_value IS NOT NULL"):
        have[table].add(tuple(key))
    for *key, table in con.execute("SELECT bank_ticker, period, kind, table_id FROM report_tables_unread WHERE state = 'own columns'"):
        have[table].add(tuple(key))
    when = lambda period: "interim" if period[-1] in "13" else period[-2:]  # noqa: E731  some notes are due twice a year, some once
    peers, own = collections.defaultdict(list), collections.defaultdict(list)
    for bank, period, kind in sorted(groups):
        peers[groups[bank, period, kind], period].append((bank, period, kind))
        own[bank, kind, when(period)].append((bank, period, kind))
    lost, never = collections.defaultdict(list), collections.defaultdict(list)
    for table in sorted(have.keys() - {t for t, _ in STATEMENTS}):
        there = have[table]
        usual = {k for k, keys in peers.items() if len(keys) >= FEW_PEERS and sum(key in there for key in keys) >= USUAL_TABLE * len(keys)}
        for (bank, _, _), keys in own.items():
            with_it = [n for n, key in enumerate(keys) if key in there]
            for n, key in enumerate(keys):
                if key in there:
                    continue
                if with_it and with_it[0] < n < with_it[-1]:
                    lost[key].append(table)
                elif (groups[key], key[1]) in usual:
                    (lost[key] if with_it else never[bank, table]).append(table if with_it else key)
    return lost, never


def _state(f: dict) -> str:
    if f["missing"] or f["lost"] or f["tables"] < FEW_TABLES * f["usual_tables"] or f["doubtful"] >= MOST_DOUBTFUL * max(1, f["figures"]):
        return "check"
    if f["doubtful"] or f["unread_tables"] or f["lost_rows"]:
        return "doubts"
    return "hand" if f["by_eye"] else "clean"


def status(database: Path) -> dict:
    con = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    filings: dict[tuple, dict] = {}
    columns = "bank_ticker, period, kind, bank_group, source_file, tables_read, figures_as_printed, drawn_pages, figures_by_eye"
    for bank, period, kind, group, source, tables, other, drawn, by_eye in con.execute(f"SELECT {columns} FROM report_filings"):
        filings[bank, period, kind] = dict(
            bank=bank, period=period, kind=kind, group=group, source=source.split(":")[0], tables=tables, other_figures=other,
            drawn_pages=drawn, by_eye=by_eye, figures=0, proven=0, read=0, doubtful=0, missing=[], lost=[], lost_rows=[], doubts=[], unread_tables=[],
        )
    for *key, table, page in con.execute("SELECT bank_ticker, period, kind, table_id, source_page FROM report_tables_unread WHERE state = 'printed' ORDER BY 5, 4"):
        filings[tuple(key)]["unread_tables"].append([table, page])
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
    row_names = {(t, no): name for t, no, name in con.execute("SELECT table_id, row_no, label FROM report_rows")}
    groups = {key: f["group"] for key, f in filings.items()}
    lost, never = _rows_lost(con, groups, sorted({t for t, _ in STATEMENTS if t.startswith("stmt-")}))
    of_notes, never_in_notes = _rows_lost(con, groups, [*BY_LAW])
    for field, found in (("lost", lost), ("lost_rows", of_notes)):
        for key, rows in found.items():
            filings[key][field] = [[t, row_names[t, no]] for t, no in rows if (*key, t, no) not in ROW_NOT_PRINTED]
    own_layout = [dict(bank=b, table=t, row=row_names[t, no], reports=n) for (b, t, no), n in sorted({**never, **never_in_notes}.items())]
    # a table of the bank's own with the same row names: the note under another name, or another note
    similar = {tuple(key): page for *key, page in con.execute("SELECT bank_ticker, period, kind, table_id, source_page FROM report_tables_unread WHERE state = 'similar'")}
    none = {tuple(key) for key in con.execute("SELECT bank_ticker, period, kind, table_id FROM report_tables_unread WHERE state = 'none'")}
    notes_lost, notes_never = _tables_lost(con, groups)
    for key, f in filings.items():
        printed = {t for t, _ in f["unread_tables"]}
        f["lost_tables"] = [[t, similar.get((*key, t))] for t in notes_lost.get(key, ()) if t not in printed and (*key, t) not in none | TABLE_NOT_PRINTED]
    never_read = [
        dict(bank=b, table=t, reports=len(keys), first=min(p for _, p, _ in keys), last=max(p for _, p, _ in keys))
        for (b, t), all_keys in sorted(notes_never.items()) if (b, t) not in NOTE_NOT_PRINTED and (keys := [k for k in all_keys if (*k, t) not in none])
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
    named = {t for f in filings.values() for t, *_ in [*f["doubts"], *f["missing"], *f["lost"], *f["lost_rows"], *f["lost_tables"], *f["unread_tables"]]} | {x["table"] for x in never_read}
    return dict(
        schema=SCHEMA, built_at=f"{built.replace(' ', 'T')}Z" if built else None, reader_version=version,
        tables={t: tables[t] for t in sorted(named) if t in tables}, filings=every, statements=statements,
        own_layout=own_layout, never_read=never_read,
    )


def table_lists(database: Path, x: dict) -> dict[str, dict]:
    """Bank → its reports with every table read, printed or expected. `x` is what `status` returned.

    A report is a list of [table, state, first page, figures, figures proven, doubtful, by eye, rows not read]; a table
    that is not in the list is not in the report. `said`: the figures its text states, [item, value, year-end before, verdict, page]. `tables` names the layout of the bank's group and whatever else it holds.
    """
    con = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    reports = collections.defaultdict(list)
    short = collections.Counter((f["bank"], f["period"], f["kind"], t) for f in x["filings"] for t, _ in [*f.get("lost", ()), *f.get("lost_rows", ())])
    for *key, table, page, figures, proven, doubtful, by_eye in con.execute(
        "SELECT bank_ticker, period, kind, table_id, min(source_page), sum(printed_value <> 0), sum(printed_value <> 0 AND verdict = 'proven'),"
        " sum(printed_value <> 0 AND verdict = 'doubtful'), sum(evidence LIKE '%eye%') FROM report_figures GROUP BY 1, 2, 3, 4"
    ):
        rows = short[*key, table]
        state = "partial" if rows else "doubtful" if doubtful else "hand" if by_eye else "verified" if proven == figures else "read"
        reports[tuple(key)].append([table, state, page, figures, proven, doubtful, by_eye, rows])
    own = collections.Counter()
    for *key, table, n in con.execute(
        "SELECT bank_ticker, period, kind, table_id, sum(printed_value <> 0) FROM report_other_figures WHERE table_id IS NOT NULL GROUP BY 1, 2, 3, 4"
    ):
        own[*key, table] = n
    for *key, table, state, page in con.execute("SELECT bank_ticker, period, kind, table_id, state, source_page FROM report_tables_unread WHERE state <> 'similar'"):
        mine = state == "own columns"
        reports[tuple(key)].append([table, {"own columns": "own", "none": "none"}.get(state, "unread"), page, own[*key, table] if mine else 0, 0, 0, 0, 0])
    for f in x["filings"]:
        reports[f["bank"], f["period"], f["kind"]] += [[t, "expected", page, 0, 0, 0, 0, 0] for t, page in f.get("lost_tables", ())]
    said = collections.defaultdict(list)
    for *key, item, value, before, verdict, page in con.execute(
        "SELECT bank_ticker, period, kind, item, value, year_end_before, verdict, source_page FROM report_sentence_figures"
    ):
        said[tuple(key)].append([item, value, before, verdict, page])
    place = dict(con.execute("SELECT table_id, position FROM report_tables"))
    layout = {  # the copy for the prior period right after its table, and named so
        t: [f"{name} (önceki dönem)" if of else name, section, place[of] + 0.5 if of else no]
        for t, name, section, no, of in con.execute("SELECT table_id, table_name, section, position, prior_of FROM report_tables")
    }
    con.close()
    of_group = collections.defaultdict(collections.Counter)  # a table that half of a group's reports hold is one of its layout
    sizes: collections.Counter = collections.Counter()
    groups = {(f["bank"], f["period"], f["kind"]): f["group"] for f in x["filings"] if f["state"] != "unread"}
    for key, tables in reports.items():
        sizes[groups.get(key)] += 1
        of_group[groups.get(key)].update(t[0] for t in tables)
    out: dict[str, dict] = {}
    for (bank, period, kind), tables in sorted(reports.items()):
        mine = out.setdefault(bank, dict(schema="report-tables-1", bank=bank, built_at=x["built_at"], tables={}, reports={}, said={}))
        group = groups.get((bank, period, kind))
        usual = {t for t, n in of_group[group].items() if n >= 0.5 * sizes[group]}
        mine["tables"] |= {t: layout[t] for t in {*usual, *(t[0] for t in tables)} if t in layout}
        mine["reports"][f"{period} {kind}"] = sorted(tables, key=lambda t: layout[t[0]][2])
        if (bank, period, kind) in said:
            mine["said"][f"{period} {kind}"] = said[bank, period, kind]
    return out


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
            if f["lost"]:
                lines.append(f"row not read: {f['bank']} {f['period']} {f['kind']}: {'; '.join(f'{t} {name}' for t, name in f['lost'])}")
    short = [(f, rows) for f in x["filings"] if (rows := f.get("lost_rows"))]
    if short:
        lines.append(f"rows of notes set by law not read: {sum(len(rows) for _, rows in short)} in {len(short)} reports")
    for f, rows in short:
        by_table = collections.defaultdict(list)
        for t, name in rows:
            by_table[t].append(name[:50])
        lines += [f"row of a note not read: {f['bank']} {f['period']} {f['kind']} {t} {len(n)}: {'; '.join(n[:6])}" for t, n in by_table.items()]
    lines += [f"row never read: {x['bank']} {x['table']} {x['row']}, {x['reports']} reports" for x in x.get("own_layout", ())]
    for field, says in (("unread_tables", "printed and not read"), ("lost_tables", "expected and not found")):
        gone = collections.defaultdict(list)
        for f in x["filings"]:
            for t, page in f.get(field, ()):
                gone[t, f["bank"]].append(f"{f['period']} {f['kind'][0]}{f' p.{page}' if page else ''}")
        total = collections.Counter()
        for (t, _), w in gone.items():
            total[t] += len(w)
        lines += [f"notes {says}: {sum(total.values())} in {sum(bool(f.get(field)) for f in x['filings'])} reports"]
        lines += [
            f"note {says}: {t} {x['tables'].get(t, '')[:60]} ({total[t]}): {bank} {len(w)}: {', '.join(w)}"
            for (t, bank), w in sorted(gone.items(), key=lambda i: (-total[i[0][0]], i[0]))
        ]
    lines += [f"note never read: {v['bank']} {v['table']} {x['tables'].get(v['table'], '')[:60]}, {v['reports']} reports {v['first']} to {v['last']}" for v in x.get("never_read", ())]
    where = collections.defaultdict(list)
    for f in x.get("statements", ()):
        where[f["bank"], f["table"]].append(f"{f['period']} {f['kind'][0]} {f['doubtful']} p.{f['page']}")
    return lines + [f"main statement in doubt: {bank} {table}: {'; '.join(w)}" for (bank, table), w in sorted(where.items())]
