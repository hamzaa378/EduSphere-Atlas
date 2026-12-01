"""Phase 3: scoped schedule, course intelligence and non-punitive quiz audit.

Only approved SQL reads are issued. The response contains no answer keys,
question configuration, hidden coding tests or student submission contents.
Migration 11/12/13 do not need changes for these queries, but the full
Phase 3 app expects them once the final release is deployed.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings

from core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from database.query import fetch_all, fetch_one
from database.schema import object_name

MAX_SCHEDULE_ITEMS = 250
MAX_AUDIT_ATTEMPTS = 100


def _positive_id(value, field='offering_id'):
    if isinstance(value, bool) or value is None or not str(value).isdigit():
        raise ValidationError(f'{field} must be a positive integer.')
    number = int(value)
    if number < 1 or number > 2_147_483_647:
        raise ValidationError(f'{field} is out of range.')
    return number


def _access(principal, offering_id):
    """Fail closed before reporting even aggregate counts for a course."""
    offering_id = _positive_id(offering_id)
    existence = fetch_one(
        f'SELECT OFFERING_ID FROM {object_name("COURSE_OFFERING")} WHERE OFFERING_ID=?',
        (offering_id,),
    )
    if not existence:
        raise NotFoundError('Course offering not found.')
    if principal.role == 'ADMIN':
        return offering_id
    if principal.role == 'INSTRUCTOR':
        authorized = fetch_one(
            f'SELECT 1 AS OK FROM {object_name("OFFERING_INSTRUCTOR")} '
            'WHERE OFFERING_ID=? AND INSTRUCTOR_ID=?',
            (offering_id, int(principal.instructor_id or 0)),
        )
    elif principal.role == 'STUDENT':
        authorized = fetch_one(
            f'SELECT 1 AS OK FROM {object_name("ENROLLMENT")} '
            "WHERE OFFERING_ID=? AND STUDENT_ID=? AND ENROLLMENT_STATUS='ENROLLED'",
            (offering_id, int(principal.student_id or 0)),
        )
    else:
        authorized = None
    if not authorized:
        raise PermissionDeniedError('You cannot access this course offering.')
    return offering_id


def _course_ids(principal, offering_id=None):
    if offering_id not in (None, ''):
        return [_access(principal, offering_id)]
    if principal.role != 'STUDENT':
        raise ValidationError('offering_id is required for instructors and admins.')
    rows = fetch_all(
        f'SELECT DISTINCT OFFERING_ID FROM {object_name("ENROLLMENT")} '
        "WHERE STUDENT_ID=? AND ENROLLMENT_STATUS='ENROLLED' "
        'ORDER BY OFFERING_ID FETCH FIRST 101 ROWS ONLY',
        (int(principal.student_id or 0),),
    )
    return [int(r['offering_id']) for r in rows]


def _iso(value):
    if value is None:
        return None
    if hasattr(value, 'isoformat'):
        if isinstance(value, datetime):
            if value.tzinfo is None:
                value = value.replace(tzinfo=ZoneInfo(settings.TIME_ZONE))
            return value.isoformat(timespec='seconds')
        return value.isoformat()
    raise ValueError('Unexpected date/time from Oracle')


def _in_window(value, now=None):
    """Only show events actually within the 90-day schedule period.

    Important for quizzes: a close date may be upcoming even though its open
    date is months old, so both timestamps need separate checks.
    """
    if value is None:
        return False
    tz = ZoneInfo(settings.TIME_ZONE)
    instant = value if value.tzinfo else value.replace(tzinfo=tz)
    current = now or datetime.now(tz)
    return current - timedelta(days=1) <= instant <= current + timedelta(days=90)


def _schedule_entry(kind, identifier, title, when, offering_id, course_code,
                    all_day=False, is_practice=False):
    return {
        'id': f'{kind}:{int(identifier)}',
        'kind': kind,
        'title': str(title),
        'at': _iso(when),
        'all_day': bool(all_day),
        'is_practice': bool(is_practice),
        'offering_id': int(offering_id),
        'course_code': str(course_code),
    }


def _ranked_course_rows(rows, scope, limit):
    """Validate bounded SQL rank results, omitting each course's overflow sentinel."""
    allowed = set(scope)
    seen = set()
    kept = []
    overflow = False
    for row in rows:
        # Oracle NUMBER may arrive as an integral Decimal or float.
        # Do not silently truncate fractional values or accept boolean IDs.
        try:
            raw_oid, raw_rank = row['offering_id'], row['course_rank']
            oid, rank = int(raw_oid), int(raw_rank)
            if (isinstance(raw_oid, bool) or isinstance(raw_rank, bool)
                    or oid != raw_oid or rank != raw_rank
                    or not 1 <= oid <= 2147483647 or rank < 1):
                raise ValueError('Invalid rank or offering identity')
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValidationError('Inconsistent ranked course results.') from None
        if oid not in allowed or rank > limit + 1 or (oid, rank) in seen:
            raise ValidationError('Inconsistent ranked course results.')
        seen.add((oid, rank))
        if rank == limit + 1:
            overflow = True
        else:
            kept.append(row)
    return kept, overflow


def schedule(principal, offering_id=None):
    """Next 90 days, scoped by the authenticated user's course memberships.

    Batching database-authorized course IDs avoids per-course round trips.
    Partitioned ranks preserve the original per-course limits and sentinels.
    Only a small bounded result reaches the frontend; deadlines do not expose
    the hidden exam/quiz answer material or private feedback.
    """
    ids = _course_ids(principal, offering_id)
    events = []
    truncated = len(ids) > 100
    # Apply effective deadline before filtering, ordering or limiting.
    personal = principal.role == 'STUDENT' and bool(getattr(settings, 'EDU69_INSTITUTIONAL_ENABLED', False))
    scope = tuple(ids[:100])
    if not scope:
        return {'timezone': settings.TIME_ZONE, 'events': [], 'truncated': truncated}
    binds = ','.join('?' for _ in scope)
    now = datetime.now(ZoneInfo(settings.TIME_ZONE))
    due = 'a.DUE_DATE'
    joins = ''
    params = scope
    if personal:
        agg="MAX(CASE WHEN GRANT_STATE='GRANTED' THEN DUE_DATE END) KEEP (DENSE_RANK LAST ORDER BY REVISION)" if getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False) else 'MAX(DUE_DATE)'
        joins = f"LEFT JOIN (SELECT ASSIGNMENT_ID, {agg} AS GRANT_DUE FROM {object_name('EDU68_EXTENSION')} WHERE STUDENT_ID=? GROUP BY ASSIGNMENT_ID) dx ON dx.ASSIGNMENT_ID=a.ASSIGNMENT_ID"
        due = 'GREATEST(a.DUE_DATE,NVL(dx.GRANT_DUE,a.DUE_DATE))'
        params = (int(principal.student_id), *scope)
    assignments = fetch_all(f'''
        SELECT ranked.* FROM (
        SELECT a.ASSIGNMENT_ID, a.ASSIGNMENT_TITLE, {due} AS DUE_DATE, a.DUE_DATE AS CLASS_DUE_DATE,
               c.COURSE_CODE, COALESCE(gs.OFFERING_ID,a.OFFERING_ID) AS OFFERING_ID,
               CASE WHEN a.COMPONENT_ID IS NULL THEN 'Y' ELSE 'N' END AS IS_PRACTICE,
               ROW_NUMBER() OVER (PARTITION BY co.OFFERING_ID ORDER BY {due}, a.ASSIGNMENT_ID) AS COURSE_RANK
        FROM {object_name('ASSIGNMENT')} a
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        JOIN {object_name('COURSE_OFFERING')} co
             ON co.OFFERING_ID=COALESCE(gs.OFFERING_ID,a.OFFERING_ID)
        JOIN {object_name('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
        {joins}
        WHERE co.OFFERING_ID IN ({binds}) AND co.OFFERING_STATUS IN ('OPEN','PLANNED')
          AND {due} BETWEEN LOCALTIMESTAMP - INTERVAL '1' DAY
                               AND LOCALTIMESTAMP + INTERVAL '90' DAY
        ) ranked WHERE COURSE_RANK <= 151 ORDER BY OFFERING_ID, COURSE_RANK''', params)
    assignments, overflow = _ranked_course_rows(assignments, scope, 150)
    truncated |= overflow
    for r in assignments:
        event = _schedule_entry('ASSIGNMENT', r['assignment_id'],
            r['assignment_title'], r['due_date'], r['offering_id'],
            r['course_code'], is_practice=r['is_practice']=='Y')
        if personal:
            event['class_due_at'] = _iso(r['class_due_date'])
            event['individual_extension'] = r['due_date'] > r['class_due_date']
        events.append(event)

    quizzes = fetch_all(f'''
        SELECT ranked.* FROM (
        SELECT q.QUIZ_ID, q.QUIZ_TITLE, q.OPEN_AT, q.CLOSE_AT, c.COURSE_CODE,
               COALESCE(gs.OFFERING_ID,q.OFFERING_ID) AS OFFERING_ID,
               CASE WHEN q.COMPONENT_ID IS NULL THEN 'Y' ELSE 'N' END AS IS_PRACTICE,
               ROW_NUMBER() OVER (PARTITION BY co.OFFERING_ID ORDER BY NVL(q.CLOSE_AT,q.OPEN_AT), q.QUIZ_ID) AS COURSE_RANK
        FROM {object_name('QUIZ')} q
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        JOIN {object_name('COURSE_OFFERING')} co
             ON co.OFFERING_ID=COALESCE(gs.OFFERING_ID,q.OFFERING_ID)
        JOIN {object_name('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
        WHERE co.OFFERING_ID IN ({binds}) AND co.OFFERING_STATUS IN ('OPEN','PLANNED')
          AND (q.OPEN_AT BETWEEN LOCALTIMESTAMP - INTERVAL '1' DAY
                               AND LOCALTIMESTAMP + INTERVAL '90' DAY
            OR q.CLOSE_AT BETWEEN LOCALTIMESTAMP - INTERVAL '1' DAY
                               AND LOCALTIMESTAMP + INTERVAL '90' DAY)
        ) ranked WHERE COURSE_RANK <= 151 ORDER BY OFFERING_ID, COURSE_RANK''', scope)
    quizzes, overflow = _ranked_course_rows(quizzes, scope, 150)
    truncated |= overflow
    for r in quizzes:
        for field, kind in [('open_at','QUIZ_OPEN'),('close_at','QUIZ_CLOSE')]:
            if _in_window(r[field], now):
                events.append(_schedule_entry(kind, r['quiz_id'],r['quiz_title'],
                    r[field],r['offering_id'],r['course_code'],
                    is_practice=r['is_practice']=='Y'))

    exams = fetch_all(f'''
        SELECT ranked.* FROM (
        SELECT e.EXAM_ID, e.EXAM_TITLE, e.EXAM_DATE, e.START_TIME,
               c.COURSE_CODE, co.OFFERING_ID,
               ROW_NUMBER() OVER (PARTITION BY co.OFFERING_ID ORDER BY e.EXAM_DATE,e.EXAM_ID) AS COURSE_RANK
        FROM {object_name('EXAM')} e
        JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=e.COMPONENT_ID
        JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        JOIN {object_name('COURSE_OFFERING')} co ON co.OFFERING_ID=gs.OFFERING_ID
        JOIN {object_name('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
        WHERE co.OFFERING_ID IN ({binds}) AND co.OFFERING_STATUS IN ('OPEN','PLANNED')
          AND e.EXAM_DATE BETWEEN TRUNC(SYSDATE)-1 AND TRUNC(SYSDATE)+90
        ) ranked WHERE COURSE_RANK <= 151 ORDER BY OFFERING_ID, COURSE_RANK''', scope)
    exams, overflow = _ranked_course_rows(exams, scope, 150)
    truncated |= overflow
    for r in exams:
        exam_at = r['exam_date']
        has_time = bool(r['start_time'])
        if has_time:
            hour, minute = map(int, str(r['start_time']).split(':'))
            exam_at = datetime.combine(exam_at.date(), time(hour, minute))
        events.append(_schedule_entry('EXAM',r['exam_id'],r['exam_title'],
            exam_at,r['offering_id'],r['course_code'],all_day=not has_time))

    events.sort(key=lambda e: (e['at'], e['id']))
    return {'timezone': settings.TIME_ZONE, 'events': events[:MAX_SCHEDULE_ITEMS],
            'truncated': truncated or len(events) > MAX_SCHEDULE_ITEMS}


def offering_analytics(principal, offering_id):
    if principal.role not in ('INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Only course instructors and admins can view analytics.')
    oid = _access(principal, offering_id)

    enrollment = fetch_one(
        f'SELECT COUNT(*) AS TOTAL FROM {object_name("ENROLLMENT")} '
        "WHERE OFFERING_ID=? AND ENROLLMENT_STATUS='ENROLLED'", (oid,))

    assignment = fetch_one(f'''
        SELECT COUNT(DISTINCT a.ASSIGNMENT_ID) AS ASSIGNMENTS,
               COUNT(s.SUBMISSION_ID) AS SUBMISSION_VERSIONS,
               COUNT(DISTINCT s.STUDENT_ID) AS PARTICIPATING_STUDENTS
        FROM {object_name('ASSIGNMENT')} a
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        LEFT JOIN {object_name('ASSIGNMENT_SUBMISSION')} s
          ON s.ASSIGNMENT_ID=a.ASSIGNMENT_ID AND s.SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED')
        WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?''', (oid,))

    quiz = fetch_one(f'''
        SELECT COUNT(DISTINCT q.QUIZ_ID) AS QUIZZES,
               COUNT(DISTINCT CASE WHEN qa.SUBMITTED_AT IS NOT NULL THEN qa.ATTEMPT_ID END) AS SUBMITTED_ATTEMPTS,
               COUNT(DISTINCT CASE WHEN qa.SUBMITTED_AT IS NOT NULL AND g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS THEN qa.ATTEMPT_ID END) AS GRADED_ATTEMPTS,
               ROUND(AVG(CASE WHEN qa.SUBMITTED_AT IS NOT NULL AND g.MAX_MARKS > 0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS
                    THEN (g.FINAL_MARKS/g.MAX_MARKS)*100 END),2) AS AVG_ATTEMPT_PERCENT
        FROM {object_name('QUIZ')} q
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        LEFT JOIN {object_name('QUIZ_ATTEMPT')} qa ON qa.QUIZ_ID=q.QUIZ_ID
        LEFT JOIN {object_name('QUIZ_GRADING')} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID
            AND g.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')
        WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?''', (oid,))

    attendance = fetch_one(f'''
        SELECT COUNT(*) AS RECORDED,
               SUM(CASE WHEN a.ATTENDANCE_STATUS IN ('PRESENT','LATE') THEN 1 ELSE 0 END) AS ATTENDED,
               SUM(CASE WHEN a.ATTENDANCE_STATUS='ABSENT' THEN 1 ELSE 0 END) AS ABSENT
        FROM {object_name('ATTENDANCE')} a
        JOIN {object_name('CLASS_SESSION')} cs ON cs.SESSION_ID=a.SESSION_ID
        WHERE cs.OFFERING_ID=?''', (oid,))
    a, q, att = assignment or {}, quiz or {}, attendance or {}
    recorded = int(att.get('recorded') or 0)
    return {
        'offering_id': oid,
        'enrolled_students': int((enrollment or {}).get('total') or 0),
        'assignments': int(a.get('assignments') or 0),
        'submission_versions': int(a.get('submission_versions') or 0),
        'students_with_assignment_submissions': int(a.get('participating_students') or 0),
        'quizzes': int(q.get('quizzes') or 0),
        'submitted_quiz_attempts': int(q.get('submitted_attempts') or 0),
        'graded_quiz_attempts': int(q.get('graded_attempts') or 0),
        'average_quiz_attempt_percent': (float(q['avg_attempt_percent']) if q.get('avg_attempt_percent') is not None else None),
        'attendance_records': recorded,
        'attendance_present_or_late': int(att.get('attended') or 0),
        'attendance_absent': int(att.get('absent') or 0),
        'attendance_present_or_late_percent': (round(100 * int(att.get('attended') or 0)/recorded,2) if recorded else None),
        'definitions': {
            'average_quiz_attempt_percent': 'Mean of valid recorded scores for submitted attempts, including provisional marks and retakes.',
            'attendance_present_or_late_percent': 'Present or late / all recorded attendance rows; excused attendance is included in the denominator.',
            'submission_versions': 'Includes resubmissions, excluding drafts.',
            'official_grade_impact': 'Read-only; no STUDENT_MARK or GPA changes.',
        },
    }


def offering_integrity(principal, offering_id):
    if principal.role not in ('INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Only course instructors and admins can view quiz activity.')
    oid = _access(principal, offering_id)
    rows = fetch_all(f'''
        WITH recent_attempts AS (
            SELECT qa.ATTEMPT_ID, qa.ATTEMPT_NO, qa.STARTED_AT, qa.SUBMITTED_AT,
                   q.QUIZ_ID, q.QUIZ_TITLE, qa.STUDENT_ID
            FROM {object_name('QUIZ_ATTEMPT')} qa
            JOIN {object_name('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
            LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
            LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
            WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?
              AND qa.STARTED_AT >= LOCALTIMESTAMP - INTERVAL '90' DAY
            ORDER BY qa.STARTED_AT DESC, qa.ATTEMPT_ID DESC
            FETCH FIRST 100 ROWS ONLY
        )
        SELECT qa.ATTEMPT_ID, qa.ATTEMPT_NO, qa.STARTED_AT, qa.SUBMITTED_AT,
               qa.QUIZ_ID, qa.QUIZ_TITLE, su.USERNAME AS STUDENT_USERNAME,
               SUM(CASE WHEN al.ACTIVITY_TYPE='QUIZ_TAB_HIDDEN' THEN 1 ELSE 0 END) AS TAB_HIDDEN,
               SUM(CASE WHEN al.ACTIVITY_TYPE='QUIZ_PASTE_BLOCKED' THEN 1 ELSE 0 END) AS PASTE_BLOCKED,
               SUM(CASE WHEN al.ACTIVITY_TYPE='QUIZ_HEARTBEAT' THEN 1 ELSE 0 END) AS HEARTBEATS
        FROM recent_attempts qa
        JOIN {object_name('STUDENT')} s ON s.STUDENT_ID=qa.STUDENT_ID
        JOIN {object_name('LMS_USER')} su ON su.USER_ID=s.USER_ID
        LEFT JOIN {object_name('ACTIVITY_LOG')} al
          ON al.USER_ID=su.USER_ID
         AND al.ACTIVITY_TYPE IN ('QUIZ_TAB_HIDDEN','QUIZ_PASTE_BLOCKED','QUIZ_HEARTBEAT')
         AND al.ACTIVITY_DESCRIPTION LIKE 'attempt=' || TO_CHAR(qa.ATTEMPT_ID) || ';%'
        GROUP BY qa.ATTEMPT_ID, qa.ATTEMPT_NO, qa.STARTED_AT, qa.SUBMITTED_AT,
                 qa.QUIZ_ID, qa.QUIZ_TITLE, su.USERNAME
        ORDER BY qa.STARTED_AT DESC, qa.ATTEMPT_ID DESC''', (oid,))
    attempts = [{
        'attempt_id': int(r['attempt_id']),
        'quiz_id': int(r['quiz_id']),
        'quiz_title': r['quiz_title'],
        'student_username': r['student_username'],
        'attempt_no': int(r['attempt_no']),
        'started_at': _iso(r['started_at']),
        'submitted_at': _iso(r['submitted_at']),
        'tab_hidden': int(r['tab_hidden'] or 0),
        'paste_blocked': int(r['paste_blocked'] or 0),
        'heartbeats_received': int(r['heartbeats'] or 0),
    } for r in rows]
    return {'offering_id': oid, 'attempts': attempts,
        'limit': MAX_AUDIT_ATTEMPTS, 'window_days': 90,
        'note': ('Browser observations are incomplete and can be manipulated. '
                 'Do not use tab counts, paste blocks or heartbeats as automatic proof of misconduct.')}


# Phase 4: actionable, deterministic recommendations from *only* the learner's
# own enrollment and practice-activity participation. No grade predictions,
# unpublished scores, quiz answers, submitted source code, or hidden tests.
MAX_RECOMMENDED_COURSES = 12
MAX_RECOMMENDATIONS = 12


def practice_recommendations(principal, offering_id=None):
    if principal.role != 'STUDENT':
        raise PermissionDeniedError('Practice recommendations are available to students only.')
    scope = tuple(_course_ids(principal, offering_id)[:MAX_RECOMMENDED_COURSES])
    student_id = int(principal.student_id or 0)
    suggestions = []
    if scope:
        binds = ','.join('?' for _ in scope)
        quizzes = fetch_all(f'''
            SELECT ranked.* FROM (
            SELECT q.QUIZ_ID, q.QUIZ_TITLE, q.MAX_ATTEMPTS, q.CLOSE_AT,
                   c.COURSE_CODE, co.OFFERING_ID,
                   (SELECT COUNT(*) FROM {object_name('QUIZ_ATTEMPT')} qa
                    WHERE qa.QUIZ_ID=q.QUIZ_ID AND qa.STUDENT_ID=?
                      AND qa.SUBMITTED_AT IS NOT NULL) AS COMPLETED,
                   (SELECT COUNT(*) FROM {object_name('QUIZ_ATTEMPT')} qa
                    WHERE qa.QUIZ_ID=q.QUIZ_ID AND qa.STUDENT_ID=?
                      AND qa.SUBMITTED_AT IS NULL) AS STARTED,
                   ROW_NUMBER() OVER (PARTITION BY co.OFFERING_ID ORDER BY q.QUIZ_ID DESC) AS COURSE_RANK
            FROM {object_name('QUIZ')} q
            JOIN {object_name('COURSE_OFFERING')} co ON co.OFFERING_ID=q.OFFERING_ID
            JOIN {object_name('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
            WHERE q.COMPONENT_ID IS NULL AND q.OFFERING_ID IN ({binds})
              AND (q.OPEN_AT IS NULL OR q.OPEN_AT <= LOCALTIMESTAMP)
              AND (q.CLOSE_AT IS NULL OR q.CLOSE_AT >= LOCALTIMESTAMP)
            ) ranked WHERE COURSE_RANK <= 40 ORDER BY OFFERING_ID, COURSE_RANK''', (student_id,student_id,*scope))
        quizzes, _ = _ranked_course_rows(quizzes, scope, 40)
        for q in quizzes:
            done = int(q.get('completed') or 0)
            started = int(q.get('started') or 0)
            max_attempts = int(q.get('max_attempts') or 0)
            if done >= max_attempts or max_attempts <= 0:
                continue
            action = 'Resume your pending practice quiz' if started else (
                'Try this practice quiz' if not done else 'Optional practice retake')
            suggestions.append({
                'type': 'QUIZ', 'id': int(q['quiz_id']), 'offering_id': int(q['offering_id']),
                'course_code': str(q['course_code']), 'title': str(q['quiz_title']),
                'reason': action, 'attempts_used': done,
                'due_at': _iso(q.get('close_at')),
                'priority': 0 if started else (1 if not done else 3),
            })
        personal = bool(getattr(settings, 'EDU69_INSTITUTIONAL_ENABLED', False))
        due = 'a.DUE_DATE'
        joins = ''
        params = (student_id,*scope)
        if personal:
            agg="MAX(CASE WHEN GRANT_STATE='GRANTED' THEN DUE_DATE END) KEEP (DENSE_RANK LAST ORDER BY REVISION)" if getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False) else 'MAX(DUE_DATE)'
            joins = f"LEFT JOIN (SELECT ASSIGNMENT_ID,{agg} AS GRANT_DUE FROM {object_name('EDU68_EXTENSION')} WHERE STUDENT_ID=? GROUP BY ASSIGNMENT_ID) dx ON dx.ASSIGNMENT_ID=a.ASSIGNMENT_ID"
            due = 'GREATEST(a.DUE_DATE,NVL(dx.GRANT_DUE,a.DUE_DATE))'
            params = (student_id,student_id,*scope)
        assignments = fetch_all(f'''
            SELECT ranked.* FROM (
            SELECT a.ASSIGNMENT_ID, a.ASSIGNMENT_TITLE, {due} AS DUE_DATE,
                   c.COURSE_CODE, co.OFFERING_ID,
                   (SELECT COUNT(*) FROM {object_name('ASSIGNMENT_SUBMISSION')} s
                    WHERE s.ASSIGNMENT_ID=a.ASSIGNMENT_ID AND s.STUDENT_ID=?
                      AND s.SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED')) AS SUBMISSIONS,
                   ROW_NUMBER() OVER (PARTITION BY co.OFFERING_ID ORDER BY {due} NULLS LAST,a.ASSIGNMENT_ID) AS COURSE_RANK
            FROM {object_name('ASSIGNMENT')} a
            JOIN {object_name('COURSE_OFFERING')} co ON co.OFFERING_ID=a.OFFERING_ID
            JOIN {object_name('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
            {joins}
            WHERE a.COMPONENT_ID IS NULL AND a.OFFERING_ID IN ({binds})
              AND ({due} IS NULL OR {due} >= LOCALTIMESTAMP)
            ) ranked WHERE COURSE_RANK <= 40 ORDER BY OFFERING_ID, COURSE_RANK''', params)
        assignments, _ = _ranked_course_rows(assignments, scope, 40)
        for a in assignments:
            if int(a.get('submissions') or 0):
                continue  # Avoid suggesting a completed assignment as missing.
            suggestions.append({
                'type': 'ASSIGNMENT', 'id': int(a['assignment_id']), 'offering_id': int(a['offering_id']),
                'course_code': str(a['course_code']), 'title': str(a['assignment_title']),
                'reason': 'Practice assignment not yet submitted',
                'due_at': _iso(a.get('due_date')), 'priority': 2,
            })
    suggestions.sort(key=lambda item: (item['priority'], item['due_at'] or '9999', item['offering_id'], item['id']))
    return {
        'recommendations': [{k:v for k,v in item.items() if k!='priority'} for item in suggestions[:MAX_RECOMMENDATIONS]],
        'limit': MAX_RECOMMENDATIONS,
        'note': 'Suggested from your own enrolled courses and submission activity. No predictions or official grade changes.'
    }


# Phase 6: weekly instructor trends and question-type diagnostics. Read-only.
# These are group-level trends, never student-level predictions. Question types
# are NOT academic topics; the UI labels them accordingly.
def offering_learning_trends(principal, offering_id):
    if principal.role not in ('INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Only assigned instructors and admins can view course trends.')
    oid = _access(principal, offering_id)
    attempts = fetch_all(f'''
        SELECT TO_CHAR(qa.SUBMITTED_AT,'IYYY-IW') AS WEEK_KEY,
               CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END AS QUIZ_KIND,
               COUNT(DISTINCT qa.ATTEMPT_ID) AS SUBMITTED_ATTEMPTS,
               COUNT(DISTINCT CASE WHEN g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS THEN qa.ATTEMPT_ID END) AS SCORED_ATTEMPTS,
               ROUND(AVG(CASE WHEN g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS THEN 100*g.FINAL_MARKS/g.MAX_MARKS END),2) AS MEAN_PERCENT
        FROM {object_name('QUIZ_ATTEMPT')} qa
        JOIN {object_name('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        LEFT JOIN {object_name('QUIZ_GRADING')} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID
            AND g.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')
        WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?
          AND qa.SUBMITTED_AT>=LOCALTIMESTAMP-INTERVAL '84' DAY
          AND qa.SUBMITTED_AT<=LOCALTIMESTAMP
        GROUP BY TO_CHAR(qa.SUBMITTED_AT,'IYYY-IW'),
                 CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END
        ORDER BY WEEK_KEY, QUIZ_KIND
        FETCH FIRST 26 ROWS ONLY
    ''', (oid,))
    question_types = fetch_all(f'''
        SELECT qt.QUESTION_TYPE, COUNT(gq.QUESTION_ID) AS GRADED_RESPONSES,
               ROUND(AVG(100*gq.MARKS_AWARDED/gq.MAX_MARKS),2) AS MEAN_PERCENT
        FROM {object_name('QUIZ_QUESTION_GRADE')} gq
        JOIN {object_name('QUIZ_GRADING')} grading ON grading.GRADING_ID=gq.GRADING_ID
        JOIN {object_name('QUIZ_ATTEMPT')} qa ON qa.ATTEMPT_ID=grading.ATTEMPT_ID
        JOIN {object_name('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
        JOIN {object_name('QUESTION')} qt ON qt.QUESTION_ID=gq.QUESTION_ID
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?
          AND qa.SUBMITTED_AT>=LOCALTIMESTAMP-INTERVAL '84' DAY
          AND qa.SUBMITTED_AT<=LOCALTIMESTAMP
          AND grading.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')
          AND gq.MAX_MARKS>0 AND gq.MARKS_AWARDED BETWEEN 0 AND gq.MAX_MARKS
        GROUP BY qt.QUESTION_TYPE
        ORDER BY GRADED_RESPONSES DESC FETCH FIRST 12 ROWS ONLY
    ''', (oid,))
    return {
        'offering_id': oid, 'window_days': 84,
        'weekly_attempts': [{
            'week': str(r['week_key']), 'kind': str(r['quiz_kind']),
            'submitted_attempts': int(r['submitted_attempts'] or 0),
            'scored_attempts': int(r['scored_attempts'] or 0),
            'mean_percent': float(r['mean_percent']) if r.get('mean_percent') is not None else None,
        } for r in attempts],
        'question_types': [{
            'question_type': str(r['question_type']),
            'graded_responses': int(r['graded_responses'] or 0),
            'mean_percent': float(r['mean_percent']) if r.get('mean_percent') is not None else None,
        } for r in question_types],
        'definitions': {
            'week': 'ISO week; 84-day trailing window, ordered oldest to newest.',
            'mean_percent': 'Mean of valid recorded scored attempt/response percentages, including provisional marks; not official student GPA.',
            'question_types': 'Question format categories, NOT academic-topic mastery.',
            'retakes': 'Each submitted attempt is counted separately; not unique students.',
        },
        'official_marks_updated': False,
    }


def offering_topic_mastery(principal, offering_id):
    """Phase 7: actual instructor-tagged academic topics, not question formats.

    Instructors: anonymous offering-level aggregates; no answer keys.
    Students: only *their own*, RELEASED, closed practice scores. This stricter
    visibility rule deliberately excludes unpublished/pre-close attempt scores.
    Neither path writes marks or returns raw answers.
    """
    oid = _access(principal, offering_id)
    if principal.role not in ('STUDENT', 'INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Course topic report is unavailable.')
    is_student = principal.role == 'STUDENT'
    where = ["COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?",
             "qa.SUBMITTED_AT IS NOT NULL", "qt.TOPIC_TAG IS NOT NULL",
             "g.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')",
             "qqg.MAX_MARKS>0 AND qqg.MARKS_AWARDED BETWEEN 0 AND qqg.MAX_MARKS"]
    params = [oid]
    if is_student:
        where += ["qa.STUDENT_ID=?", "q.COMPONENT_ID IS NULL",
                  "q.ALLOW_MARK_VIEW='Y'", "g.GRADING_STATUS='RELEASED'",
                  "q.CLOSE_AT IS NOT NULL AND q.CLOSE_AT<=LOCALTIMESTAMP"]
        params.append(int(principal.student_id or 0))
    results = fetch_all(f'''
        SELECT qt.TOPIC_TAG AS TOPIC,
               CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END AS KIND,
               COUNT(*) AS SCORED_RESPONSES,
               COUNT(DISTINCT qa.STUDENT_ID) AS STUDENT_COUNT,
               ROUND(AVG(CASE WHEN qqg.MAX_MARKS>0
                   THEN 100*qqg.MARKS_AWARDED/qqg.MAX_MARKS END),2) AS MEAN_PERCENT
        FROM {object_name('QUIZ_QUESTION_GRADE')} qqg
        JOIN {object_name('QUIZ_GRADING')} g ON g.GRADING_ID=qqg.GRADING_ID
        JOIN {object_name('QUIZ_ATTEMPT')} qa ON qa.ATTEMPT_ID=g.ATTEMPT_ID
        JOIN {object_name('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
        JOIN {object_name('QUESTION')} qt ON qt.QUESTION_ID=qqg.QUESTION_ID
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        WHERE {' AND '.join(where)}
        GROUP BY qt.TOPIC_TAG, CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END
        ORDER BY SCORED_RESPONSES DESC, TOPIC
        FETCH FIRST 100 ROWS ONLY
    ''', tuple(params))
    topics = []
    for row in results:
        score = float(row['mean_percent']) if row.get('mean_percent') is not None else None
        count = int(row.get('scored_responses') or 0)
        topics.append({
            'topic': str(row['topic']), 'kind': str(row['kind']),
            'responses': count,
            'students': None if is_student else int(row.get('student_count') or 0),
            'mean_percent': score,
            'guidance': 'More practice recommended' if score is not None and score<70 and count>=2
                else ('Insufficient evidence' if count<2 else 'On track'),
        })
    recommended_quizzes=[]
    weak_topics=[entry['topic'] for entry in topics
                 if is_student and entry['guidance']=='More practice recommended'][:5]
    if weak_topics:
        placeholders=','.join('?' for _ in weak_topics)
        suggestions=fetch_all(f'''
            SELECT DISTINCT qt.TOPIC_TAG AS TOPIC, q.QUIZ_ID, q.QUIZ_TITLE
            FROM {object_name('QUIZ')} q
            JOIN {object_name('QUIZ_QUESTION')} qq ON qq.QUIZ_ID=q.QUIZ_ID
            JOIN {object_name('QUESTION')} qt ON qt.QUESTION_ID=qq.QUESTION_ID
            WHERE q.COMPONENT_ID IS NULL AND q.OFFERING_ID=?
              AND qt.TOPIC_TAG IN ({placeholders})
              AND (q.OPEN_AT IS NULL OR q.OPEN_AT<=LOCALTIMESTAMP)
              AND (q.CLOSE_AT IS NULL OR q.CLOSE_AT>=LOCALTIMESTAMP)
              AND (SELECT COUNT(*) FROM {object_name('QUIZ_ATTEMPT')} qa
                   WHERE qa.QUIZ_ID=q.QUIZ_ID AND qa.STUDENT_ID=?)<q.MAX_ATTEMPTS
            ORDER BY q.QUIZ_ID DESC FETCH FIRST 20 ROWS ONLY''',
            (oid,*weak_topics,int(principal.student_id or 0)))
        recommended_quizzes=[{'quiz_id':int(r['quiz_id']),'title':str(r['quiz_title']),
                              'topic':str(r['topic']), 'offering_id':oid}
                             for r in suggestions[:8]]
    return {
        'offering_id':oid, 'topics':topics,
        'recommended_quizzes':recommended_quizzes,
        'scope':'PRIVATE_RELEASED_PRACTICE' if is_student else 'INSTRUCTOR_AGGREGATE',
        'definitions': {
            'topics':'Academic topics are explicitly tagged by instructors; untagged questions are excluded.',
            'samples':'Responses include retakes; two responses do not necessarily mean two students.',
            'student_visibility':'Private student topics show only released practice grades from closed quizzes.',
            'grade_impact':'Read-only, never updates official marks or GPA.',
        },
    }


# Phase 10: longitudinal, privacy-bounded topic progress (read-only).
# Students receive only their own released, closed practice question marks.
# For instructors, cohorts of fewer than 3 learners have their mean suppressed.
def offering_topic_trajectory(principal, offering_id):
    oid = _access(principal, offering_id)
    if principal.role not in ('INSTRUCTOR','ADMIN','STUDENT'):
        raise PermissionDeniedError('Topic learning trajectory is not available to this role.')
    is_student = principal.role == 'STUDENT'
    conditions = ["COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?",
                  "qa.SUBMITTED_AT >= LOCALTIMESTAMP - INTERVAL '84' DAY",
                  "qa.SUBMITTED_AT<=LOCALTIMESTAMP", "qt.TOPIC_TAG IS NOT NULL",
                  "g.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')",
                  "qqg.MAX_MARKS>0 AND qqg.MARKS_AWARDED BETWEEN 0 AND qqg.MAX_MARKS"]
    params = [oid]
    if is_student:
        conditions.extend(["qa.STUDENT_ID=?", "q.COMPONENT_ID IS NULL",
                           "q.ALLOW_MARK_VIEW='Y'", "g.GRADING_STATUS='RELEASED'",
                           "q.CLOSE_AT IS NOT NULL AND q.CLOSE_AT<=LOCALTIMESTAMP"])
        params.append(int(principal.student_id or 0))
    rows = fetch_all(f'''
        SELECT qt.TOPIC_TAG AS TOPIC,
               TO_CHAR(qa.SUBMITTED_AT,'IYYY-IW') AS WEEK_KEY,
               CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END AS KIND,
               COUNT(*) AS RESPONSE_COUNT,
               COUNT(DISTINCT qa.STUDENT_ID) AS STUDENT_COUNT,
               ROUND(AVG(CASE WHEN qqg.MAX_MARKS > 0
                   THEN 100*qqg.MARKS_AWARDED/qqg.MAX_MARKS END), 2) AS MEAN_PERCENT
        FROM {object_name('QUIZ_QUESTION_GRADE')} qqg
        JOIN {object_name('QUIZ_GRADING')} g ON g.GRADING_ID=qqg.GRADING_ID
        JOIN {object_name('QUIZ_ATTEMPT')} qa ON qa.ATTEMPT_ID=g.ATTEMPT_ID
        JOIN {object_name('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
        JOIN {object_name('QUESTION')} qt ON qt.QUESTION_ID=qqg.QUESTION_ID
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        WHERE {' AND '.join(conditions)}
        GROUP BY qt.TOPIC_TAG, TO_CHAR(qa.SUBMITTED_AT,'IYYY-IW'),
                 CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END
        ORDER BY WEEK_KEY, TOPIC, KIND
        FETCH FIRST 251 ROWS ONLY
    ''',tuple(params))
    result=[]
    for row in rows[:250]:
        learners=int(row.get('student_count') or 0)
        suppressed = not is_student and learners < 3
        result.append({
            'topic':str(row['topic']), 'week':str(row['week_key']),
            'kind':str(row['kind']), 'responses':int(row.get('response_count') or 0),
            'students':None if is_student or suppressed else learners,
            'mean_percent':None if suppressed or row.get('mean_percent') is None
                            else float(row['mean_percent']),
            'suppressed':suppressed,
        })
    return {'offering_id':oid,'window_days':84,'rows':result,'truncated':len(rows)>250,
            'scope':'PRIVATE_RELEASED_PRACTICE' if is_student else 'INSTRUCTOR_COHORT',
            'note':('Read-only weekly topic averages; retakes count separately. '
                    'Instructor aggregates are hidden for fewer than three students. '
                    'Student data includes only released closed practice quizzes. '
                    'No effect on official marks or GPA.')}
