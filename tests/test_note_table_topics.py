"""A table with no layout still gets a subject to be found by; a name, never a verdict."""

from __future__ import annotations

from src.audit_reports.note_table_topics import layout_rows, topic
from src.audit_reports.note_tables import load_catalogue


def block(context, columns, *labels):
    return dict(page=1, context=context, columns=[dict(label=c) for c in columns], rows=[dict(label=r, values=[1.0]) for r in labels])


def test_a_banks_own_table_is_named_by_its_words():
    layouts = layout_rows(load_catalogue())
    own = block("Faaliyet bölümlerine göre raporlama", ["Kurumsal Bankacılık", "Bireysel Bankacılık"], "Faaliyet Geliri", "Toplam Varlıklar")
    assert topic(own, layouts) == "Faaliyet bölümlerine göre raporlama"
    assert topic(block("", ["A"], "xyz"), layouts) is None
