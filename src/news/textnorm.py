"""Turkish-aware text normalisation shared by the news rules."""
from __future__ import annotations


def normalize_tr(s: str | None) -> str:
    """Lowercase Turkish-aware: map the dotted/dotless I pair before lower()
    so 'İŞ BANKASI' → 'iş bankası' and 'BANKACILIK' → 'bankacılık'."""
    if not s:
        return ""
    return s.replace("İ", "i").replace("I", "ı").lower()
