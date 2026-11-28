"""Validated, course-scoped rubric configuration and scoring.

No quiz answer keys, coding judge configuration or official STUDENT_MARK data is
included. This module intentionally has no Django or database dependency.
"""
import json
import re
from decimal import Decimal, InvalidOperation

from core.exceptions import ValidationError

_CRITERION = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


def points(value, label, *, zero=True):
    if isinstance(value, bool) or value is None:
        raise ValidationError(f'{label} must be a numeric amount.')
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationError(f'{label} must be numeric.') from exc
    if not number.is_finite() or (number < 0 if zero else number <= 0) or number.as_tuple().exponent < -2:
        raise ValidationError(f'{label} must be nonnegative and use at most two decimals.')
    return number


def normalize_rubric(value, *, required_total=None):
    if not isinstance(value, dict) or set(value) != {'criteria'}:
        raise ValidationError('Rubric must contain only a criteria array.')
    criteria = value['criteria']
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= 10:
        raise ValidationError('A rubric must have between 1 and 10 criteria.')
    seen = set()
    result = []
    total = Decimal('0')
    for item in criteria:
        if not isinstance(item, dict) or not {'id', 'name', 'max_points'} <= set(item) or set(item) - {'id','name','max_points','description'}:
            raise ValidationError('Invalid rubric criterion fields.')
        ident = item['id']
        if not isinstance(ident, str) or not _CRITERION.fullmatch(ident) or ident in seen:
            raise ValidationError('Rubric IDs must be unique lowercase identifiers.')
        seen.add(ident)
        name, description = item['name'], item.get('description', '')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValidationError('Criterion name must contain 1–80 characters.')
        if not isinstance(description, str) or len(description) > 300:
            raise ValidationError('Criterion description must have at most 300 characters.')
        maximum = points(item['max_points'], 'Criterion maximum', zero=False)
        if maximum > 1000:
            raise ValidationError('Criterion maximum is too large.')
        total += maximum
        result.append({'id': ident, 'name': name.strip(), 'description': description.strip(), 'max_points': float(maximum)})
    if total > 1000:
        raise ValidationError('Rubric total exceeds 1000.')
    if required_total is not None and total != points(required_total, 'Assignment maximum', zero=False):
        raise ValidationError('Rubric criteria must sum exactly to the assignment maximum.')
    normalized = {'criteria': result, 'max_points': float(total)}
    if len(json.dumps(normalized, separators=(',',':'))) > 3900:
        raise ValidationError('Rubric configuration exceeds the supported size.')
    return normalized


def read_rubric(raw):
    if not raw:
        return None
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError) as exc:
        raise ValidationError('Stored rubric configuration is invalid.') from exc
    if not isinstance(data, dict) or 'criteria' not in data:
        raise ValidationError('Stored rubric configuration is invalid.')
    return data


def grade_rubric(rubric, scores):
    if not isinstance(scores, dict):
        raise ValidationError('Rubric scores must be an object indexed by criterion ID.')
    criteria = rubric['criteria']
    if set(scores) != {item['id'] for item in criteria}:
        raise ValidationError('Provide a score for every rubric criterion; no extra criteria allowed.')
    totals = {}
    total = Decimal('0')
    for item in criteria:
        value = points(scores[item['id']], item['name'])
        if value > Decimal(str(item['max_points'])):
            raise ValidationError(f"Score exceeds maximum for {item['name']}.")
        totals[item['id']] = float(value)
        total += value
    return totals, float(total)
