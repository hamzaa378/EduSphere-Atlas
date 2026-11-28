"""Read-only attendance coverage, not official attendance or a disciplinary decision."""
from decimal import Decimal
from math import isfinite
from academics.registration_eligibility import ident
from core.exceptions import PermissionDeniedError, NotFoundError, BusinessRuleError

MAX_ROWS = 500
STATUSES = ('present', 'absent', 'late', 'excused')


def number(value):
    # Oracle ODBC may expose NUMBER (including identity columns and COUNT)
    # as float. All integers in this bounded range are exactly representable.
    # Never truncate fractions or accept strings/bools/null from the driver.
    if (isinstance(value, bool) or not isinstance(value, (int, Decimal, float))
            or (isinstance(value, Decimal) and not value.is_finite())
            or (isinstance(value, float) and not isfinite(value))
            or not 0 <= value <= 2147483647 or int(value) != value):
        raise BusinessRuleError('Invalid attendance report counts.')
    return int(value)


def build_report(offering_id, rows):
    if len(rows) > MAX_ROWS:
        raise BusinessRuleError('Attendance review exceeds 500 enrollments; no partial report returned.')
    result, seen = [], set()
    totals = dict.fromkeys(('expected', 'recorded', 'missing', *STATUSES), 0)
    for row in rows:
        eid, sid = number(row['enrollment_id']), number(row['student_id'])
        if not eid or not sid or eid in seen or any(r['student_id'] == sid for r in result):
            raise BusinessRuleError('Inconsistent attendance roster.')
        seen.add(eid)
        counts = {k: number(row[k]) for k in ('expected', 'recorded', *STATUSES)}
        if counts['recorded'] != sum(counts[k] for k in STATUSES) or counts['recorded'] > counts['expected']:
            raise BusinessRuleError('Inconsistent attendance totals.')
        counts['missing'] = counts['expected'] - counts['recorded']
        # Report rate is scoped to the selected historical window, not FN_ATTENDANCE_PCT.
        rate = round(100 * (counts['present'] + counts['late']) / counts['recorded'], 2) if counts['recorded'] else None
        result.append({'enrollment_id':eid, 'student_id':sid, 'student_name':str(row['student_name']),
                       'admission_no':str(row['admission_no']), **counts, 'observed_rate':rate})
        for k in totals: totals[k] += counts[k]
    return {'offering_id':offering_id, 'students':result, 'totals':totals,
            'window':'Sessions before today (Oracle clock), on or after enrollment date; current enrolled/completed roster only.',
            'rate_rule':'Present + Late / all recorded statuses, including Excused; missing excluded. Advisory only.'}


def review(user, offering_id, repo):
    role = getattr(user, 'role', None)
    if not getattr(user, 'is_authenticated', False) or role not in ('ADMIN','INSTRUCTOR'):
        raise PermissionDeniedError('Attendance review requires staff access.')
    oid = ident(offering_id)
    iid = ident(user.instructor_id) if role == 'INSTRUCTOR' else None
    if not repo.authorized(oid, iid):
        raise NotFoundError('Class not available for attendance review.')
    return build_report(oid, repo.rows(oid, iid))
