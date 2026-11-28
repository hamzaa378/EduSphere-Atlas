"""Bounded duplicate membership and dependency inventory, using installed schema."""
from database.connection import oracle_transaction
from database.query import fetch_one,fetch_all
from database.schema import object_name as t
from core.audit import log_activity
from core.exceptions import NotFoundError
from .phase43_repository import term_exists
from .phase46_integrity import MAX_ROWS

class OracleDuplicateReview:
    transaction=staticmethod(oracle_transaction)
    audit=staticmethod(log_activity)
    def lock_student(self,sid):
        if not fetch_one(f'SELECT STUDENT_ID FROM {t("STUDENT")} WHERE STUDENT_ID=? FOR UPDATE',(sid,)):
            raise NotFoundError('Student not found.')
    def rows(self,term,sid=None,cid=None):
        term_exists(term)
        extra='' if sid is None else ' AND e.STUDENT_ID=? AND o.COURSE_ID=?'
        params=(term,) if sid is None else (term,sid,cid)
        return fetch_all(f'''WITH active_members AS (
          SELECT e.ENROLLMENT_ID,e.STUDENT_ID,e.OFFERING_ID,e.ENROLLMENT_STATUS,o.SEMESTER_ID,o.COURSE_ID,o.SECTION_CODE,o.OFFERING_STATUS,c.COURSE_CODE,
          COUNT(*) OVER(PARTITION BY e.STUDENT_ID,o.COURSE_ID,o.SEMESTER_ID) AS GROUP_SIZE
          FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID
          JOIN {t('COURSE')} c ON c.COURSE_ID=o.COURSE_ID
          WHERE o.SEMESTER_ID=? AND e.ENROLLMENT_STATUS='ENROLLED'{extra})
          SELECT a.ENROLLMENT_ID,a.STUDENT_ID,a.OFFERING_ID,a.ENROLLMENT_STATUS,a.SEMESTER_ID,a.COURSE_ID,a.SECTION_CODE,a.OFFERING_STATUS,a.COURSE_CODE,
          (SELECT COUNT(*) FROM {t('STUDENT_MARK')} m WHERE m.ENROLLMENT_ID=a.ENROLLMENT_ID) AS MARKS,
          (SELECT COUNT(*) FROM {t('COURSE_GRADE')} g WHERE g.ENROLLMENT_ID=a.ENROLLMENT_ID) AS GRADES,
          (SELECT COUNT(*) FROM {t('ATTENDANCE')} at JOIN {t('CLASS_SESSION')} cs ON cs.SESSION_ID=at.SESSION_ID WHERE at.STUDENT_ID=a.STUDENT_ID AND cs.OFFERING_ID=a.OFFERING_ID) AS ATTENDANCE,
          (SELECT COUNT(*) FROM {t('ASSIGNMENT_SUBMISSION')} sub JOIN {t('ASSIGNMENT')} ass ON ass.ASSIGNMENT_ID=sub.ASSIGNMENT_ID JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=ass.COMPONENT_ID JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID WHERE sub.STUDENT_ID=a.STUDENT_ID AND gs.OFFERING_ID=a.OFFERING_ID) AS SUBMISSIONS,
          (SELECT COUNT(*) FROM {t('QUIZ_ATTEMPT')} qa JOIN {t('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID WHERE qa.STUDENT_ID=a.STUDENT_ID AND gs.OFFERING_ID=a.OFFERING_ID) AS QUIZ_ATTEMPTS
          FROM active_members a WHERE a.GROUP_SIZE>1 ORDER BY a.STUDENT_ID,a.COURSE_ID,a.ENROLLMENT_ID FETCH FIRST {MAX_ROWS+1} ROWS ONLY''',params)
