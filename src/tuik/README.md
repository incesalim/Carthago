# `src/tuik/` — TÜİK detail series

TÜİK veriportali data for detail series EVDS does not publish (GDP expenditure,
PPI MIG), stored under `TUIK.*` codes.

- `client.py` — cookie-session `.xls` download; `parser.py` — tidy rows.

- `sdmx.py` — client for TÜİK's official keyed SDMX service. Only
  `scripts/probe_tuik_sdmx.py` uses it so far; the refresh reads the `.xls` files.

**Entry point:** `scripts/update_tuik.py` (via `scripts/refresh.py`).

**Writes:** `evds_series` (as `TUIK.*`).
Revised years arrive as `2026(r)` in the year cell; `parser._year` reads them
(a bare `int()` used to drop the whole year).
