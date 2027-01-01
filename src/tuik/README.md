# `src/tuik/` — TÜİK detail series

TÜİK veriportali data for detail series EVDS does not publish (GDP expenditure,
PPI MIG), stored under `TUIK.*` codes.

- `client.py` — cookie-session `.xls` download; `parser.py` — tidy rows.

- `sdmx.py` — client for TÜİK's official keyed SDMX service.
- `official.py` — the 38 series read from that service under their EVDS codes,
  the rule that weighs TÜİK, EVDS and the stored rows, and the CPI contributions.

**Entry points** (via `scripts/refresh.py`): `scripts/update_tuik.py` for the
`.xls` tables, `scripts/update_tuik_series.py` for the service.

**Writes:** `evds_series` (`TUIK.*`, and the `TP.*` codes in `official.CODES`,
which `evds_scraper` therefore skips).
Revised years arrive as `2026(r)` in the year cell; `parser._year` reads them
(a bare `int()` used to drop the whole year).
