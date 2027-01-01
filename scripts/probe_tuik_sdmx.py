#!/usr/bin/env python3
"""Read TÜİK's keyed SDMX service and print what it holds. Writes no database.

Run by `probe-tuik-sdmx.yml` (manual), because neither host answers from the
cloud sessions and the key lives only in the repository's Actions secrets.
Everything printed is public statistics or their descriptions; the key and the
access token never are.

    python scripts/probe_tuik_sdmx.py                       # the catalogue
    python scripts/probe_tuik_sdmx.py --flows DF_A,DF_B:M..1 --start 2025-01
    python scripts/probe_tuik_sdmx.py --evds TP.X,TP.Y --start 2025-01

Lines are tab-separated and start with a tag (FLOW, DIM, SERIES, EVDS, …) so a
saved log can be read back.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.tuik.sdmx import Flow, SdmxError, TuikSdmx  # noqa: E402

# Columns of SDMX-CSV that are not part of the series key.
NOT_KEY = {"DATAFLOW", "STRUCTURE", "STRUCTURE_ID", "STRUCTURE_NAME", "ACTION",
           "TIME_PERIOD", "OBS_VALUE"}


def out(*cells) -> None:
    print("\t".join(" ".join(str(c).split()) for c in cells), flush=True)


def items(raw: str) -> list[str]:
    return [x.strip() for x in raw.split(",") if x.strip() and x.strip().upper() != "NONE"]


def show_catalogue(flows: list[Flow]) -> None:
    out("COUNT", len(flows))
    for f in sorted(flows, key=lambda f: f.id):
        out("FLOW", f.id, f.version, f.dsd_id, f.dsd_version, f.name_tr, f.name_en)


def show_flow(api: TuikSdmx, flow: Flow, key: str, start: str | None, max_series: int) -> None:
    out("==", flow.id, flow.version, flow.name_tr)
    st = api.structure(flow)
    out("KEY", flow.id, ".".join(st.dimensions))
    t0 = time.monotonic()
    rows = api.data(flow, key, start)
    took = time.monotonic() - t0
    if not rows:
        out("EMPTY", flow.id, key, start)
        return
    dims = [d for d in st.dimensions if d in rows[0]]
    extra = [c for c in rows[0] if c not in NOT_KEY and c not in dims]
    periods = sorted({r["TIME_PERIOD"] for r in rows})
    series: dict[tuple, dict[str, str]] = defaultdict(dict)
    clash = 0
    for r in rows:
        k = tuple(r[d] for d in dims)
        clash += r["TIME_PERIOD"] in series[k]
        series[k][r["TIME_PERIOD"]] = r["OBS_VALUE"]
    out("DATA", flow.id, f"{len(rows)} rows", f"{len(series)} series",
        f"{periods[0]}..{periods[-1]}", f"{took:.1f}s", f"duplicates {clash}",
        "attributes " + ",".join(extra))
    for d in dims:
        seen = sorted({r[d] for r in rows})
        names = st.codelists.get(d, {})
        out("DIM", flow.id, d, len(seen), " | ".join(f"{c}={names.get(c, '')}" for c in seen[:300]))
    for k in sorted(series)[:max_series]:
        obs = series[k]
        out("SERIES", flow.id, ".".join(k), " ".join(f"{p}={obs[p]}" for p in sorted(obs)))
    if len(series) > max_series:
        out("CUT", flow.id, f"{len(series) - max_series} more series not printed")


def show_evds(codes: list[str], start: str) -> list[str]:
    from src.scrapers import evds_client as evds

    failed = []
    first = start if len(start) == 10 else f"{start[:4]}-{start[5:7] or '01'}-01"
    for code in codes:
        try:
            df = evds.fetch_series(code, first, time.strftime("%Y-%m-%d"), cache=False)
        except (requests.RequestException, RuntimeError, ValueError) as e:
            # The URL holds only the code; EVDS takes its key in a header.
            out("EVDS-FAIL", code, type(e).__name__, str(e)[:120])
            failed.append(code)
            continue
        df = df.dropna(subset=["value"])
        out("EVDS", code, " ".join(f"{d:%Y-%m}={v!r}" for d, v in zip(df["date"], df["value"].tolist())))
        time.sleep(0.15)
    return failed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flows", default="", help="dataflow ids, each optionally ID:series.key; the catalogue when empty")
    ap.add_argument("--evds", default="", help="EVDS codes to print beside them")
    ap.add_argument("--start", default="", help="first period, e.g. 2025-01")
    ap.add_argument("--max-series", type=int, default=400)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    start = args.start.strip()
    wanted, codes = items(args.flows), items(args.evds)
    failed: list[str] = []
    if codes:
        failed += show_evds(codes, start or "2025-01")
        if not wanted:
            return 1 if failed else 0

    key = os.environ.get("TUIK_API_KEY", "")
    if not key.strip():
        print("TUIK_API_KEY is empty: the secret is missing or has another name", file=sys.stderr)
        return 2
    api = TuikSdmx(key)
    try:
        api.login()
    except requests.RequestException as e:
        # Some hosted runners cannot reach any .gov.tr address; another run usually can.
        print(f"TÜİK's sign-in host did not answer: {type(e).__name__}", file=sys.stderr)
        return 3
    except SdmxError as e:
        print(f"TÜİK refused the key: {e}", file=sys.stderr)
        return 4
    out("TOKEN", "ok", f"valid {api.token_ttl}s")

    flows = api.flows()
    if not wanted:
        show_catalogue(flows)
        return 0
    by_id = {f.id: f for f in flows}
    for item in wanted:
        fid, _, key_part = item.partition(":")
        if fid not in by_id:
            out("MISSING", fid)
            failed.append(fid)
            continue
        try:
            show_flow(api, by_id[fid], key_part, start or None, args.max_series)
        except (SdmxError, requests.RequestException) as e:
            out("FAIL", item, str(e) if isinstance(e, SdmxError) else type(e).__name__)
            failed.append(item)
    if failed:
        print(f"not read: {', '.join(failed)}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
