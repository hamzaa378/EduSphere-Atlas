"""Read-only comparison of two versions of one student's assignment.
No grades, feedback, URLs, binary contents or answer keys in this projection.
"""
from core.constants import Roles
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from academics.registration_eligibility import ident
from .submission_content import MAX_TEXT_BYTES


def compare_versions(repo, role, student_id, instructor_id, assignment_id, first, second):
    if role not in (Roles.STUDENT, Roles.INSTRUCTOR):
        raise PermissionDeniedError('Role cannot compare submissions.')
    aid, first, second = map(ident, (assignment_id, first, second))
    if first == second:
        raise ValidationError('Select two different submission versions.')
    assignment = repo.get_assignment(aid)
    if not assignment:
        raise NotFoundError('Assignment not found.')
    own = None
    if role == Roles.STUDENT:
        own = ident(student_id)
        allowed = repo.student_has_assignment_offering(own, assignment['offering_id'])
    else:
        allowed = repo.instructor_owns_offering(ident(instructor_id), assignment['offering_id'])
    if not allowed:
        raise PermissionDeniedError('Assignment access denied.')
    rows = repo.get_comparison_versions(aid, first, second, own)
    if len(rows) != 2 or {r['submission_id'] for r in rows} != {first, second}:
        raise NotFoundError('Two comparable submission versions were not found.')
    if any(r['assignment_id'] != aid for r in rows) or rows[0]['student_id'] != rows[1]['student_id'] or (own is not None and rows[0]['student_id'] != own):
        raise NotFoundError('Two comparable submission versions were not found.')
    if rows[0]['submission_version'] == rows[1]['submission_version']:
        raise BusinessRuleError('Duplicate version records require review.')
    result = []
    for r in sorted(rows, key=lambda r:r['submission_version']):
        kind = r['submission_kind']
        if kind not in ('TEXT', 'CODE', 'FILE', 'LEGACY_URL'):
            raise BusinessRuleError('Unsupported stored submission format.')
        content = r.get('submission_text') if kind in ('TEXT','CODE') else None
        if kind in ('TEXT','CODE') and (not isinstance(content,str) or len(content.encode('utf-8')) > MAX_TEXT_BYTES):
            raise BusinessRuleError('Stored text is unavailable or exceeds the comparison limit.')
        result.append({'submission_id':r['submission_id'], 'version':r['submission_version'],
                       'submitted_at':r['submitted_at'], 'kind':kind,
                       'language':r.get('source_language') if kind=='CODE' else None,
                       'file_name':r.get('submission_file_name') if kind=='FILE' else None,
                       'text':content})
    return {'assignment_id':aid, 'versions':result, 'read_only':True}
