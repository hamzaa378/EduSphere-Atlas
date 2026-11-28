"""Bounded, version-checked registration policy. UTC, half-open [open, close)."""
from datetime import datetime, timezone
import re
from .bulk_enrollment import positive_id
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError

MAX_REVISION = 9999999999


def timestamp(value):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', value):
        raise ValidationError('Use UTC timestamps YYYY-MM-DDTHH:MM:SSZ.')
    try:
        parsed = datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValidationError('Invalid UTC timestamp.') from None
    if not 2000 <= parsed.year <= 2200:
        raise ValidationError('Registration years must be between 2000 and 2200.')
    return value


def validate_window(opens, closes):
    opens, closes = timestamp(opens), timestamp(closes)
    if (opens is None) != (closes is None) or (opens is not None and opens >= closes):
        raise ValidationError('Provide both ordered timestamps or two nulls to disable the window.')
    return opens, closes


def revision(value):
    if type(value) is not int or not 0 <= value <= MAX_REVISION:
        raise ValidationError('Invalid policy revision.')
    return value


def require_admin(user):
    if getattr(user, 'role', None) != 'ADMIN' or not getattr(user, 'is_authenticated', False):
        raise PermissionDeniedError('Administrator permission required.')
    return positive_id(user.user_id)


def projection(row, sid):
    if row is None:
        raise NotFoundError('Semester not found.')
    opens, closes = validate_window(row['opens_utc'], row['closes_utc'])
    rev = revision(int(row['revision']))
    status = row['window_status']
    if status not in {'UNRESTRICTED', 'BEFORE_OPEN', 'OPEN', 'CLOSED'} or ((opens is None) != (status == 'UNRESTRICTED')):
        raise BusinessRuleError('Invalid registration policy state.')
    return {'semester_id': sid, 'opens_utc': opens, 'closes_utc': closes, 'revision': rev, 'window_status': status}


def read(user, semester_id, repo):
    require_admin(user)
    sid = positive_id(semester_id)
    return projection(repo.snapshot(sid, lock=False), sid)


def update(user, semester_id, payload, repo):
    actor = require_admin(user)
    sid = positive_id(semester_id)
    if not isinstance(payload, dict) or set(payload) != {'opens_utc', 'closes_utc', 'expected_revision', 'confirm'} or payload['confirm'] is not True:
        raise ValidationError('Exact policy fields and explicit confirmation required.')
    opens, closes = validate_window(payload['opens_utc'], payload['closes_utc'])
    expected = revision(payload['expected_revision'])
    with repo.transaction():
        old = projection(repo.snapshot(sid, lock=True), sid)
        if old['revision'] != expected:
            raise BusinessRuleError('Registration policy changed. Reload before editing.')
        if (opens, closes) == (old['opens_utc'], old['closes_utc']):
            return {**old, 'changed': False}
        if expected == MAX_REVISION:
            raise BusinessRuleError('Policy revision limit reached.')
        repo.update(sid, opens, closes, expected)
        repo.audit(actor, sid, old, opens, closes)
        result = projection(repo.snapshot(sid, lock=False), sid)
        if result['revision'] != expected + 1 or (result['opens_utc'], result['closes_utc']) != (opens, closes):
            raise BusinessRuleError('Registration policy update could not be verified.')
        return {**result, 'changed': True}
