"""Source-cell constraints for both periods of complete NPL movement tables."""
import json
import re

from .extractor import parse_amount
from .npl_disclosure import MovementPeriods, disclosure_lines, row_text
from .npl_movement import _EN_MONTHS, _OUTFLOW_KEYS, _TR_MONTHS, _tr_lower, other_cells, outflow_cells

_MONTH_RX = re.compile(rf'(?:{_TR_MONTHS}|{_EN_MONTHS}),?')


def _label_date(tokens: list[str], index: int) -> bool:
    """A date in the row label, not a value column.

    AKBNK labels its opening row "Önceki Dönem Sonu Bakiyesi: 31 Aralık 2025"
    and KLNMA "Önceki Dönem Sonu Bakiyesi (31.12.2025)"; both dates parse as
    an amount immediately left of the three cells.
    """
    token = tokens[index]
    if re.fullmatch(r'\(?\d{1,2}[./]\d{1,2}[./](?:19|20)\d{2}\)?', token):
        return True
    return (index > 0 and re.fullmatch(r'(?:19|20)\d{2}', token) is not None
            and _MONTH_RX.fullmatch(_tr_lower(tokens[index - 1])) is not None)


def _require(condition):
    if not condition:
        raise ValueError('Invalid NPL source reference')


def check_source_cells(rows, source_lines, scale):
    from .validator import ValidationResult

    res = ValidationResult()
    pages = {}
    for line in source_lines:
        pages.setdefault(line['source_page'], []).append(line['line_text'])
    selected = disclosure_lines(pages)
    if selected is None:
        res.add_skip()
        return res
    if not any(line.get('cell_sources_json') for line in source_lines):
        res.add_fail('npl_source_cells_missing', 'native cell evidence missing for bounded disclosure', 1, 0)
        return res
    if scale is None:
        res.add_fail('npl_source_unit', 'unknown source denomination', 1, 0)
        return res
    originals = {(line['source_page'], line['line_order']): line['line_text'].split()
                 for line in source_lines}
    original_text = {(line['source_page'], line['line_order']): line['line_text'] for line in source_lines}
    # Footnote markers printed as a bare digit between label and cells
    # (HAYATK "Satılan (-) 1 - - (65)" with the note "1 65 TL tutarındaki ...").
    # TSKB's Turkish copies print the marker in parentheses ("Kayıttan Düşülen
    # (-) (1) - - 84.611" over the note "(1) 31 Mart 2022 itibarıyla, ...").
    note_digits = {m[1] or m[2] for line in source_lines
                   if not line.get('is_data_row')
                   and (line['source_page'], line['line_order']) in selected
                   and (m := re.match(r'^\s*(?:([1-9])\s+|(\([1-9]\))\s*)\S.*[^\W\d_]{3,}',
                                      line['line_text']))}
    stored = {(row['period_type'], row['group_code']): row for row in rows}
    printed, categories = {}, {}
    periods = MovementPeriods()
    for line in source_lines:
        page, order = line['source_page'], line['line_order']
        if (page, order) not in selected:
            continue
        text = line['line_text']
        if not line.get('is_data_row'):
            periods.caption(text)
            continue
        following = original_text.get((page, order + 1))
        period_type = periods.row(row_text(text, following))
        node = f'{period_type} p.{page} line {order}'
        try:
            data = json.loads(line.get('cell_sources_json') or 'null')
            cells = data['cells']
            _require(data['period_type'] == period_type and period_type in {'current', 'prior'})
            _require([c['group_code'] for c in cells] == ['III', 'IV', 'V'])
            key, parent = data['row_key'], data['parent_key']
            _require(key == periods.key or key is None and parent)
            _require(key is not None or parent is not None)
            used = set()
            for cell in cells:
                refs = cell['fragments']
                if cell.get('state') == 'blank':
                    # A nil cell the filer printed as nothing (ISCTR): no source
                    # token to reference, so it can only ever stand for nil.
                    _require(refs == [] and cell['text'] == '-')
                    continue
                _require(refs and cell['text'] == ''.join(r['text'] for r in refs))
                for ref in refs:
                    address = (ref['line_order'], ref['token_order'])
                    _require(address not in used)
                    used.add(address)
                    _require(originals[page, ref['line_order']][ref['token_order']] == ref['text'])
                    _require(abs(ref['line_order'] - order) <= 2)
                _require(parse_amount(cell['text']) is not None)
            # Every trailing printed amount must have a reference; a wider
            # unsupported table cannot silently lose a column and certify three.
            tokens = originals[page, order]
            for token_order in range(len(tokens) - 1, -1, -1):
                if parse_amount(tokens[token_order]) is None:
                    break
                if (order, token_order) not in used and (
                        _label_date(tokens, token_order)
                        or (tokens[token_order] in note_digits and token_order > 0
                            and parse_amount(tokens[token_order - 1]) is None)):
                    break
                _require((order, token_order) in used)
            for link in data.get('note_links', []):
                for target in link['targets']:
                    refs = target['source_lines']
                    _require(refs and target['text'] == '\n'.join(r['text'] for r in refs))
                    _require(all(original_text[r['source_page'], r['line_order']] == r['text'] for r in refs))
        except (KeyError, TypeError, IndexError, ValueError):
            res.add_fail('npl_source_cell_reference', node, 1, 0)
            continue
        amounts = [parse_amount(c['text']) for c in cells]
        outflows = (dict(zip((c['group_code'] for c in cells), outflow_cells(amounts)))
                    if key in _OUTFLOW_KEYS else
                    dict(zip((c['group_code'] for c in cells),
                             other_cells(row_text(text, following), amounts)))
                    if key == 'other_movement' else {})
        for cell in cells:
            group = cell['group_code']
            amount = parse_amount(cell['text'])
            if key is None:
                categories.setdefault((period_type, group, parent), []).append(amount)
                continue
            canonical = (outflows[group] if key in _OUTFLOW_KEYS or key == 'other_movement'
                         else abs(amount) if key == 'provision' else amount)
            facts = printed.setdefault((period_type, group), {})
            if key in facts:
                res.add_fail('npl_source_duplicate', f'{node}/{group}/{key}', 1, 2)
                continue
            facts[key] = canonical
            row = stored.get((period_type, group))
            actual = row.get(key) if row else None
            if actual is None:
                res.add_fail('npl_source_cell_missing', f'{node}/{group}/{key}', 1, 0)
            elif abs(actual - canonical * scale) > 0.000001:
                res.add_fail('npl_source_cell', f'{node}/{group}/{key}', canonical * scale, actual)
            else:
                res.add_pass()
    for (period, group, parent), amounts in categories.items():
        expected = printed.get((period, group), {}).get(parent)
        actual = sum(amounts)
        # An outflow's categories print in parentheses where it does (ING, ALNTF:
        # "Satılan (-) (228)" over (125) (95) (8)); its canonical value is a magnitude.
        if parent in _OUTFLOW_KEYS or parent == 'provision':
            actual = abs(actual)
        if expected is None or abs(abs(expected) - actual) > 1.5:
            res.add_fail('npl_source_categories', f'{period}/{group}/{parent}', expected or 0, actual)
        else:
            res.add_pass()
    flows = ('additions', 'transfers_in', 'transfers_out', 'collections', 'write_offs',
             'sold', 'fx_diff', 'accrual_movement', 'other_movement')
    for (period, group), facts in printed.items():
        if 'opening_balance' not in facts or 'closing_balance' not in facts:
            res.add_fail('npl_source_balances', f'{period}/{group}', 2,
                         sum(k in facts for k in ('opening_balance', 'closing_balance')))
            continue
        implied = facts['opening_balance'] + sum(
            -facts.get(k, 0) if k in _OUTFLOW_KEYS else facts.get(k, 0) for k in flows)
        if abs(implied - facts['closing_balance']) > 5:
            res.add_fail('npl_source_movement', f'{period}/{group}', facts['closing_balance'], implied)
        else:
            res.add_pass()
    return res
