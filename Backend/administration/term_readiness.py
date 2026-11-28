"""Read-only institutional assessment readiness; no learner records or scores."""
from decimal import Decimal, InvalidOperation
from core.exceptions import PermissionDeniedError, BusinessRuleError
from .bulk_enrollment import positive_id

MAX_OFFERINGS = 500


def project_readiness(rows):
    if len(rows) > MAX_OFFERINGS:
        raise BusinessRuleError('Too many offerings; choose a smaller reporting scope.')
    results = []
    seen = set()
    for r in rows:
        oid = positive_id(int(r['offering_id']))
        if oid in seen:
            raise BusinessRuleError('Duplicate offering in readiness inventory.')
        seen.add(oid)
        try:
            weight = Decimal(str(r['weight_total']))
            components, missing, instructors = (int(r[k]) for k in ('component_count', 'missing_activity_count', 'instructor_count'))
        except (KeyError, ValueError, TypeError, InvalidOperation) as exc:
            raise BusinessRuleError('Invalid readiness aggregate.') from exc
        if not weight.is_finite() or not 0 <= weight <= 100*components or min(components, missing, instructors) < 0 or missing > components:
            raise BusinessRuleError('Inconsistent readiness aggregate.')
        flags = []
        if not instructors: flags.append('NO_INSTRUCTOR')
        if not components: flags.append('NO_GRADING_COMPONENTS')
        elif weight != 100: flags.append('WEIGHT_NOT_100')
        if missing: flags.append('MISSING_LINKED_ACTIVITY')
        results.append({'offering_id': oid, 'course_code': str(r['course_code'])[:30],
                        'section_code': str(r['section_code'])[:20], 'offering_status': r['offering_status'],
                        'component_count': components, 'weight_total': str(weight), 'missing_activity_count': missing,
                        'instructor_count': instructors, 'findings': flags})
    return {'offering_count': len(results), 'flagged_count': sum(bool(r['findings']) for r in results),
            'offerings': results, 'read_only': True,
            'limitations': 'Configuration checks only, not exam fairness, grade completeness, publication or accreditation.'}


def term_readiness(user, semester_id, repository):
    if getattr(user, 'role', None) != 'ADMIN' or not getattr(user, 'is_authenticated', False):
        raise PermissionDeniedError('Administrator permission required.')
    semester_id = positive_id(semester_id)
    return {'semester_id': semester_id, **project_readiness(repository(semester_id))}
