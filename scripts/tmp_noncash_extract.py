"""One-off: the non-cash loan part of the report dataset, and the report pages that speak of it."""
import gzip, json, re, shutil, sqlite3, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.audit_reports import r2_storage as r2  # noqa: E402

OUT = Path("data/x"); OUT.mkdir(parents=True, exist_ok=True)
WORDS = re.compile(r"tazmin ed|nakde d[öo]n[üu][sş]|gayri ?-?nakd|teminat mektu|akreditif|non-?cash|letters? of (?:guarantee|credit)|indemnif", re.I)


def tables():
    r2.download_to("state/report-tables/bank_report_tables.db.gz", "data/t.db.gz")
    with gzip.open("data/t.db.gz") as s, open("data/t.db", "wb") as d:
        shutil.copyfileobj(s, d)
    c = sqlite3.connect("data/t.db")
    c.execute(f"ATTACH '{OUT / 'noncash.db'}' AS o")
    for t in ("report_tables", "report_columns", "report_rows", "report_filings", "report_filings_unread"):
        c.execute(f"CREATE TABLE o.{t} AS SELECT * FROM main.{t}")
    whole = ["form-69", "form-70", "form-71", "form-71-onceki", "ek-278", "ek-508", "form-31", "form-85", "form-85-onceki", "form-86", "form-24", "form-24-onceki",
             "form-07", "ek-14", "form-22", "ek-554", "ek-554-onceki", "form-33", "form-40", "form-04", "ek-49", "ek-49-onceki", "ek-38", "form-03", "form-82", "stmt-income"]
    marks = ",".join("?" * len(whole))
    c.execute(f"""CREATE TABLE o.report_figures AS SELECT bank_ticker,period,kind,table_id,row_no,column_no,period_type,printed_value,amount_tl_thousand,verdict,source_page FROM main.report_figures
      WHERE kind='unconsolidated' AND (table_id IN ({marks}) OR table_id LIKE 'stmt-%' AND table_id NOT LIKE 'stmt-equity%' AND table_id NOT IN ('stmt-cash')
        OR (table_id='form-00' AND row_no < 43) OR (table_id='form-19' AND row_no IN (487,488,489,498,499,500)) OR (table_id='form-10' AND row_no IN (278,287)))""", whole)
    c.execute("""CREATE TABLE o.report_other_figures AS SELECT * FROM main.report_other_figures WHERE kind='unconsolidated' AND (
        subject LIKE '%akdi%' OR heading LIKE '%nakdi%' OR heading LIKE '%non-cash%' OR row_label LIKE '%nakdi%' OR row_label LIKE '%mektu%' OR row_label LIKE '%azmin ed%' OR row_label LIKE '%akreditif%' OR subject LIKE '%karşılık%' OR subject LIKE '%mektu%')""")
    c.commit()
    for t in ("report_figures", "report_other_figures"):
        print(t, c.execute(f"SELECT count(*), min(period), max(period), count(distinct bank_ticker) FROM o.{t}").fetchone())


def words(job):
    import fitz
    ticker, period, kind, key = job
    f = Path("data/pdf") / f"{ticker}_{period}.pdf"
    out = []
    try:
        r2.download_to(key, f)
        raw = f.read_bytes()
        with fitz.open(stream=raw[raw.find(b"%PDF"):] if b"%PDF" in raw[:2000] else raw, filetype="pdf") as d:
            for i, page in enumerate(d, 1):
                text = page.get_text()
                if WORDS.search(text):
                    out.append({"bank": ticker, "period": period, "page": i, "text": text})
    except Exception as e:  # noqa: BLE001
        out.append({"bank": ticker, "period": period, "page": 0, "text": f"ERROR {type(e).__name__}: {e}"})
    f.unlink(missing_ok=True)
    return out


if __name__ == "__main__":
    if sys.argv[1] == "tables":
        tables()
    else:
        jobs = sorted(j for j in r2.list_audit_pdfs() if j[2] == "unconsolidated" and j[1] in ("2026Q3", "2026Q2", "2025Q4", "2024Q4", "2023Q4"))[int(sys.argv[1])::6]
        Path("data/pdf").mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(4, max_tasks_per_child=20) as pool, open(OUT / f"pages-{sys.argv[1]}.jsonl", "w") as w:
            for rows in pool.map(words, jobs):
                for r in rows:
                    w.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(len(jobs), "reports")
