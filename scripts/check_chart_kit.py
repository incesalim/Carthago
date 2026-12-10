#!/usr/bin/env python3
"""Guard: charts are drawn by the shared kit, not re-invented per page.

The 2026-12-10 site review found the same figure drawn by four different chart
components with four styles of axis, tooltip and caption, and curves smoothed
with `type="monotone"`, which draws values between observations that were never
published. The redesign moves charts onto one kit (`web/app/components/`, led
by `SectorTrend`, and `web/app/lib/metric-registry.ts` for captions). This
gate stops the drift from coming back while the migration runs.

WHAT IT CHECKS

  1. `recharts` is imported only under `web/app/components/`, plus the
     route-local files in ROUTE_CHARTS below that predate the kit. A new
     route-local chart fails: add a variant to the kit instead. The list is a
     ratchet: when a file stops importing recharts it must leave the list, so
     it cannot quietly start again.
  2. No line or area is smoothed: `type="monotone"` (or any other curve type
     but "linear"/"step*") outside `web/app/lab/`.

`web/app/lab/` is the design lab and exempt. Stdlib only, no network.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "web" / "app"
KIT = APP / "components"
LAB = APP / "lab"

# Route-local recharts files that predate the kit (2026-12-10). Shrink only.
ROUTE_CHARTS = {
    "web/app/asset-quality/FormationBars.tsx",
    "web/app/capital/StepWaterfall.tsx",
    "web/app/profitability/EngineBars.tsx",
    "web/app/profitability/NimComponentsChart.tsx",
    "web/app/profitability/ProfitBridge.tsx",
}

RECHARTS = re.compile(r"""from\s+["']recharts["']""")
CURVE = re.compile(r"""\btype=["'](monotone\w*|natural|basis\w*|cardinal|catmullRom|bump\w*)["']""")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def main() -> int:
    errors: list[str] = []
    importing: set[str] = set()
    for path in sorted(APP.rglob("*.tsx")):
        if LAB in path.parents:
            continue
        text = path.read_text(encoding="utf-8")
        name = rel(path)
        if RECHARTS.search(text) and KIT not in path.parents:
            importing.add(name)
            if name not in ROUTE_CHARTS:
                errors.append(f"{name}: imports recharts outside web/app/components/ — use or extend the chart kit")
        for n, line in enumerate(text.splitlines(), 1):
            m = CURVE.search(line)
            if m:
                errors.append(f"{name}:{n}: smoothed curve type=\"{m.group(1)}\" — use type=\"linear\"")
    for stale in sorted(ROUTE_CHARTS - importing):
        errors.append(f"{stale}: no longer imports recharts (or is gone) — remove it from ROUTE_CHARTS")

    if errors:
        print("chart kit: FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"chart kit OK ({len(importing)} route-local recharts files, all grandfathered; no smoothed curves)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
