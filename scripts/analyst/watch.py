#!/usr/bin/env python
"""The analyst's checklist on every bank that filed a quarter: what is wrong, how grave, and whom it concerns. No model.

    python scripts/analyst/watch.py --base data/analyst_base.db --period 2026Q3 --out data/research
    python scripts/analyst/watch.py --base data/analyst_base.db --period 2026Q3 --trial

Reads the base of build_base.py, writes watch_<period>.json and .md. The log may
be public, so it gets counts only. See docs/ANALYST_WATCH.md.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analyst.base.read import ordinal  # noqa: E402
from src.analyst.watch.alarms import Scale, alarms, sector  # noqa: E402
from src.analyst.watch.market import load, table  # noqa: E402
from src.analyst.watch.questions import BY_KEY, CANNOT_SEE, READERS  # noqa: E402
from src.analyst.watch.trial import halves, lasting, warnings  # noqa: E402

GRAVE = {1: "Hemen bakılmalı", 2: "Ciddi", 3: "İzlenmeli"}


def render(period: str, found: dict[str, list[dict]], shared: list[dict]) -> str:
    out = [f"# Kontrol listesi, {period}", "", "## Bankaların çoğunda ortak olanlar", ""] + [f"- {x['text']}" for x in shared]
    for bank, items in found.items():
        out += ["", f"## {bank}", ""] + ([] if items else ["Listedeki sorularda öne çıkan bir şey yok."])
        for weight, name in GRAVE.items():
            if rows := [a for a in items if a["weight"] == weight]:
                out += [f"**{name}**", ""] + [f"- {BY_KEY[a['question']].area}: {a['text']} _({', '.join(READERS[r] for r in a['readers'])})_" for a in rows] + [""]
    return "\n".join(out + ["", "## Raporlardan göremediklerimiz", ""] + [f"- **{k}**: {v}" for k, v in CANNOT_SEE.items()]) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--period", required=True)
    ap.add_argument("--kind", choices=["unconsolidated", "consolidated"], default="unconsolidated")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--trial", action="store_true", help="replay the alarms on past quarters, on banks that had no part in the scale")
    args = ap.parse_args()
    if not args.base.exists():
        raise SystemExit(f"{args.base} is not there")
    series, n = load(sqlite3.connect(args.base), args.kind), ordinal(args.period)
    banks = sorted({b for s in ("roe", "cet1_ratio", "npl_ratio") for b, at in series[s].items() if n in at})
    if not banks:
        raise SystemExit(f"no bank has a figure for {args.period}")
    scale = Scale(series)
    found = {b: [asdict(a) for a in alarms(series, b, n, scale)] for b in banks}
    shared = [asdict(x) for x in sector(series, n)]
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        shares = {k: [{"bank": b, "share": round(v, 3), "change": round(d, 3)} for b, v, d in rows] for k, rows in table(series, n).items()}
        (args.out / f"watch_{args.period}.json").write_text(json.dumps({"period": args.period, "banks": found, "sector": shared, "shares": shares}, ensure_ascii=False, indent=1), encoding="utf-8")
        (args.out / f"watch_{args.period}.md").write_text(render(args.period, found, shared), encoding="utf-8")
    weights = Counter(a["weight"] for items in found.values() for a in items)
    print(f"{len(banks)} banks: {weights[1]} to look at now, {weights[2]} serious, {weights[3]} to watch; {sum(not v for v in found.values())} banks with none; {len(shared)} moves most banks share")
    if args.trial:
        first = min(m for s in series["roe"].values() for m in s)
        a, b = halves(series["roe"])
        for name, side, other in (("first half, scale from the second", a, b), ("second half, scale from the first", b, a)):
            print(name)
            for rule, (seen, kept) in lasting(series, side, range(first + 6, n - 1), Scale(series, other)).items():
                print(f"  {rule}: {kept} of {seen} still there after two quarters ({kept / max(seen, 1):.0%})")
            for t in warnings(series, side, range(first + 4, n - 3)):
                print("  " + t.line())


if __name__ == "__main__":
    main()
