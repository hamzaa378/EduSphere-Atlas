"""Student-only submission evidence for an already authorized, bounded schedule.
No marks, feedback, answers, completion certification or database writes.
"""
from core.exceptions import PermissionDeniedError, ValidationError
from database.query import fetch_all
from database.schema import object_name


def enrich_student_schedule(principal, report):
    if principal.role != 'STUDENT' or not principal.student_id:
        raise PermissionDeniedError('Student schedule required.')
    events = report['events']
    if len(events) > 250:
        raise ValidationError('Schedule exceeds supported size.')
    ids = {'ASSIGNMENT': set(), 'QUIZ': set()}
    for event in events:
        kind = event['kind']
        if kind == 'EXAM':
            continue
        family = 'ASSIGNMENT' if kind == 'ASSIGNMENT' else 'QUIZ'
        prefix, identifier = event['id'].split(':', 1)
        if prefix != kind or kind not in ('ASSIGNMENT','QUIZ_OPEN','QUIZ_CLOSE') or not identifier.isascii() or not identifier.isdigit() or not 1 <= int(identifier) <= 2147483647:
            raise ValidationError('Invalid scheduled activity.')
        ids[family].add(int(identifier))
    states = {}
    for family, values in ids.items():
        if not values:
            continue
        ordered = sorted(values)
        binds = ','.join('?' for _ in ordered)
        if family == 'ASSIGNMENT':
            sql = f'''SELECT ASSIGNMENT_ID AS ACTIVITY_ID,
                MAX(CASE WHEN SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED') THEN 1 ELSE 0 END) AS HAS_SUBMITTED,
                MAX(CASE WHEN SUBMISSION_STATUS='DRAFT' THEN 1 ELSE 0 END) AS HAS_OPEN
                FROM {object_name('ASSIGNMENT_SUBMISSION')}
                WHERE STUDENT_ID=? AND ASSIGNMENT_ID IN ({binds}) GROUP BY ASSIGNMENT_ID'''
        else:
            sql = f'''SELECT QUIZ_ID AS ACTIVITY_ID,
                MAX(CASE WHEN SUBMITTED_AT IS NOT NULL THEN 1 ELSE 0 END) AS HAS_SUBMITTED,
                MAX(CASE WHEN SUBMITTED_AT IS NULL THEN 1 ELSE 0 END) AS HAS_OPEN
                FROM {object_name('QUIZ_ATTEMPT')}
                WHERE STUDENT_ID=? AND QUIZ_ID IN ({binds}) GROUP BY QUIZ_ID'''
        for row in fetch_all(sql, (int(principal.student_id), *ordered)):
            key = (family, int(row['activity_id']))
            if key in states or key[1] not in values or row['has_submitted'] not in (0,1) or row['has_open'] not in (0,1):
                raise ValidationError('Inconsistent activity status.')
            states[key] = 'SUBMISSION_RECORDED' if row['has_submitted'] else 'STARTED_OR_DRAFT' if row['has_open'] else 'NO_SUBMISSION_RECORDED'
    enriched = []
    for event in events:
        kind = event['kind']
        status = 'SCHEDULE_ONLY' if kind == 'EXAM' else states.get(('ASSIGNMENT' if kind == 'ASSIGNMENT' else 'QUIZ', int(event['id'].split(':')[1])), 'NO_SUBMISSION_RECORDED')
        enriched.append({**event, 'progress':status})
    return {**report, 'events':enriched, 'progress_note':'Submission evidence only; not official completion, grade or eligibility.'}
