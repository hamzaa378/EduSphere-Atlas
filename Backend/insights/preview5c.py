"""Bounded, read-only course assessment analytics. No response or answer content."""
from core.exceptions import PermissionDeniedError, BusinessRuleError
from database.query import fetch_all
from database.schema import object_name as t
from .services import _access

LIMIT = 100


def _count(row, key):
    value = row.get(key)
    n = int(value if value is not None else 0)
    if n < 0 or (value is not None and n != value):
        raise BusinessRuleError('Invalid analytics counts.')
    return n


def _project_assignments(rows):
    result = []
    for r in rows[:LIMIT]:
        enrolled, submitted = _count(r, 'enrolled'), _count(r, 'submitted')
        if submitted > enrolled:
            raise BusinessRuleError('Inconsistent assignment participation counts.')
        result.append(dict(assignment_id=int(r['assignment_id']), title=str(r['title']),
            kind=str(r['kind']), enrolled=enrolled, submitted=submitted,
            no_submission=enrolled-submitted,
            participation_percent=round(100*submitted/enrolled, 2) if enrolled else None))
    return result


def _project_quizzes(rows):
    result = []
    for r in rows[:LIMIT]:
        submitted, scored, students = (_count(r, k) for k in ('submitted', 'scored', 'students'))
        bands = [_count(r, k) for k in ('band_0_25', 'band_25_50', 'band_50_75', 'band_75_100')]
        if students > scored or scored > submitted or sum(bands) != scored:
            raise BusinessRuleError('Inconsistent quiz distribution counts.')
        suppressed = students < 3
        result.append(dict(quiz_id=int(r['quiz_id']), title=str(r['title']), kind=str(r['kind']),
            submitted=submitted, scored=scored, awaiting_score=submitted-scored,
            mean_percent=None if suppressed or r.get('mean_percent') is None else float(r['mean_percent']),
            bands=None if suppressed else bands, suppressed=suppressed))
    return result


def _project_questions(rows):
    result = []
    for r in rows[:LIMIT]:
        responses, students, full = (_count(r, k) for k in ('responses', 'students', 'full_credit'))
        if students > responses or full > responses:
            raise BusinessRuleError('Inconsistent question analytics counts.')
        suppressed = students < 3
        result.append(dict(quiz_id=int(r['quiz_id']), title=str(r['title']),
            question_id=int(r['question_id']), question_type=str(r['question_type']), kind=str(r['kind']),
            responses=responses, mean_percent=None if suppressed or r.get('mean_percent') is None else float(r['mean_percent']),
            full_credit_percent=None if suppressed or not responses else round(100*full/responses,2), suppressed=suppressed))
    return result


def assessment_report(principal, offering_id):
    if principal.role not in ('INSTRUCTOR', 'ADMIN'):
        raise PermissionDeniedError('Only assigned instructors and admins can view assessment analytics.')
    oid = _access(principal, offering_id)
    # Limit scoped assignments before joining submissions. Deduplicate enrollment records.
    assignments = fetch_all(f'''
        WITH roster AS (
            SELECT DISTINCT STUDENT_ID FROM {t('ENROLLMENT')}
            WHERE OFFERING_ID=? AND ENROLLMENT_STATUS='ENROLLED'
        ), scoped AS (
            SELECT a.ASSIGNMENT_ID, a.ASSIGNMENT_TITLE AS TITLE,
                CASE WHEN a.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END AS KIND
            FROM {t('ASSIGNMENT')} a
            LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
            LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
            WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?
            ORDER BY a.ASSIGNMENT_ID DESC FETCH FIRST 101 ROWS ONLY
        ), participation AS (
            SELECT s.ASSIGNMENT_ID, COUNT(DISTINCT s.STUDENT_ID) AS SUBMITTED
            FROM scoped a JOIN {t('ASSIGNMENT_SUBMISSION')} s ON s.ASSIGNMENT_ID=a.ASSIGNMENT_ID
            JOIN roster r ON r.STUDENT_ID=s.STUDENT_ID
            WHERE s.SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED')
            GROUP BY s.ASSIGNMENT_ID
        ) SELECT a.ASSIGNMENT_ID,a.TITLE,a.KIND,(SELECT COUNT(*) FROM roster) AS ENROLLED,
            COALESCE(p.SUBMITTED,0) AS SUBMITTED
        FROM scoped a LEFT JOIN participation p ON p.ASSIGNMENT_ID=a.ASSIGNMENT_ID
        ORDER BY a.ASSIGNMENT_ID DESC''', (oid, oid))
    # Historical quiz attempts count separately, with recorded grading snapshots.
    quizzes = fetch_all(f'''
        WITH scoped AS (
            SELECT q.QUIZ_ID,q.QUIZ_TITLE AS TITLE,
                CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END AS KIND
            FROM {t('QUIZ')} q
            LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
            LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
            WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?
            ORDER BY q.QUIZ_ID DESC FETCH FIRST 101 ROWS ONLY
        ), attempts AS (
            SELECT a.QUIZ_ID,a.ATTEMPT_ID,a.STUDENT_ID,
                CASE WHEN g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS
                    THEN 100*g.FINAL_MARKS/g.MAX_MARKS END AS PCT
            FROM scoped q JOIN {t('QUIZ_ATTEMPT')} a ON a.QUIZ_ID=q.QUIZ_ID
            LEFT JOIN {t('QUIZ_GRADING')} g ON g.ATTEMPT_ID=a.ATTEMPT_ID
                AND g.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')
            WHERE a.SUBMITTED_AT>=LOCALTIMESTAMP-INTERVAL '84' DAY
        ) SELECT q.QUIZ_ID,q.TITLE,q.KIND,COUNT(a.ATTEMPT_ID) AS SUBMITTED,
            COUNT(a.PCT) AS SCORED,COUNT(DISTINCT CASE WHEN a.PCT IS NOT NULL THEN a.STUDENT_ID END) AS STUDENTS,
            ROUND(AVG(a.PCT),2) AS MEAN_PERCENT,
            SUM(CASE WHEN a.PCT<25 THEN 1 ELSE 0 END) AS BAND_0_25,
            SUM(CASE WHEN a.PCT>=25 AND a.PCT<50 THEN 1 ELSE 0 END) AS BAND_25_50,
            SUM(CASE WHEN a.PCT>=50 AND a.PCT<75 THEN 1 ELSE 0 END) AS BAND_50_75,
            SUM(CASE WHEN a.PCT>=75 THEN 1 ELSE 0 END) AS BAND_75_100
        FROM scoped q LEFT JOIN attempts a ON a.QUIZ_ID=q.QUIZ_ID
        GROUP BY q.QUIZ_ID,q.TITLE,q.KIND ORDER BY q.QUIZ_ID DESC''', (oid,))
    questions = fetch_all(f'''
        SELECT q.QUIZ_ID,q.QUIZ_TITLE AS TITLE,qt.QUESTION_ID,qt.QUESTION_TYPE,
            CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END AS KIND,
            COUNT(*) AS RESPONSES,COUNT(DISTINCT a.STUDENT_ID) AS STUDENTS,
            SUM(CASE WHEN qqg.MARKS_AWARDED=qqg.MAX_MARKS THEN 1 ELSE 0 END) AS FULL_CREDIT,
            ROUND(AVG(100*qqg.MARKS_AWARDED/qqg.MAX_MARKS),2) AS MEAN_PERCENT
        FROM {t('QUIZ_QUESTION_GRADE')} qqg
        JOIN {t('QUIZ_GRADING')} g ON g.GRADING_ID=qqg.GRADING_ID
        JOIN {t('QUIZ_ATTEMPT')} a ON a.ATTEMPT_ID=g.ATTEMPT_ID
        JOIN {t('QUIZ')} q ON q.QUIZ_ID=a.QUIZ_ID
        JOIN {t('QUESTION')} qt ON qt.QUESTION_ID=qqg.QUESTION_ID
        LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?
            AND a.SUBMITTED_AT>=LOCALTIMESTAMP-INTERVAL '84' DAY
            AND g.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')
            AND qqg.MAX_MARKS>0 AND qqg.MARKS_AWARDED BETWEEN 0 AND qqg.MAX_MARKS
        GROUP BY q.QUIZ_ID,q.QUIZ_TITLE,qt.QUESTION_ID,qt.QUESTION_TYPE,
            CASE WHEN q.COMPONENT_ID IS NULL THEN 'PRACTICE' ELSE 'GRADED' END
        ORDER BY RESPONSES DESC,q.QUIZ_ID,qt.QUESTION_ID FETCH FIRST 101 ROWS ONLY''', (oid,))
    return dict(offering_id=oid, window_days=84, limit=LIMIT,
        assignments=_project_assignments(assignments), quizzes=_project_quizzes(quizzes), questions=_project_questions(questions),
        truncated={k:len(v)>LIMIT for k,v in [('assignments',assignments),('quizzes',quizzes),('questions',questions)]},
        note='Assignment participation counts current enrolled learners with any non-draft submission, not overdue work. Quiz and question metrics cover submitted attempts over 84 days, including retakes and provisional recorded grades. Score statistics are suppressed for fewer than three distinct scored learners. No official grade changes.')
