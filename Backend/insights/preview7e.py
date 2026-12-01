"""Course-level recorded assignment judge outcomes, not inferred failure types."""
from core.exceptions import BusinessRuleError, PermissionDeniedError
from database.query import fetch_all
from database.schema import object_name as t
from .services import _access


def _nonnegative_count(value):
    try:
        number = int(value)
    except (ValueError, TypeError, OverflowError):
        raise BusinessRuleError('Invalid analytics count.') from None
    if isinstance(value, bool) or number != value or number < 0:
        raise BusinessRuleError('Invalid analytics count.')
    return number


def _outcomes(rows, dimension, limit):
    result = []
    for row in rows[:limit]:
        counts = [_nonnegative_count(row[key]) for key in ('versions', 'learners', 'graded', 'compile_error', 'unclassified')]
        versions, learners, graded, errors, unknown = counts
        if not versions or not 0 < learners <= versions or graded + errors + unknown != versions:
            raise BusinessRuleError('Inconsistent programming outcome counts.')
        if row['kind'] not in ('GRADED', 'PRACTICE'):
            raise BusinessRuleError('Invalid programming outcome scope.')
        hidden = learners < 3
        recorded = graded + errors
        result.append({dimension: str(row['bucket']), 'kind': row['kind'],
                       'versions': versions, 'suppressed': hidden,
                       'graded': None if hidden else graded,
                       'compile_error': None if hidden else errors,
                       'unclassified': None if hidden else unknown,
                       'compile_error_percent': None if hidden or not recorded else round(100*errors/recorded, 2)})
    return result


def programming_report(principal, offering_id):
    if principal.role not in ('INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Only assigned instructors and admins can view programming analytics.')
    oid = _access(principal, offering_id)
    # Historical submitted versions, not unique attempts or current roster. No source,
    # feedback, hidden tests, names, grades, or arbitrary SQL parameters are exposed.
    base = f'''
        WITH scoped AS (
            SELECT s.STUDENT_ID,s.SUBMITTED_AT,s.SOURCE_LANGUAGE,s.JUDGE_STATUS,
                CASE WHEN a.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END AS KIND
            FROM {t('ASSIGNMENT_SUBMISSION')} s
            JOIN {t('ASSIGNMENT')} a ON a.ASSIGNMENT_ID=s.ASSIGNMENT_ID
            LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
            LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
            WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?
                AND s.SUBMISSION_KIND='CODE'
                AND s.SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED')
                AND s.SUBMITTED_AT>=LOCALTIMESTAMP-INTERVAL '84' DAY
                AND s.SUBMITTED_AT<=LOCALTIMESTAMP
        )
    '''
    def grouped(expression, limit):
        # Expressions and limits are internal constants only.
        return fetch_all(base + f'''
            SELECT {expression} AS BUCKET,KIND,COUNT(*) AS VERSIONS,
                COUNT(DISTINCT STUDENT_ID) AS LEARNERS,
                SUM(CASE WHEN JUDGE_STATUS='GRADED' THEN 1 ELSE 0 END) AS GRADED,
                SUM(CASE WHEN JUDGE_STATUS='COMPILE_ERROR' THEN 1 ELSE 0 END) AS COMPILE_ERROR,
                SUM(CASE WHEN JUDGE_STATUS IN ('GRADED','COMPILE_ERROR') THEN 0 ELSE 1 END) AS UNCLASSIFIED
            FROM scoped GROUP BY {expression},KIND
            ORDER BY BUCKET,KIND FETCH FIRST {limit+1} ROWS ONLY''', (oid,))
    weekly = grouped("TO_CHAR(SUBMITTED_AT,'IYYY-IW')", 26)
    languages = grouped("COALESCE(LOWER(SOURCE_LANGUAGE),'unknown')", 100)
    return {'offering_id': oid, 'window_days': 84,
            'weekly': _outcomes(weekly, 'week', 26),
            'languages': _outcomes(languages, 'language', 100),
            'truncated': {'weekly': len(weekly)>26, 'languages': len(languages)>100},
            'note': ('Submitted code assignment versions in the trailing 84 days, including resubmissions and historical enrollments. '
                     'GRADED is a recorded judge status, not proof of correct output or successful runtime. '
                     'Compilation-error rate divides recorded COMPILE_ERROR versions by GRADED plus COMPILE_ERROR versions; unclassified versions are excluded. '
                     'Outcome statistics are hidden for groups with fewer than three distinct learners; this is limited small-group suppression, not a privacy guarantee. '
                     'No scratch runs, quiz code outcomes, runtime-error categories or official grade changes.')}


def private_practice_history(principal, offering_id):
    """Own visible practice quiz totals, including untagged questions, by week."""
    if principal.role != 'STUDENT':
        raise PermissionDeniedError('Private practice history is available only to students.')
    oid = _access(principal, offering_id)
    rows = fetch_all(f'''
        SELECT TO_CHAR(qa.SUBMITTED_AT,'IYYY-IW') AS WEEK_KEY,
            COUNT(*) AS VISIBLE_ATTEMPTS,
            COUNT(CASE WHEN g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS THEN 1 END) AS SCORED,
            ROUND(AVG(CASE WHEN g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS
                THEN 100*g.FINAL_MARKS/g.MAX_MARKS END),2) AS MEAN_PERCENT,
            ROUND(MAX(CASE WHEN g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS
                THEN 100*g.FINAL_MARKS/g.MAX_MARKS END),2) AS BEST_PERCENT
        FROM {t('QUIZ_ATTEMPT')} qa
        JOIN {t('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
        JOIN {t('QUIZ_GRADING')} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID
        WHERE q.OFFERING_ID=? AND qa.STUDENT_ID=? AND q.COMPONENT_ID IS NULL
            AND q.ALLOW_MARK_VIEW='Y' AND g.GRADING_STATUS='RELEASED'
            AND q.CLOSE_AT IS NOT NULL AND q.CLOSE_AT<=LOCALTIMESTAMP
            AND qa.SUBMITTED_AT>=LOCALTIMESTAMP-INTERVAL '84' DAY
            AND qa.SUBMITTED_AT<=LOCALTIMESTAMP
        GROUP BY TO_CHAR(qa.SUBMITTED_AT,'IYYY-IW')
        ORDER BY WEEK_KEY FETCH FIRST 14 ROWS ONLY''', (oid, int(principal.student_id)))
    projected = []
    for row in rows[:13]:
        visible, scored = _nonnegative_count(row['visible_attempts']), _nonnegative_count(row['scored'])
        if not 0 <= scored <= visible or visible < 1:
            raise BusinessRuleError('Inconsistent private practice history counts.')
        mean = best = None
        if scored:
            try:
                mean, best = float(row['mean_percent']), float(row['best_percent'])
            except (ValueError, TypeError, OverflowError):
                raise BusinessRuleError('Invalid private practice history scores.') from None
            if not 0 <= mean <= best <= 100:
                raise BusinessRuleError('Invalid private practice history scores.')
        projected.append({'week':str(row['week_key']), 'visible_attempts':visible, 'scored':scored,
            'mean_percent':float(mean) if scored else None, 'best_percent':float(best) if scored else None})
    return {'offering_id':oid,'window_days':84,'rows':projected,'truncated':len(rows)>13,
            'note':('Only your own released, closed, mark-visible practice quizzes in the last 84 days. '
                     'Weeks are based on submission date, not release date; all eligible retakes count separately. '
                     'Mean and best percentages use valid recorded scores; missing weeks are not zero scores. '
                     'This is practice history, not a measure of improvement, official performance or GPA.')}
