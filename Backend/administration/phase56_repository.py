"""Read-only, semester-bound portfolio queries. Never fetch individual learner rows."""
from django.conf import settings
from database.query import fetch_one,fetch_all
from database.schema import object_name as t
from core.exceptions import NotFoundError, BusinessRuleError
from .phase56_portfolio import MAX_OFFERINGS


def rows_for_term(term):
    if not fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=?',(term,)):
        raise NotFoundError('Semester not found.')
    rows=fetch_all(f'''SELECT co.OFFERING_ID, co.OFFERING_STATUS AS STATUS, co.CAPACITY,
      p.PROGRAM_ID,p.PROGRAM_NAME,d.DEPARTMENT_ID,d.DEPARTMENT_NAME,
      NVL(e.ENROLLED,0) AS ENROLLED,NVL(e.COMPLETED,0) AS COMPLETED,
      NVL(e.PUBLISHED,0) AS PUBLISHED,NVL(e.LEGACY_WAITLISTED,0) AS LEGACY_WAITLISTED
      FROM {t('COURSE_OFFERING')} co JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
      JOIN {t('PROGRAM')} p ON p.PROGRAM_ID=c.PROGRAM_ID JOIN {t('DEPARTMENT')} d ON d.DEPARTMENT_ID=p.DEPARTMENT_ID
      LEFT JOIN (SELECT e.OFFERING_ID,
        COUNT(CASE WHEN e.ENROLLMENT_STATUS='ENROLLED' THEN 1 END) AS ENROLLED,
        COUNT(CASE WHEN e.ENROLLMENT_STATUS='COMPLETED' THEN 1 END) AS COMPLETED,
        COUNT(CASE WHEN e.ENROLLMENT_STATUS='WAITLISTED' THEN 1 END) AS LEGACY_WAITLISTED,
        COUNT(CASE WHEN e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') AND g.PUBLISHED_AT<=SYSTIMESTAMP THEN 1 END) AS PUBLISHED
        FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} ec ON ec.OFFERING_ID=e.OFFERING_ID
        LEFT JOIN {t('COURSE_GRADE')} g ON g.ENROLLMENT_ID=e.ENROLLMENT_ID
        WHERE ec.SEMESTER_ID=? GROUP BY e.OFFERING_ID) e ON e.OFFERING_ID=co.OFFERING_ID
      WHERE co.SEMESTER_ID=? ORDER BY co.OFFERING_ID FETCH FIRST {MAX_OFFERINGS+1} ROWS ONLY''',(term,term))
    if len(rows)>MAX_OFFERINGS: raise BusinessRuleError('Semester portfolio exceeds the safe offering limit.')
    ext={}
    if settings.EDU41_REGISTRATION_ENABLED:
        ext['registration']=fetch_one(f'''SELECT COUNT(*) AS QUEUE_TICKETS FROM {t('EDU41_WAITLIST')} w
          JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=w.OFFERING_ID WHERE co.SEMESTER_ID=?''',(term,))
    if settings.EDU45_ACADEMIC_ENABLED:
        plans=fetch_one(f'''SELECT COUNT(*) AS SAVED_COURSE_PLANS,
          COUNT(CASE WHEN op.PROGRAM_ID=c.PROGRAM_ID AND op.PROGRAM_REVISION=pp.REVISION THEN 1 END) AS CURRENT_COURSE_PLANS
          FROM {t('EDU45_OFFERING_PLAN')} op JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=op.OFFERING_ID
          JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID JOIN {t('EDU45_PROGRAM_PLAN')} pp ON pp.PROGRAM_ID=op.PROGRAM_ID
          WHERE co.SEMESTER_ID=?''',(term,))
        projects=fetch_one(f'''SELECT COUNT(CASE WHEN STATUS='ACTIVE' THEN 1 END) AS ACTIVE_PROJECTS,
          COUNT(CASE WHEN STATUS='COMPLETED' THEN 1 END) AS COMPLETED_PROJECTS FROM {t('EDU45_PROJECT')} WHERE SEMESTER_ID=?''',(term,))
        milestones=fetch_one(f'''SELECT COUNT(*) AS PAST_DUE_MILESTONES FROM {t('EDU45_MILESTONE')} m
          JOIN {t('EDU45_PROJECT')} p ON p.STUDENT_ID=m.STUDENT_ID AND p.SEMESTER_ID=m.SEMESTER_ID
          WHERE m.SEMESTER_ID=? AND p.STATUS='ACTIVE' AND m.STATUS IN ('PENDING','REVISION_REQUIRED') AND m.DUE_DATE<TRUNC(SYSDATE)''',(term,))
        if not all(isinstance(x,dict) for x in (plans,projects,milestones)):raise BusinessRuleError('Academic aggregate unavailable.')
        ext['academic']={**plans,**projects,**milestones}
    if settings.EDU47_HOLDS_ENABLED:
        ext['holds']=fetch_one(f"SELECT COUNT(*) AS ACTIVE_HOLDS FROM {t('EDU47_REG_HOLD')} WHERE SEMESTER_ID=? AND STATUS='ACTIVE'",(term,))
    if any(v is None for v in ext.values()):raise BusinessRuleError('Enabled extension aggregate unavailable.')
    return rows,ext


def report_students():
    rows=fetch_all(f'''SELECT STUDENT_ID,STUDENT_NAME,ADMISSION_NO FROM {t('STUDENT')}
      ORDER BY STUDENT_NAME,STUDENT_ID FETCH FIRST 1001 ROWS ONLY''')
    if len(rows)>1000:raise BusinessRuleError('Student directory exceeds 1000 records; a paged report selector is required.')
    return rows
