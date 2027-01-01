"""Names for the characters of a PDF whose fonts do not say them.

A few banks print their report through a program that embeds the font and leaves
out the list that says which drawn sign is which letter (TAKAS 2022Q1, AKBNK
2020Q1). The page looks right, and its text comes out as code: "%LODQoR" for
"Bilanço". The numbers in the code are the positions of the signs in the font
file (Times New Roman and Arial of Microsoft, DINPro), which are the same in every
copy, so the list can be put back.
"""

from __future__ import annotations

from pathlib import Path

_LATIN = {n: chr(n + 29) for n in range(3, 98)}  # space to tilde, in the order of ASCII in all three
_MICROSOFT = _LATIN | dict(
    zip(
        (100, 103, 104, 107, 111, 118, 123, 124, 128, 129, 131, 134, 135, 147, 171, 177, 178, 179, 180, 181, 182, 213, 246, 247, 248, 249, 250),
        "ÇÖÜâçîôöûü°§•±…–—“”‘’ıĞğİŞş",
        strict=True,
    )
)
_DIN = _LATIN | dict(
    zip(
        (115, 132, 137, 152, 158, 164, 169, 176, 184, 190, 222, 223, 236, 237, 272, 273, 481, 482, 484, 485),
        "±ÂÇÖÜâçîöüĞğİıŞş‘’“”",
        strict=True,
    )
)
_FAMILIES = {"TimesNewRoman": _MICROSOFT, "Arial": _MICROSOFT, "DINPro": _DIN}


def _names(places: dict[int, str]) -> bytes:
    lines = [f"<{n:04X}> <{ord(c):04X}>" for n, c in sorted(places.items())]
    blocks = [lines[i : i + 100] for i in range(0, len(lines), 100)]
    return "\n".join(
        [
            "/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
            "/CMapName /Adobe-Identity-UCS def /CMapType 2 def",
            "1 begincodespacerange <0000> <FFFF> endcodespacerange",
            *(f"{len(b)} beginbfchar\n" + "\n".join(b) + "\nendbfchar" for b in blocks),
            "endcmap CMapName currentdict /CMap defineresource pop end end",
        ]
    ).encode()


def name_characters(pdf: Path) -> int:
    """Put the missing lists into the file; the number of fonts that were without one."""
    import fitz  # PyMuPDF

    with fitz.open(pdf) as doc:
        fonts = {f[0]: f for page in doc for f in page.get_fonts(full=True)}
        nameless = []
        for xref, (_, _, kind, name, _, encoding, *_) in fonts.items():
            places = next((table for family, table in _FAMILIES.items() if family in name), None)
            if kind != "Type0" or encoding != "Identity-H" or not places:
                continue
            what, where = doc.xref_get_key(xref, "ToUnicode")
            at = int(where.split()[0]) if what == "xref" else 0
            if not at or b"beginbf" not in (doc.xref_stream(at) or b""):
                nameless.append((xref, at, places))
        # Place 3 is the space in all three families and 213 the "ı" of Microsoft's: a Turkish text that came
        # out right never holds either. TFKB 2022Q3 took only the Turkish letters from such a font ("AlÕnan").
        if not nameless or sum(text.count("\x03") + text.count("Õ") for text in (page.get_text() for page in doc)) < 100:
            return 0
        for xref, at, places in nameless:
            if not at:
                at = doc.get_new_xref()
                doc.update_object(at, "<<>>")
                doc.xref_set_key(xref, "ToUnicode", f"{at} 0 R")
            doc.update_stream(at, _names(places))
        whole = doc.tobytes()
    pdf.write_bytes(whole)
    return len(nameless)
