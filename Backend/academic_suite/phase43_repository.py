"""Oracle-only projections and scoped deadline updates using existing schema."""
from database.query import fetch_one,fetch_all,execute,execute_procedure
from database.connection import oracle_transaction
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import NotFoundError, BusinessRuleError
from .phase43_policy import MAX_ROWS


def term_exists(term):
    if not fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=?',(term,)):raise NotFoundError('Semester not found.')

# Shared students and instructors are computed in the DB, not returned as identities.
def exam_pairs(term):
    term_exists(term)
    return fetch_all(f'''WITH inventory AS (
        SELECT ex.EXAM_ID,gs.OFFERING_ID,TRUNC(ex.EXAM_DATE) AS EXAM_DAY,ex.START_TIME,ex.END_TIME
        FROM {t('EXAM')} ex JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=ex.COMPONENT_ID
        JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=gs.OFFERING_ID
        WHERE co.SEMESTER_ID=? AND co.OFFERING_STATUS<>'CANCELLED')
        SELECT a.EXAM_ID,b.EXAM_ID AS OTHER_EXAM_ID,a.START_TIME,a.END_TIME,b.START_TIME AS OTHER_START,b.END_TIME AS OTHER_END,
        CASE WHEN a.OFFERING_ID=b.OFFERING_ID THEN 1 ELSE 0 END AS SAME_OFFERING,
        (SELECT COUNT(*) FROM {t('ENROLLMENT')} x JOIN {t('ENROLLMENT')} y ON x.STUDENT_ID=y.STUDENT_ID
          WHERE x.OFFERING_ID=a.OFFERING_ID AND y.OFFERING_ID=b.OFFERING_ID AND x.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') AND y.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED')) AS SHARED_STUDENTS,
        (SELECT COUNT(*) FROM {t('OFFERING_INSTRUCTOR')} x JOIN {t('OFFERING_INSTRUCTOR')} y ON x.INSTRUCTOR_ID=y.INSTRUCTOR_ID
          WHERE x.OFFERING_ID=a.OFFERING_ID AND y.OFFERING_ID=b.OFFERING_ID) AS SHARED_INSTRUCTORS
        FROM inventory a JOIN inventory b ON a.EXAM_DAY=b.EXAM_DAY AND a.EXAM_ID<b.EXAM_ID
        WHERE (a.START_TIME IS NULL OR a.END_TIME IS NULL OR b.START_TIME IS NULL OR b.END_TIME IS NULL OR (a.START_TIME<b.END_TIME AND b.START_TIME<a.END_TIME))
        ORDER BY a.EXAM_ID,b.EXAM_ID FETCH FIRST {MAX_ROWS+1} ROWS ONLY''',(term,))

def published_grades(term,offering=None):
    term_exists(term)
    params=(term,) if offering is None else (term,offering)
    scope='' if offering is None else ' AND co.OFFERING_ID=?'
    return fetch_all(f'''SELECT e.ENROLLMENT_ID,s.ADMISSION_NO,c.COURSE_CODE,co.SECTION_CODE,g.GRADE_CODE,scale.GRADE_POINT,g.PUBLISHED_AT
      FROM {t('COURSE_GRADE')} g JOIN {t('ENROLLMENT')} e ON e.ENROLLMENT_ID=g.ENROLLMENT_ID
      JOIN {t('STUDENT')} s ON s.STUDENT_ID=e.STUDENT_ID JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=e.OFFERING_ID
      JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID JOIN {t('GRADE_SCALE')} scale ON scale.GRADE_CODE=g.GRADE_CODE
      WHERE co.SEMESTER_ID=? AND g.PUBLISHED_AT<=SYSTIMESTAMP AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED'){scope}
      ORDER BY e.ENROLLMENT_ID FETCH FIRST {MAX_ROWS+1} ROWS ONLY''',params)

def submission_context(aid,subid):
    from django.conf import settings
    due = 'a.DUE_DATE'
    if getattr(settings,'EDU69_INSTITUTIONAL_ENABLED',False):
        from .phase75_deadlines import grant_aggregate
        agg=grant_aggregate(getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False),'x.')
        due = f"GREATEST(a.DUE_DATE,COALESCE((SELECT {agg} FROM {t('EDU68_EXTENSION')} x WHERE x.ASSIGNMENT_ID=a.ASSIGNMENT_ID AND x.STUDENT_ID=s.STUDENT_ID),a.DUE_DATE))"
    if getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False):
        # New submissions have an immutable deadline; legacy rows retain advisory current-deadline fallback.
        due=f'COALESCE(s.EFFECTIVE_DUE_AT_SUBMISSION,{due})'
    return fetch_one(f'''SELECT s.SUBMISSION_ID,s.SUBMITTED_AT,{due} AS DUE_DATE,COALESCE(ac.MAX_MARKS,a.PRACTICE_MAX_MARKS) AS MAX_MARKS,
       COALESCE(gs.OFFERING_ID,a.OFFERING_ID) AS OFFERING_ID FROM {t('ASSIGNMENT_SUBMISSION')} s
       JOIN {t('ASSIGNMENT')} a ON a.ASSIGNMENT_ID=s.ASSIGNMENT_ID LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
       LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID WHERE a.ASSIGNMENT_ID=? AND s.SUBMISSION_ID=?''',(aid,subid))

def closure_rows(term):
    term_exists(term)
    rows=fetch_all(f'''SELECT co.OFFERING_ID,co.OFFERING_STATUS,
       (SELECT COUNT(*) FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=co.OFFERING_ID AND e.ENROLLMENT_STATUS='ENROLLED') AS ACTIVE_ENROLLMENTS,
       (SELECT COUNT(*) FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=co.OFFERING_ID AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') AND NOT EXISTS
          (SELECT 1 FROM {t('COURSE_GRADE')} g WHERE g.ENROLLMENT_ID=e.ENROLLMENT_ID AND g.PUBLISHED_AT<=SYSTIMESTAMP)) AS UNPUBLISHED_GRADES,
       (SELECT COUNT(*) FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=co.OFFERING_ID AND e.ENROLLMENT_STATUS='WAITLISTED') AS LEGACY_WAITLISTED,
       (SELECT COUNT(*) FROM {t('QUIZ_ATTEMPT')} qa JOIN {t('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
         LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=co.OFFERING_ID AND qa.SUBMITTED_AT IS NULL) AS PENDING_ATTEMPTS
       FROM {t('COURSE_OFFERING')} co WHERE co.SEMESTER_ID=? ORDER BY co.OFFERING_ID FETCH FIRST 501 ROWS ONLY''',(term,))
    if len(rows)>500:raise BusinessRuleError('Semester inventory exceeds 500 offerings.')
    from academics.registration_extension_repository import enabled
    for row in rows:row['isolated_waitlisted']=0
    if enabled():
        waiting=fetch_all(f"""SELECT w.OFFERING_ID,COUNT(*) AS N FROM {t('EDU41_WAITLIST')} w JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=w.OFFERING_ID WHERE co.SEMESTER_ID=? GROUP BY w.OFFERING_ID""",(term,))
        counts={int(r['offering_id']):int(r['n']) for r in waiting}
        for row in rows:row['isolated_waitlisted']=counts.get(int(row['offering_id']),0)
    return rows

class OracleDeadline:
    transaction=staticmethod(oracle_transaction)
    audit=staticmethod(log_activity)
    def row(self,aid,lock=False):
        if lock and not fetch_one(f'SELECT ASSIGNMENT_ID FROM {t("ASSIGNMENT")} WHERE ASSIGNMENT_ID=? FOR UPDATE',(aid,)):return None
        return fetch_one(f'''SELECT a.ASSIGNMENT_ID,COALESCE(gs.OFFERING_ID,a.OFFERING_ID) AS OFFERING_ID,
          TO_CHAR(a.DUE_DATE,'YYYY-MM-DD"T"HH24:MI:SS.FF6') AS DUE_LOCAL,
          TO_CHAR(sem.SEMESTER_END_DATE,'YYYY-MM-DD') AS TERM_END,
          co.OFFERING_STATUS,TO_CHAR(CAST(SYSTIMESTAMP AS TIMESTAMP),'YYYY-MM-DD"T"HH24:MI:SS.FF6') AS NOW_LOCAL
          FROM {t('ASSIGNMENT')} a LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
          LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
          JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=COALESCE(gs.OFFERING_ID,a.OFFERING_ID)
          JOIN {t('SEMESTER')} sem ON sem.SEMESTER_ID=co.SEMESTER_ID WHERE a.ASSIGNMENT_ID=?''',(aid,))
    def update(self,aid,old,new):
        if execute(f'''UPDATE {t('ASSIGNMENT')} SET DUE_DATE=TO_TIMESTAMP(?,'YYYY-MM-DD"T"HH24:MI:SS.FF6')
          WHERE ASSIGNMENT_ID=? AND DUE_DATE=TO_TIMESTAMP(?,'YYYY-MM-DD"T"HH24:MI:SS.FF6')''',(new,aid,old))!=1:raise BusinessRuleError('Deadline changed. Reload.')

def exam_schedule_conflicts(offering_id,term,exam_date,start,end):
    """Candidate conflicts, no individual identities; same term, same date only."""
    if not start or not end:return []
    return fetch_all(f'''SELECT ex.EXAM_ID FROM {t('EXAM')} ex
        JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=ex.COMPONENT_ID
        JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=gs.OFFERING_ID
        WHERE co.SEMESTER_ID=? AND co.OFFERING_STATUS<>'CANCELLED' AND ex.EXAM_DATE>=TO_DATE(?,'YYYY-MM-DD') AND ex.EXAM_DATE<TO_DATE(?,'YYYY-MM-DD')+1
        AND ex.START_TIME<? AND ex.END_TIME>? AND (co.OFFERING_ID=? OR EXISTS (
          SELECT 1 FROM {t('ENROLLMENT')} a JOIN {t('ENROLLMENT')} b ON a.STUDENT_ID=b.STUDENT_ID
          WHERE a.OFFERING_ID=? AND b.OFFERING_ID=co.OFFERING_ID AND a.ENROLLMENT_STATUS='ENROLLED' AND b.ENROLLMENT_STATUS='ENROLLED') OR EXISTS (
          SELECT 1 FROM {t('OFFERING_INSTRUCTOR')} a JOIN {t('OFFERING_INSTRUCTOR')} b ON a.INSTRUCTOR_ID=b.INSTRUCTOR_ID
          WHERE a.OFFERING_ID=? AND b.OFFERING_ID=co.OFFERING_ID)) FETCH FIRST 1 ROW ONLY''',(term,exam_date,exam_date,end,start,offering_id,offering_id,offering_id))

def lock_semester(term):
    if not fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=? FOR UPDATE',(term,)):raise BusinessRuleError('Semester changed.')

def legacy_waitlist_rows(term):
    term_exists(term)
    return fetch_all(f'''SELECT e.ENROLLMENT_ID,e.STUDENT_ID,e.OFFERING_ID,
      (SELECT COUNT(*) FROM {t('STUDENT_MARK')} m WHERE m.ENROLLMENT_ID=e.ENROLLMENT_ID) AS MARK_COUNT,
      (SELECT COUNT(*) FROM {t('COURSE_GRADE')} g WHERE g.ENROLLMENT_ID=e.ENROLLMENT_ID) AS GRADE_COUNT,
      (SELECT COUNT(*) FROM {t('ATTENDANCE')} att JOIN {t('CLASS_SESSION')} cs ON cs.SESSION_ID=att.SESSION_ID WHERE cs.OFFERING_ID=e.OFFERING_ID AND att.STUDENT_ID=e.STUDENT_ID) AS ATTENDANCE_COUNT
      FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=e.OFFERING_ID
      WHERE co.SEMESTER_ID=? AND e.ENROLLMENT_STATUS='WAITLISTED' ORDER BY e.OFFERING_ID,e.ENROLLMENT_ID FETCH FIRST {MAX_ROWS+1} ROWS ONLY''',(term,))

def moderation_rows(oid):
    if not fetch_one(f'SELECT OFFERING_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=?',(oid,)):raise NotFoundError('Offering not found.')
    return fetch_all(f'''SELECT ac.COMPONENT_ID,ac.COMPONENT_TYPE,ac.COMPONENT_NAME,ac.MAX_MARKS,ac.WEIGHT_PERCENTAGE,
       COUNT(e.ENROLLMENT_ID) AS EXPECTED_COUNT,COUNT(m.MARK_ID) AS RECORDED_COUNT,
       COUNT(CASE WHEN m.MARKS_OBTAINED<0 OR m.MARKS_OBTAINED>ac.MAX_MARKS THEN 1 END) AS INVALID_COUNT,
       MIN(m.MARKS_OBTAINED) AS MIN_MARK,MAX(m.MARKS_OBTAINED) AS MAX_MARK,ROUND(AVG(m.MARKS_OBTAINED),2) AS MEAN_MARK
       FROM {t('GRADING_SCHEME')} gs JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.SCHEME_ID=gs.SCHEME_ID
       LEFT JOIN {t('ENROLLMENT')} e ON e.OFFERING_ID=gs.OFFERING_ID AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED')
       LEFT JOIN {t('STUDENT_MARK')} m ON m.ENROLLMENT_ID=e.ENROLLMENT_ID AND m.COMPONENT_ID=ac.COMPONENT_ID
       WHERE gs.OFFERING_ID=? GROUP BY ac.COMPONENT_ID,ac.COMPONENT_TYPE,ac.COMPONENT_NAME,ac.MAX_MARKS,ac.WEIGHT_PERCENTAGE
       ORDER BY ac.COMPONENT_ID FETCH FIRST 201 ROWS ONLY''',(oid,))


def attainment_rows(oid,threshold):
    if not fetch_one(f'SELECT OFFERING_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=?',(oid,)):raise NotFoundError('Offering not found.')
    return fetch_all(f'''SELECT ac.COMPONENT_ID,COUNT(e.ENROLLMENT_ID) AS EXPECTED_COUNT,
       COUNT(CASE WHEN ac.MAX_MARKS>0 AND m.MARKS_OBTAINED BETWEEN 0 AND ac.MAX_MARKS THEN 1 END) AS VALID_COUNT,
       COUNT(CASE WHEN ac.MAX_MARKS>0 AND m.MARKS_OBTAINED BETWEEN 0 AND ac.MAX_MARKS AND m.MARKS_OBTAINED*100>=ac.MAX_MARKS*? THEN 1 END) AS ACHIEVED_COUNT
       FROM {t('GRADING_SCHEME')} gs JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.SCHEME_ID=gs.SCHEME_ID
       LEFT JOIN {t('ENROLLMENT')} e ON e.OFFERING_ID=gs.OFFERING_ID AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED')
       LEFT JOIN {t('STUDENT_MARK')} m ON m.ENROLLMENT_ID=e.ENROLLMENT_ID AND m.COMPONENT_ID=ac.COMPONENT_ID
       WHERE gs.OFFERING_ID=? GROUP BY ac.COMPONENT_ID ORDER BY ac.COMPONENT_ID FETCH FIRST 201 ROWS ONLY''',(threshold,oid))
