#!/usr/bin/env python3
"""Read the tables a filing prints as photographs, and keep them in `pictured_tables.json`.

    python scripts/graduations/read_pictured_tables.py read  DIR  FIBA_2026Q3_u.pdf ...   # needs Tesseract (eng, tur)
    python scripts/graduations/read_pictured_tables.py sheet DIR                          # the figures in doubt, as pictures to look at
    python scripts/graduations/read_pictured_tables.py keep  DIR  answers.json            # {"FIBA_2026Q3_u 76 0 12 3": "4.156.683", ...}

`read` writes one file per page into DIR, `sheet` a page of numbered cuts
beside their readings, and `keep` puts the pages of DIR into the kept file, each answer in its place
(an empty one takes the word out). Nothing is written anywhere else.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.audit_reports import pictured_tables as P  # noqa: E402
from src.audit_reports.drawn_tables import is_drawn, typed_tables  # noqa: E402

CUTS = 90  # on one sheet


def read(out: Path, pdfs: list[Path], share: str) -> None:
    import fitz  # PyMuPDF

    fitz.TOOLS.mupdf_display_errors(False)
    part, parts = map(int, share.split("/"))
    todo = []
    for pdf in pdfs:
        typed = typed_tables(pdf.stem)
        with fitz.open(pdf) as doc:
            todo += [(pdf, page.number) for page in doc if page.number + 1 not in typed and P.pictures(page) and not is_drawn(page)]
    for pdf, number in todo[part::parts]:
        file = out / f"{pdf.stem} {number + 1}.json"
        if file.exists():
            continue
        with fitz.open(pdf) as doc:
            page = doc[number]
            tables = [{"page": number + 1, **P.as_kept(p, *P.read_picture(page, p["box"]))} for p in P.pictures(page)]
        file.write_text(json.dumps({"pdf": str(pdf.resolve()), "tables": tables}, ensure_ascii=False), encoding="utf-8")
        print(f"{file.stem}: {len(tables)} pictures, {sum(len(P.unsettled(t)) for t in tables)} figures in doubt", flush=True)


def _pages(out: Path) -> list[tuple[str, dict]]:
    found = [(f.stem, json.loads(f.read_text(encoding="utf-8"))) for f in out.glob("* *.json")]
    return sorted(found, key=lambda x: (x[0].split()[0], int(x[0].split()[1])))


def doubts(out: Path) -> list[tuple[str, str, int, list, str]]:
    """Name of the place, PDF, page, frame and reading of every figure to look at: all of a blurred picture, and those in doubt."""
    places = []
    for name, x in _pages(out):
        for n, t in enumerate(x["tables"]):
            if not P.is_table(t):
                continue
            blurred = P.is_blurred(t)
            for line, (foot, *words) in enumerate(t["lines"]):
                for k, (x0, x1, text, *readings) in enumerate(words):
                    if text is None or (blurred and P.figure(text)):
                        box = [x0, foot - 1.1 * t["high"], x1, foot + 0.3 * t["high"]]
                        said = text or max(set(readings[0]), key=readings[0].count)
                        places.append((f"{name} {n} {line} {k}", x["pdf"], t["page"], box, said))
    return places


def sheet(out: Path) -> None:
    import fitz  # PyMuPDF

    places = doubts(out)
    for first in range(0, len(places), CUTS):
        with fitz.open() as paper:
            page = paper.new_page(width=900, height=30 * 23)
            for n, (place, pdf, number, box, said) in enumerate(places[first : first + CUTS]):
                at = fitz.Rect(300 * (n // 30) + 30, 23 * (n % 30) + 2, 300 * (n // 30) + 200, 23 * (n % 30) + 21)
                with fitz.open(pdf) as doc:
                    frame = fitz.Rect(box[0] - 3, box[1] - 1, box[2] + 3, box[3] + 1)
                    page.insert_image(at, pixmap=doc[number - 1].get_pixmap(dpi=400, clip=frame), keep_proportion=True)
                page.insert_text((300 * (n // 30) + 4, at.y1 - 5), str(first + n), fontsize=9)
                page.insert_text((at.x1 + 4, at.y1 - 5), said[:16], fontsize=8)
            page.get_pixmap(dpi=130).save(out / f"sheet-{first // CUTS}.png")
    (out / "places.txt").write_text("\n".join(f"{n}\t{p[0]}\t{p[4]}" for n, p in enumerate(places)), encoding="utf-8")
    print(f"{len(places)} figures in doubt")


def keep(out: Path, answers: dict[str, str]) -> None:
    kept = json.loads(P.KEPT.read_text(encoding="utf-8")) if P.KEPT.exists() else {}
    new: dict = {}
    left = 0
    for name, x in _pages(out):
        for n, t in enumerate(x["tables"]):
            if not P.is_table(t):
                continue
            for line, (_, *words) in enumerate(t["lines"]):
                for k, word in enumerate(words):
                    answer = answers.get(f"{name} {n} {line} {k}")
                    left += word[2] is None and answer is None
                    word[2:] = [word[2] if answer is None else answer or None]
            t["lines"] = [[foot, *words] for foot, *all_words in t["lines"] if (words := [w for w in all_words if w[2]])]
            new.setdefault(name.split()[0], []).append(t)
    kept |= new
    rows = []
    for name in sorted(kept):
        tables = []
        for t in kept[name]:
            lines = ",\n".join("   " + json.dumps(line, ensure_ascii=False, separators=(",", ":")) for line in t["lines"])
            head = {k: v for k, v in t.items() if k != "lines"}
            tables.append("  " + json.dumps(head, ensure_ascii=False)[:-1] + ', "lines": [\n' + lines + "]}")
        rows.append(f' "{name}": [\n' + ",\n".join(tables) + "]")
    P.KEPT.write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")
    print(f"{len(new)} filings kept, {sum(map(len, new.values()))} pictures; {left} figures left out")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["read", "sheet", "keep"])
    ap.add_argument("out", type=Path)
    ap.add_argument("files", type=Path, nargs="*")
    ap.add_argument("--share", default="0/1", help="read only this part of the pages, such as 1/3")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.step == "read":
        read(args.out, args.files, args.share)
    elif args.step == "sheet":
        sheet(args.out)
    else:
        keep(args.out, json.loads(args.files[0].read_text(encoding="utf-8")) if args.files else {})


if __name__ == "__main__":
    main()
