"""Bounded administrator batch enrollment policy and transaction orchestration.
No DB dependencies: the Oracle adapter owns all queries and existing procedures.
"""
import hashlib
import hmac
import json
import time
import re
from core.exceptions import ValidationError, PermissionDeniedError, BusinessRuleError, NotFoundError

MAX_STUDENTS = 50
PREVIEW_TTL = 600


def positive_id(value):
    if type(value) is not int or not 0 < value <= 2147483647:
        raise ValidationError('Identifiers must be positive JSON integers.')
    return value


def request_fields(payload, commit):
    allowed = {'offering_id', 'student_ids'} | ({'preview_token', 'confirm'} if commit else set())
    if not isinstance(payload, dict) or set(payload) != allowed:
        raise ValidationError('Invalid batch enrollment fields.')
    oid = positive_id(payload['offering_id'])
    ids = payload['student_ids']
    if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_STUDENTS:
        raise ValidationError('Provide between 1 and 50 student identifiers.')
    ids = [positive_id(x) for x in ids]
    if len(set(ids)) != len(ids):
        raise ValidationError('Duplicate student identifiers are not permitted.')
    if commit and (payload['confirm'] is not True or not isinstance(payload['preview_token'], str)
                   or len(payload['preview_token']) > 100):
        raise ValidationError('A matching preview token and explicit confirmation are required.')
    return oid, sorted(ids)


def plan(oid, ids, offering, rows):
    if offering is None:
        raise NotFoundError('Offering not found.')
    capacity, occupied = int(offering['capacity']), int(offering['occupied'])
    if capacity < 1 or occupied < 0:
        raise BusinessRuleError('Invalid offering capacity data.')
    lookup = {}
    for row in rows:
        sid = int(row['student_id'])
        if sid not in ids or sid in lookup:
            raise BusinessRuleError('Inconsistent roster data.')
        lookup[sid] = row
    results = []
    for sid in ids:
        row = lookup.get(sid)
        if row is None:
            state = 'NOT_FOUND'
        elif row.get('enrollment_status') is not None:
            state = 'EXISTING_ENROLLMENT'
        elif row.get('student_status') != 'ACTIVE' or row.get('account_status') != 'ACTIVE' or row.get('role') != 'STUDENT':
            state = 'INACTIVE_OR_INELIGIBLE'
        else:
            state = 'ELIGIBLE'
        item = {'student_id': sid, 'status': state}
        if row is not None and 'registration_policy' in row:
            item['registration_policy'] = row['registration_policy']
            if state == 'ELIGIBLE' and item['registration_policy']['policy_blockers']:
                item['status'] = 'REGISTRATION_POLICY_BLOCKED'
        results.append(item)
    blockers = []
    window = offering.get('window_status')
    revision = offering.get('registration_revision')
    if window not in {'UNRESTRICTED', 'BEFORE_OPEN', 'OPEN', 'CLOSED'} or type(revision) is not int or not 0 <= revision <= 9999999999:
        raise BusinessRuleError('Invalid registration policy data.')
    if window not in {'UNRESTRICTED', 'OPEN'}:
        blockers.append('REGISTRATION_WINDOW_CLOSED')
    if offering['offering_status'] != 'OPEN':
        blockers.append('OFFERING_NOT_OPEN')
    if any(x['status'] != 'ELIGIBLE' for x in results):
        blockers.append('INELIGIBLE_STUDENTS')
    if offering.get('waitlist_priority'):
        blockers.append('WAITLIST_PRIORITY')
    if occupied + len(ids) > capacity:
        blockers.append('INSUFFICIENT_CAPACITY')
    return {'offering_id': oid, 'offering_status': offering['offering_status'],
            'capacity': capacity, 'occupied': occupied, 'available': max(0, capacity-occupied),
            'registration_window_status': window, 'registration_revision': revision,
            'students': results, 'blockers': blockers, 'can_commit': not blockers}


def signature(secret, actor, stamp, preview):
    body = json.dumps(['phase38-enrollment-v1', actor, stamp, preview], sort_keys=True, separators=(',', ':'))
    return hmac.new(secret.encode('utf-8'), body.encode('utf-8'), hashlib.sha256).hexdigest()


def process(user, payload, repo, secret, *, commit=False, now=None):
    if getattr(user, 'role', None) != 'ADMIN' or not getattr(user, 'is_authenticated', False):
        raise PermissionDeniedError('Administrator permission required.')
    actor = positive_id(user.user_id)
    oid, ids = request_fields(payload, commit)
    now = int(time.time() if now is None else now)
    if not commit:
        offering, rows = repo.snapshot(oid, ids, lock=False)
        result = plan(oid, ids, offering, rows)
        result['preview_token'] = (str(now) + '.' + signature(secret, actor, now, result)) if result['can_commit'] else None
        result['read_only'] = True
        return result
    token = payload['preview_token']
    try:
        stamp_text, supplied = token.split('.')
        stamp = int(stamp_text)
        if str(stamp) != stamp_text or not re.fullmatch(r"[0-9a-f]{64}", supplied) or not 0 <= now-stamp <= PREVIEW_TTL:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValidationError('Preview expired or invalid; preview the batch again.') from None
    with repo.transaction():
        offering, rows = repo.snapshot(oid, ids, lock=True)
        result = plan(oid, ids, offering, rows)
        if not result['can_commit'] or not hmac.compare_digest(supplied, signature(secret, actor, stamp, result)):
            raise BusinessRuleError('Enrollment conditions changed or preview does not match; preview again.')
        for sid in ids:
            repo.enroll(sid, oid)
            repo.audit(actor, sid, oid)
    return {'offering_id': oid, 'enrolled_count': len(ids), 'student_ids': ids, 'read_only': False}
