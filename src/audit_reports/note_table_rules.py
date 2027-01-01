"""Learn the identities inside and between footnote tables from the reports themselves.

Nobody can write by hand which rows of 157 tables add up to which. The filings
say it: if row 7 equals rows 8 to 10 in 30 banks and in no bank fails to, that
is an identity, and a report that breaks it is worth a look. The result
(`note_table_rules.json`) holds row and column numbers only, never a figure,
and is reviewed like code. Learn on one period, test on another.

  down    a row is the sum of other rows, in every column
  across  a column is the sum or difference of others, or 8 percent of one
  links   the same figure is printed in two tables
"""

from __future__ import annotations

import collections
import json
from pathlib import Path

from src.audit_reports.note_table_headers import low
from src.audit_reports.note_table_validator import identities, linked, near

RULES = Path(__file__).with_name("note_table_rules.json")
MIN_BANKS = 4  # an identity must be seen in this many banks
MIN_SHARE = 0.9  # and hold in this share of the places where it can be tested
KEEP, STRICT = 0.8, 0.97  # `prove`: kept from this share on; allowed to accuse a figure from that one


def load_rules(path: Path = RULES) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _columns_of(filings: list[dict], i: int):
    """(bank, column, {row: figure}) for every column of table i that has figures."""
    for f in filings:
        by_column = collections.defaultdict(dict)
        for (no, c), v in f["results"][i]["cells"].items():
            by_column[c][no] = v
        for c, rows in by_column.items():
            if sum(bool(v) for v in rows.values()) >= 2:
                yield f["bank"], c, rows


def _holds(samples: list, total: int, parts: list[int], signs: list[int]) -> tuple[int, int, int]:
    """(banks where it holds, places where it holds, places where it can be tested)."""
    banks, ok, n = set(), 0, 0
    for bank, _, rows in samples:
        if total not in rows:
            continue
        values = [s * (rows.get(p) or 0.0) for p, s in zip(parts, signs)]
        used = sum(bool(v) for v in values)
        if used < 1 or not rows[total] and used < 2:
            continue
        n += 1
        if near(sum(values), rows[total], used):
            ok += 1
            if used >= 2:  # one part equal to its total proves little
                banks.add(bank)
    return len(banks), ok, n


def _good(score: tuple[int, int, int]) -> bool:
    return score[0] >= MIN_BANKS and score[1] >= MIN_SHARE * score[2]


def learn_down(B: dict, samples: list) -> list[dict]:
    """Parents above their children first (the usual layout), then totals below, then sums of totals."""
    nos = [no for no, _ in B["rows"]]
    names = {no: low(label) for no, label in B["rows"]}
    sign = {no: -1 if "(-)" in names[no] else 1 for no in nos}
    rules: dict[int, dict] = {}
    children: dict[int, int] = {}  # row -> index of the last row under it

    def attempt(total, parts):
        if len(parts) < 2 or total in rules:
            return False
        for signs in ([1] * len(parts), [sign[p] for p in parts]):
            score = _holds(samples, total, parts, signs)
            if _good(score):
                rules[total] = dict(total=total, parts=parts, seen=score[0])
                if -1 in signs:
                    rules[total]["signs"] = signs
                return True
        return False

    def top_level(a: int, b: int) -> list[int]:
        """Rows a..b without those that stand under another row of the range."""
        out, k = [], a
        while k <= b:
            out.append(nos[k])
            k = max(k, min(children.get(nos[k], k), b)) + 1
        return out

    for k in range(len(nos) - 2, -1, -1):
        best = None
        for e in range(k + 2, min(len(nos), k + 26)):
            parts = top_level(k + 1, e)
            if len(parts) >= 2 and not (best and parts == best[1]):
                score = max(_holds(samples, nos[k], parts, s) for s in ([1] * len(parts), [sign[p] for p in parts]))
                if _good(score) and (best is None or score > best[0]):
                    best = (score, parts, e)
        if best and attempt(nos[k], best[1]):
            children[nos[k]] = best[2]
    for k in range(2, len(nos)):  # totals that stand below their parts
        if nos[k] in rules:
            continue
        best = None
        for a in range(k - 2, -1, -1):
            for parts in (top_level(a, k - 1), [p for p in top_level(a, k - 1) if p in rules]):
                if len(parts) < 2:
                    continue
                score = max(_holds(samples, nos[k], parts, s) for s in ([1] * len(parts), [sign[p] for p in parts]))
                if _good(score) and (best is None or score > best[0]):
                    best = (score, parts)
        if best:
            attempt(nos[k], best[1])
    return [rules[no] for no in nos if no in rules]


def learn_across(B: dict, filings: list[dict], i: int) -> list[dict]:
    samples = []
    for f in filings:
        by_row = collections.defaultdict(dict)
        for (no, c), v in f["results"][i]["cells"].items():
            by_row[no][c] = v
        samples += [(f["bank"], no, row) for no, row in by_row.items() if len(row) >= 2]
    rules = []
    period = {c: B["at"][c]["period"] for c in B["cols"]}
    for total in B["cols"]:
        others = [c for c in B["cols"] if c != total and period[c] == period[total]]
        tries = [(others, [1] * len(others))] if len(others) >= 2 else []
        tries += [((a, b), (1, s)) for a in others for b in others if a != b for s in (1, -1) if s < 0 or a < b]
        at = B["cols"].index(total)
        before = [c for c in others if B["cols"].index(c) < at]
        tries += [(before[k:], [1] * len(before[k:])) for k in range(max(0, len(before) - 2))]
        best = None
        for parts, signs in tries:
            score = _holds(samples, total, list(parts), list(signs))
            if _good(score) and (best is None or score > best[0]):
                best = (score, list(parts), list(signs))
        if best:
            rule = dict(total=total, parts=best[1], seen=best[0][0])
            rules.append(rule | (dict(signs=best[2]) if -1 in best[2] else {}))
            continue
        for a in others:  # minimum capital is 8 percent of the risk-weighted amount
            banks, ok, n = set(), 0, 0
            for bank, _, row in samples:
                if row.get(a) and row.get(total) is not None and row[a] >= 1000:
                    n += 1
                    if near(0.08 * row[a], row[total]):
                        ok += 1
                        banks.add(bank)
            if len(banks) >= MIN_BANKS and ok >= MIN_SHARE * n:
                rules.append(dict(total=total, parts=[a], times=0.08, seen=len(banks)))
                break
    return rules


def learn_links(T: list[dict], filings: list[dict], smallest: float = 1000.0) -> list[list]:
    """Pairs of fields in different tables that print the same figure in nearly every bank."""
    together: collections.Counter = collections.Counter()
    where: list[dict] = []
    for f in filings:
        fields, by_value = {}, collections.defaultdict(list)
        for i, r in f["results"].items():
            for (no, c), v in r["cells"].items():
                if abs(v) >= smallest:
                    fields[i, no, c] = abs(v)
                    by_value[abs(v)].append((i, no, c))
        where.append(fields)
        for same in by_value.values():
            if 2 <= len(same) <= 24:
                together.update((a, b) for a in same for b in same if a[0] < b[0])
    partners: dict = collections.defaultdict(list)
    for (a, b), n in together.items():
        if n < MIN_BANKS:
            continue
        both = [(fields[a], fields[b]) for fields in where if a in fields and b in fields]
        ok = sum(near(x, y) for x, y in both)
        if ok >= MIN_SHARE * len(both):
            partners[a].append((ok, b))
            partners[b].append((ok, a))
    keep = set()
    for a, found in partners.items():
        for _, b in sorted(found, key=lambda z: (-z[0], z[1]))[:3]:
            keep.add((min(a, b), max(a, b)))
    return [[[T[i]["id"], no, c], [T[j]["id"], m, d]] for (i, no, c), (j, m, d) in sorted(keep)]


def learn(T: list[dict], filings: list[dict]) -> dict:
    """filings: dicts with `bank` and `results` (as from `read_tables`), one report per bank."""
    rules: dict = {}
    for i, B in enumerate(T):
        down = learn_down(B, list(_columns_of(filings, i)))
        across = learn_across(B, filings, i)
        if down or across:
            rules[B["id"]] = dict(down=down, across=across)
    rules["links"] = learn_links(T, filings)
    return rules


def joined(new: dict, known: dict, T: list[dict]) -> dict:
    """Freshly learned rules and the ones known before, for `prove` to test: a rule goes only when reports deny it.

    Learning takes the best split it finds, and one unusual report can hide a sum that every other report keeps.
    """
    tables = {B["id"]: ({no for no, _ in B["rows"]}, set(B["cols"])) for B in T}
    out: dict = {}
    for name in [k for k in {**new, **known} if k != "links" and k in tables]:
        out[name] = {}
        for kind, valid in (("down", tables[name][0]), ("across", tables[name][1])):
            mine = list(new.get(name, {}).get(kind, ()))
            seen = {(r["total"], tuple(sorted(r["parts"]))) for r in mine}
            old = [{k: v for k, v in r.items() if k != "soft"} for r in known.get(name, {}).get(kind, ())]
            out[name][kind] = mine + [
                r for r in old if (r["total"], tuple(sorted(r["parts"]))) not in seen and {r["total"], *r["parts"]} <= valid
            ]
    links = [link[:2] for link in new["links"]]
    out["links"] = links + [
        link[:2] for link in known.get("links", ())
        if link[:2] not in links and all(t in tables and no in tables[t][0] and c in tables[t][1] for t, no, c in link[:2])
    ]
    return out


def prove(rules: dict, T: list[dict], reports: list[dict[int, dict]]) -> dict:
    """Test learned rules on reports they were not learned from: drop the weak, mark the shaky `soft`.

    `reports` holds the results of `read_tables` for other periods and for consolidated reports.
    """
    index = {B["id"]: i for i, B in enumerate(T)}

    def share(ok: list[bool]) -> float:
        return sum(ok) / len(ok) if ok else 1.0

    out: dict = {}
    for name, mine in rules.items():
        if name == "links":
            continue
        kept: dict = {"down": [], "across": []}
        for kind, rule in ((k, r) for k in kept for r in mine[k]):
            alone = {name: {kind: [rule]}}
            tests = [holds for r in reports for _, holds, _ in identities(alone, T[index[name]], r[index[name]]["cells"])]
            if share(tests) >= KEEP:
                kept[kind].append(rule | ({"soft": True} if share(tests) < STRICT else {}))
        out[name] = kept
    out["links"] = []
    for link in rules["links"]:
        tests = [holds for r in reports for holds, _, _ in linked({"links": [link]}, index, r)]
        if share(tests) >= KEEP:
            out["links"].append(link if share(tests) >= STRICT else [*link, "soft"])
    return out
