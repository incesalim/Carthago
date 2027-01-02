# Carthago

Analytics for the Turkish banking sector, live at **[carthago.app](https://carthago.app)**.

It collects official data, checks it and shows it as charts and tables: the
BDDK's monthly and weekly bulletins, the central bank's (TCMB) macro and rate
series, TBB and TKBB digital banking statistics, and the quarterly audit reports
of each bank, read from the published PDFs.

The BDDK bulletin series are also available through a free, read-only
[public API](docs/API_MANUAL.md).

## How it works

Python jobs on GitHub Actions collect the data, Cloudflare D1 and R2 store it,
and a Next.js site on Cloudflare Workers shows it.

| Folder | Contents |
|---|---|
| `src/`, `scripts/` | Data collection and PDF extraction (Python) |
| `web/` | The website (Next.js) |
| `mobile/` | The mobile app (Expo) |
| `docs/` | Documentation, starting at [docs/README.md](docs/README.md) |

## Run the site locally

```bash
cd web
npm install
npm run dev    # http://localhost:3000
```

The local database starts empty; [web/README.md](web/README.md) explains how to
fill it. To run the data jobs, see [docs/OPERATIONS.md](docs/OPERATIONS.md).

## License

The code is under [AGPL-3.0](LICENSE), © 2026 Salim İnce. For a commercial
licence, write to <incesalim10@gmail.com>.

The licence does not cover the data. It belongs to its publishers (BDDK, TCMB,
TBB, TKBB, KAP, TEFAS and others), and their terms apply to any reuse, including
through the API.
