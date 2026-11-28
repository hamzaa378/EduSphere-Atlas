"""Pure validation and computation for Phase 31 academic workflows.

No IO, database access or hidden answer material is permitted in this module.
Exceptions are ValueError and are mapped to HTTP validation errors at the service boundary.
"""
from decimal import Decimal, InvalidOperation
import json


def identifier(value, label='id'):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError(f'{label} must be a positive integer.')
    try:
        value_int = int(value)
    except (ValueError, OverflowError, TypeError) as exc:
        raise ValueError(f'{label} must be a positive integer.') from exc
    if str(value).strip() != str(value_int) or not 1 <= value_int <= 2_147_483_647:
        raise ValueError(f'{label} must be a positive integer.')
    return value_int


def score(value, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal, float)):
        raise ValueError('Mark must be a number.')
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError('Mark must be a number.') from exc
    if not result.is_finite() or result < 0 or result.as_tuple().exponent < -2:
        raise ValueError('Mark must be finite, nonnegative, with at most two decimal places.')
    if maximum is not None and result > Decimal(str(maximum)):
        raise ValueError('Mark exceeds the assessment maximum.')
    return result


def text(value, label, minimum=1, maximum=1000):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise ValueError(f'{label} must be {minimum}–{maximum} characters.')
    return value.strip()


def assessment_draft(payload):
    """Sanitize teacher-only draft metadata; never accept question answers or test cases."""
    if not isinstance(payload, dict) or set(payload)-{'title','instructions','mode','sections','opens_at','closes_at'}:
        raise ValueError('Unsupported assessment-draft fields.')
    title = text(payload.get('title'), 'Title', 3, 160)
    instructions = payload.get('instructions', '')
    if not isinstance(instructions, str) or len(instructions) > 3000:
        raise ValueError('Instructions must have at most 3000 characters.')
    mode = payload.get('mode', 'PRACTICE')
    if mode not in ('PRACTICE','OFFICIAL'):
        raise ValueError('Mode must be PRACTICE or OFFICIAL.')
    sections = payload.get('sections')
    if not isinstance(sections, list) or not 1 <= len(sections) <= 12:
        raise ValueError('Provide 1–12 assessment sections.')
    safe = []
    seen_question_ids = set()
    for section in sections:
        if not isinstance(section, dict) or set(section) != {'name','question_ids','draw_count','marks_each'}:
            raise ValueError('Section fields are invalid.')
        name = text(section['name'], 'Section', 2, 100)
        raw_ids = section['question_ids']
        if not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= 500:
            raise ValueError('A section must reference 1–500 existing bank questions.')
        ids = [identifier(x, 'question_id') for x in raw_ids]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate questions in the same section.')
        if seen_question_ids.intersection(ids):
            raise ValueError('A question cannot appear in more than one section.')
        seen_question_ids.update(ids)
        draw = identifier(section['draw_count'], 'draw_count')
        if draw > len(ids):
            raise ValueError('Draw count cannot exceed the attached question count.')
        marks = score(section['marks_each'])
        if marks <= 0 or marks > 1000:
            raise ValueError('Each question needs marks between 0.01 and 1000.')
        safe.append({'name':name,'question_ids':ids,'draw_count':draw,'marks_each':str(marks)})
    if sum(s['draw_count'] for s in safe) > 500:
        raise ValueError('At most 500 selected questions across sections.')
    # OFFICIAL plans are *proposals*: automatic randomized official execution is disabled.
    return {'title':title,'instructions':instructions.strip(),'mode':mode,'sections':safe,
            'official_randomization_executable':False,
            'selected_count':sum(s['draw_count'] for s in safe),
            'planned_total_marks':str(sum(Decimal(s['marks_each'])*s['draw_count'] for s in safe))}


def weighted_total(components, mark_map, missing='exclude'):
    """Compute a transparent scenario without writing grades.

    Mark keys are component IDs; weights are percentages and scores are raw marks.
    `exclude` normalizes observed weights. `zero` counts missing as zero.
    """
    if missing not in ('exclude', 'zero'):
        raise ValueError('Missing policy must be exclude or zero.')
    weighted=Decimal('0');configured=Decimal('0');observed=Decimal('0');detail=[];seen=set()
    for c in components:
        cid=identifier(c['component_id'], 'component_id')
        if cid in seen: raise ValueError('Duplicate grading component.')
        seen.add(cid)
        weight=score(c['weight_percentage'],100)
        max_mark=score(c['max_marks'])
        if max_mark<=0:raise ValueError('Assessment maximum must be positive.')
        configured+=weight
        present=cid in mark_map and mark_map[cid] is not None
        if present:
            value=score(mark_map[cid],max_mark)
            observed+=weight
            weighted+=weight*value/max_mark
        detail.append({'component_id':cid,'weight':str(weight),
                       'max_marks':str(max_mark),'has_mark':present,
                       'marks_obtained':str(value) if present else None})
    if configured > 100:
        raise ValueError('Grading weights exceed 100%.')
    divisor=observed if missing=='exclude' else configured
    result=(weighted/divisor*100).quantize(Decimal('0.01')) if divisor else None
    return {'percentage':str(result) if result is not None else None,
            'observed_weight':str(observed),'configured_weight':str(configured),
            'missing_policy':missing,'complete':observed==configured and configured==100,
            'components':detail}


def safe_receipt_state(submitted_at, submission_state):
    if submitted_at is not None or submission_state == 'ALREADY_SUBMITTED':
        return 'SUBMITTED'
    if submission_state == 'READY':
        return 'IN_PROGRESS'
    if submission_state in ('DURATION_EXPIRED','QUIZ_CLOSED'):
        return 'FINALIZATION_REQUIRED'
    return 'UNAVAILABLE'


def canonical_draft(data):
    """Store a compact canonical JSON draft without secrets or irrelevant keys."""
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
