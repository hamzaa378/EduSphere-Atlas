"""Official objective-question forms: fixed type quotas and equal raw marks.

Structural comparability, not psychometric equivalence. Pool settings are
reviewed by staff and selected IDs are persisted in the existing attempt snapshot.
"""
from decimal import Decimal, InvalidOperation
import secrets
from core.exceptions import BusinessRuleError
from .question_pool import validate_draw_count

TYPES = ('MCQ_SINGLE', 'MCQ_MULTI', 'TRUE_FALSE')


def _id(value):
    if isinstance(value, bool):
        raise ValueError('Invalid identifier')
    d = Decimal(str(value))
    if not d.is_finite() or d != d.to_integral_value() or not 0 < d <= 2147483647:
        raise ValueError('Invalid identifier')
    return int(d)


def _marks(value):
    d = Decimal(str(value))
    if not d.is_finite() or not 0 < d <= 1000 or d != d.quantize(Decimal('.01')):
        raise ValueError('Invalid marks')
    return d


def _pool(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(_id(row['question_id']), []).append(row)
    if not 1 <= len(grouped) <= 500:
        raise ValueError('Official pools require between 1 and 500 linked questions.')
    by_type = {}
    marks = set()
    all_options = set()
    for qid, group in grouped.items():
        kind = str(group[0].get('question_type', '')).upper()
        if kind not in TYPES or any(str(r.get('question_type', '')).upper() != kind for r in group):
            raise ValueError('Use consistent single-choice, multiple-choice or true/false questions only.')
        score = _marks(group[0]['question_marks'])
        if any(_marks(r['question_marks']) != score for r in group):
            raise ValueError('Question marks are inconsistent.')
        marks.add(score)
        flags = []
        for row in group:
            oid = _id(row['option_id'])
            flag = str(row.get('is_correct')).upper()
            if oid in all_options or flag not in ('Y', 'N'):
                raise ValueError('Duplicate option or invalid answer-key flag.')
            all_options.add(oid)
            flags.append(flag)
        if len(flags) < 2 or (kind == 'TRUE_FALSE' and len(flags) != 2):
            raise ValueError('Pooled questions require valid options; true/false requires exactly two.')
        if (kind == 'MCQ_MULTI' and 'Y' not in flags) or (kind != 'MCQ_MULTI' and flags.count('Y') != 1):
            raise ValueError('Every pooled question must have a valid answer key.')
        by_type.setdefault(kind, []).append(qid)
    if len(marks) != 1:
        raise ValueError('All pooled questions must have identical marks.')
    return {k: sorted(v) for k,v in sorted(by_type.items())}, next(iter(marks))


def _quotas(groups, count):
    """Give every represented type a place, then apportion remaining seats.

    Integer largest-remainder allocation over remaining capacity, with a stable
    lexical tie break. No random selection of the type mix.
    """
    total = sum(map(len, groups.values()))
    if count is None or not len(groups) <= count <= total:
        raise ValueError('Draw count must include at least one question of each type and not exceed pool size.')
    quota = dict.fromkeys(groups, 1)
    remaining, capacity = count-len(groups), total-len(groups)
    if not remaining:
        return quota
    remainders = {}
    for kind, ids in groups.items():
        extra, rem = divmod(remaining*(len(ids)-1), capacity)
        quota[kind] += extra
        remainders[kind] = rem
    for kind in sorted(groups, key=lambda k: (-remainders[k], k))[:count-sum(quota.values())]:
        quota[kind] += 1
    if sum(quota.values()) != count or any(quota[k] > len(groups[k]) for k in groups):
        raise ValueError('Invalid form allocation.')
    return quota


def official_pool_report(rows, draw_count, component_max):
    count = validate_draw_count(draw_count)
    issues, groups, quota = [], {}, {}
    try:
        groups, score = _pool(rows)
        quota = _quotas(groups, count)
        # Component marks may exceed the per-question bound.
        maximum = Decimal(str(component_max))
        if not maximum.is_finite() or maximum <= 0 or count*score != maximum:
            raise ValueError('Draw count multiplied by per-question marks must equal the official component maximum.')
    except (InvalidOperation, TypeError, KeyError, OverflowError):
        issues.append('Malformed question pool or official component marks.')
    except ValueError as exc:
        issues.append(str(exc))
    try:
        size = len({_id(r['question_id']) for r in rows})
    except (InvalidOperation, ValueError, TypeError, KeyError):
        size = 0
    return {'eligible':not issues, 'pool_size':size, 'draw_count':count,
            'component_max_marks':str(component_max), 'issues':issues,
            'question_types':list(groups), 'type_draw_counts':quota,
            'requires_manual_equivalence_review':True,
            'notes':'Fixed question-type counts and raw marks only. Instructors must review difficulty and accommodations.'}


def select_official_question_ids(rows, draw_count, component_max, sampler=None):
    report = official_pool_report(rows, draw_count, component_max)
    if not report['eligible']:
        raise BusinessRuleError('Official question pool configuration is no longer valid.')
    groups, _ = _pool(rows)
    choose = sampler or secrets.SystemRandom().sample
    picked = []
    for kind, ids in groups.items():
        count = report['type_draw_counts'][kind]
        sample = choose(ids, count)
        if len(sample) != count or len(set(sample)) != count or not set(sample) <= set(ids):
            raise BusinessRuleError('Invalid server-side question selection.')
        picked.extend(sample)
    return sorted(picked)
