import pytest

from src.audit_reports.document_corpus import Filing
from src.audit_reports.document_quality import bank_patterns, source_identity_review, text_legibility_signals


def test_corroborated_legal_name_is_an_explicit_alias_without_changing_display_name():
    from src.audit_reports.document_quality import bank_patterns, fold
    patterns = bank_patterns({'EXIM': {'name': 'Türk Eximbank',
                                      'source_names': ['Türkiye İhracat Kredi Bankası A.Ş.']}})
    assert any(p.search(fold('TÜRKİYE İHRACAT KREDİ BANKASI ANONİM ŞİRKETİ')) for p in patterns['EXIM'])
    assert any(p.search(fold('Türk Eximbank')) for p in patterns['EXIM'])
    assert not any(p.search(fold('Türkiye Kalkınma ve Yatırım Bankası')) for p in patterns['EXIM'])


def test_font_span_boundaries_do_not_insert_spaces_inside_the_printed_bank_name():
    source = page('Al', 'pha Bank ', 'Unconsolidated ', '31 March 2026')
    for span in source['spans']:
        span.update(block=0, line=0)
    result = source_identity_review(FILING, [source], PATTERNS)
    assert result['status'] == 'supported_by_source_text'
    assert result['observations'][0]['banks'][0]['source_span_ids'] == [0, 1]
    assert result['observations'][0]['banks'][0]['observed_text'] == 'alpha bank'


@pytest.mark.parametrize('text', ['ABCD\x03EFGH', 'BANK\x81ASI', '12\x1123', 'PAGE\x0bTEXT'])
def test_control_characters_require_review_even_when_the_tokens_look_alphabetic(text):
    source = page(text)
    result = text_legibility_signals(source)
    assert result['needs_text_review']
    assert result['signals'] == ['nontext_control_characters']
    assert result['control_character_spans'] == [{'source_span_id': 0, 'character_offsets': [
        i for i, c in enumerate(text) if ord(c) < 32 or ord(c) == 129]}]
    assert result['readability_verified'] is False


def test_ordinary_accents_signs_nil_tokens_and_line_separators_are_not_control_glyphs():
    result = text_legibility_signals(page('Vakıf Katılım\nBankası\t12.345 (0) - 0,05% Türk Lirası'))
    assert result['control_character_spans'] == []
    assert result['needs_text_review'] is False


def page(*texts, number=1):
    return {'page': number, 'spans': [{'id': i, 'text': t} for i, t in enumerate(texts)],
            'words': [{'id': i, 'text': t} for i, t in enumerate(' '.join(texts).split())]}


PATTERNS = bank_patterns({'ALPHA': {'name': 'Alpha Bank A.Ş.'}, 'BETA': {'name': 'Beta Bank A.Ş.'}})
FILING = Filing('ALPHA', '2026Q1', 'unconsolidated')


@pytest.mark.parametrize('date', ['31 MART 2026', 'March 31, 2026', '31 March 2026', '31.03.2026', '2026-03-31'])
@pytest.mark.parametrize('basis', ['KONSOLİDE OLMAYAN', 'Unconsolidated', 'Non-consolidated'])
def test_cover_claims_preserve_source_references_across_languages_and_date_formats(date, basis):
    result = source_identity_review(FILING, [page('Alpha Bank Anonim Şirketi', basis, date)], PATTERNS)
    assert result['status'] == 'supported_by_source_text'
    witness = result['observations'][0]
    assert witness['banks'][0]['source_span_ids'] == [0]
    assert witness['bases'][0]['source_span_ids'] == [1]
    assert witness['quarter_end_dates'][0]['source_span_ids'] == [2]
    assert result['semantic_verification'] == 'not_performed'


@pytest.mark.parametrize('bank,basis,date,issue', [
    ('Beta Bank', 'Unconsolidated', '31 March 2026', 'bank_conflicts_with_source_text'),
    ('Alpha Bank', 'Consolidated', '31 March 2026', 'basis_conflicts_with_source_text'),
    ('Alpha Bank', 'Unconsolidated', '30 June 2026', 'period_conflicts_with_source_text'),
    ('Alpha Bank', 'Unconsolidated', '31 March 2025', 'period_conflicts_with_source_text'),
])
def test_wrong_bank_basis_and_quarter_fail_even_when_the_year_matches(bank, basis, date, issue):
    result = source_identity_review(FILING, [page(bank, basis, date)], PATTERNS)
    assert result['status'] == 'source_text_conflict' and issue in result['issues']


def test_prior_period_competing_basis_and_separate_pages_are_not_silent_matches():
    both = source_identity_review(FILING, [page('Alpha Bank', 'Unconsolidated and consolidated',
                                               '31 March 2026', '31 December 2025')], PATTERNS)
    assert both['status'] == 'ambiguous'
    assert set(both['issues']) == {'period_has_competing_source_claims', 'basis_has_competing_source_claims'}
    separate = source_identity_review(FILING, [page('Alpha Bank', 'Unconsolidated'),
                                               page('31 March 2026', number=2)], PATTERNS)
    assert separate['status'] == 'unresolved'


def test_no_text_invalid_date_or_missing_bank_cannot_borrow_identity_from_filename():
    for source in [page(''), page('Alpha Bank', 'Unconsolidated', '31 June 2026'),
                   page('Unconsolidated', '31 March 2026')]:
        assert source_identity_review(FILING, [source], PATTERNS)['status'] == 'unresolved'


def test_opening_opinion_can_supply_identity_after_an_image_only_cover():
    result = source_identity_review(FILING, [page(''), page('Alpha Bank', 'Unconsolidated', '31 March 2026', number=2)], PATTERNS)
    assert result['status'] == 'supported_by_source_text' and result['claim_page'] == 2


def test_normal_names_do_not_match_suffixes_or_a_different_participation_bank():
    patterns = bank_patterns({'ING': {'name': 'ING Bank A.Ş.'},
                              'ZIRAAT': {'name': 'T.C. Ziraat Bankası A.Ş.'},
                              'ZIRAATK': {'name': 'Ziraat Katılım Bankası A.Ş.'},
                              'TOMK': {'name': 'T.O.M. Katılım Bankası A.Ş.'},
                              'QNBFB': {'name': 'QNB Bank A.Ş. (formerly QNB Finansbank)'}})
    from src.audit_reports.document_quality import page_identity_claims
    assert not page_identity_claims(page('Investment banking bank'), patterns)['banks']
    assert {x['bank_ticker'] for x in page_identity_claims(page('Ziraat Katılım Bankası'), patterns)['banks']} == {'ZIRAATK'}
    assert {x['bank_ticker'] for x in page_identity_claims(page('TOM Katılım Bankası Anonim Şirketi'), patterns)['banks']} == {'TOMK'}
    assert {x['bank_ticker'] for x in page_identity_claims(page('QNB Finansbank Anonim Şirketi'), patterns)['banks']} == {'QNBFB'}


def test_legibility_flags_repeated_suspicious_font_output_without_approving_clean_text():
    suspicious = page(' '.join([')ø1$16$/ 9$5/,./$5'] * 6))
    result = text_legibility_signals(suspicious)
    assert result['needs_text_review'] and 'possible_font_character_mapping_problem' in result['signals']
    assert len(result['suspect_word_ids']) == 12
    normal = page('Finansal varlıklar Total assets $1,000 1.000,00 (2.000) %12,50 - (1) (***) 0')
    result = text_legibility_signals(normal)
    assert not result['needs_text_review'] and result['readability_verified'] is False
    normal['replacement_character_count'] = 1
    assert text_legibility_signals(normal)['signals'] == ['replacement_characters']


def test_renamed_bank_matches_both_names():
    # TOMK became HADİ Katılım on 2026-11-19; reports filed before that still
    # print the old name. The "(formerly …)" alias keeps both matching.
    from src.audit_reports.document_quality import page_identity_claims
    patterns = bank_patterns({'TOMK': {'name': 'HADİ Katılım Bankası A.Ş. (formerly T.O.M. Katılım Bankası A.Ş.)'}})
    for text in ('HADİ KATILIM BANKASI A.Ş.', 'T.O.M. KATILIM BANKASI A.Ş.'):
        assert {x['bank_ticker'] for x in page_identity_claims(page(text), patterns)['banks']} == {'TOMK'}, text
