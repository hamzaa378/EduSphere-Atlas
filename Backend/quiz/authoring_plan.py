"""Pure authoring helpers. No attempt creation or answer-key projection."""
from decimal import Decimal, InvalidOperation
from collections import OrderedDict

MAX_ID = 2_147_483_647
MAX_ORDER = 99_999  # QUIZ_QUESTION.QUESTION_ORDER NUMBER(5)


def mark_value(raw):
    if type(raw) not in (int, float, Decimal):
        raise ValueError('Marks must be numeric.')
    try:
        value = Decimal(str(raw))
        if not value.is_finite() or not 0 < value <= 1000 or value != value.quantize(Decimal('0.01')):
            raise ValueError('Use positive marks up to 1000 with at most two decimal places.')
    except InvalidOperation as exc:
        raise ValueError('Invalid marks.') from exc
    return value


def attachment_plan(payload):
    if not isinstance(payload, dict):
        raise ValueError('Batch data must be an object.')
    if 'items' in payload:
        if 'question_ids' in payload or 'question_marks' in payload:
            raise ValueError('Choose either individual marks or uniform marks.')
        items = payload['items']
        if not isinstance(items, list) or any(not isinstance(i, dict) for i in items):
            raise ValueError('Expected a list of question and marks objects.')
        ids = [i.get('question_id') for i in items]
        marks = [i.get('question_marks') for i in items]
    else:
        ids = payload.get('question_ids')
        if not isinstance(ids, list):
            raise ValueError('Select 1–50 questions per batch.')
        marks = [payload.get('question_marks')] * len(ids)
    if not 1 <= len(ids) <= 50 or any(type(i) is not int or not 0 < i <= MAX_ID for i in ids):
        raise ValueError('Select 1–50 valid positive integer question IDs.')
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate question IDs in the attachment batch.')
    start = payload.get('start_order')
    if type(start) is not int or start < 1 or start + len(ids) - 1 > MAX_ORDER:
        raise ValueError('Invalid starting question order.')
    return [(qid, start + offset, mark_value(raw)) for offset, (qid, raw) in enumerate(zip(ids, marks))]


def check_existing(plan, existing, *, pooled, component_max=None):
    ids = {int(r['question_id']) for r in existing}
    orders = {int(r['question_order']) for r in existing}
    if any(qid in ids or order in orders for qid, order, _ in plan):
        raise ValueError('A question or question order is already attached. Refresh the quiz and review the batch.')
    if component_max is not None:
        maximum = Decimal(str(component_max))
        total = sum(Decimal(str(r["question_marks"])) for r in existing) + sum(m for _, _, m in plan)
        if not maximum.is_finite() or total > maximum:
            raise ValueError('Batch would exceed the official assessment maximum marks.')
    if pooled:
        if len(existing) + len(plan) > 500:
            raise ValueError('A question pool may contain at most 500 questions.')
        values = {mark_value(Decimal(str(r['question_marks']))) for r in existing} | {m for _, _, m in plan}
        if len(values) != 1:
            raise ValueError('Randomized pools require equal marks across all attached questions.')


def layout_preview(rows):
    questions = OrderedDict()
    for row in rows:
        qid = int(row['question_id'])
        q = questions.setdefault(qid, {'question_id': qid, 'question_order': row['question_order'],
            'question_type': row['question_type'], 'question_text': str(row['question_text']),
            'question_marks': str(row['question_marks']), 'options': []})
        if row.get('option_id') is not None:
            option = {'text': str(row.get('option_text') or '')}
            if q['question_type'] == 'MATCHING':
                option['side'] = str(row.get('match_side') or '').strip()
            q['options'].append(option)
    for q in questions.values():
        # Never project option IDs, correct flags, match keys or solution order.
        q['options'].sort(key=lambda opt: (opt.get('side', ''), opt['text'].casefold(), opt['text']))
    return list(questions.values())
