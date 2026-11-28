"""Immutable MCQ-only practice question pools. A selection is never client-supplied."""
import json
import secrets
from core.exceptions import BusinessRuleError, ValidationError

MAX_POOL = 500

def validate_draw_count(value):
    if value in (None, ''):
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValidationError('Question draw count must be a whole number.')
    try:
        count = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError('Question draw count must be a whole number.') from exc
    if str(value).strip() != str(count) or not 1 <= count <= MAX_POOL:
        raise ValidationError('Question draw count must be 1–500.')
    return count

def select_question_ids(rows, draw_count, sampler=None):
    """Select only from qualified linked MCQs; freeze a whole attempt's set."""
    if any(str(r.get('question_type')).upper()!='MCQ_SINGLE' for r in rows):
        raise BusinessRuleError('Random subset mode currently requires only single-answer MCQs.')
    unique = {}
    for row in rows:
        unique[int(row['question_id'])] = row
    if not unique or len(unique) > MAX_POOL:
        raise BusinessRuleError('Question pool must contain between 1 and 500 questions.')
    if any(str(r['question_type']).upper() != 'MCQ_SINGLE' for r in unique.values()):
        raise BusinessRuleError('Random subset mode currently requires only single-answer MCQs.')
    if len(unique) < draw_count:
        raise BusinessRuleError('Attach at least as many MCQs as the configured draw count.')
    for qid in unique:
        options=[r for r in rows if int(r['question_id'])==qid and r.get('option_id') is not None]
        if len({int(o['option_id']) for o in options}) < 2 or sum(o.get('is_correct')=='Y' for o in options)!=1:
            raise BusinessRuleError('Each pooled question must have a valid single correct answer.')
    marks = {str(r['question_marks']) for r in rows}
    if len(marks) != 1:
        raise BusinessRuleError('Every pooled MCQ must have equal marks for fair attempts.')
    ids = sorted(unique)
    sample = (sampler or secrets.SystemRandom().sample)(ids, draw_count)
    if len(sample) != draw_count or len(set(sample)) != draw_count or not set(sample) <= set(ids):
        raise BusinessRuleError('Invalid server-side question selection.')
    return sorted(sample)

def read_selected_question_ids(raw, required=False):
    """Never accept this JSON from a student. Fail closed if a pool snapshot is missing."""
    if not raw:
        if required:
            raise BusinessRuleError('This attempt has no immutable question selection.')
        return None
    try:
        value = json.loads(raw)
        ids = value.get('selected_question_ids') if isinstance(value, dict) else None
        if ids is None and not required:
            return None
        if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_POOL:
            raise ValueError('Missing question selection')
        if any(type(x) is not int or x <= 0 for x in ids) or len(set(ids)) != len(ids):
            raise ValueError('Malformed question selection')
        return frozenset(ids)
    except (TypeError, ValueError) as exc:
        raise BusinessRuleError('Stored question selection is invalid.') from exc
