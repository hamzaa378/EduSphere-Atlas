"""Bound Oracle read projections and definer-rights procedure calls."""
from django.conf import settings
from database.connection import oracle_transaction
from database.query import fetch_one,execute_procedure
from database.schema import object_name as t
from core.exceptions import BusinessRuleError


def enabled():return bool(getattr(settings,'EDU73_GRADE_GOVERNANCE_ENABLED',False))
def require_enabled():
    if not enabled():raise BusinessRuleError('Grade governance requires Migration33 and explicit activation.')


class OracleGrades:
    transaction=staticmethod(oracle_transaction)
    def term(self,term):
        return fetch_one(f"""SELECT s.SEMESTER_ID,l.REVISION,l.LOCK_STATE,l.REASON,l.ACTOR_ID,TO_CHAR(l.CHANGED_AT,'YYYY-MM-DD HH24:MI:SS') AS CHANGED_AT,
        (SELECT COUNT(*) FROM {t('COURSE_OFFERING')} o WHERE o.SEMESTER_ID=s.SEMESTER_ID AND o.OFFERING_STATUS NOT IN ('CLOSED','COMPLETED','CANCELLED')) AS OPEN_OFFERINGS,
        (SELECT COUNT(*) FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID WHERE o.SEMESTER_ID=s.SEMESTER_ID AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') AND (e.ENROLLMENT_STATUS<>'COMPLETED' OR NOT EXISTS (SELECT 1 FROM {t('COURSE_GRADE')} g WHERE g.ENROLLMENT_ID=e.ENROLLMENT_ID AND g.PUBLISHED_AT<=SYSTIMESTAMP))) AS UNPUBLISHED_ENROLLMENTS,
        (SELECT COUNT(*) FROM {t('EDU41_WAITLIST')} w JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=w.OFFERING_ID WHERE o.SEMESTER_ID=s.SEMESTER_ID)+(SELECT COUNT(*) FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID WHERE o.SEMESTER_ID=s.SEMESTER_ID AND e.ENROLLMENT_STATUS='WAITLISTED') AS PENDING_WAITLISTS
        FROM {t('SEMESTER')} s LEFT JOIN {t('EDU73_GRADE_LOCK')} l ON l.SEMESTER_ID=s.SEMESTER_ID AND l.REVISION=(SELECT MAX(x.REVISION) FROM {t('EDU73_GRADE_LOCK')} x WHERE x.SEMESTER_ID=s.SEMESTER_ID) WHERE s.SEMESTER_ID=?""",(term,))
    def publication(self,eid):
        return fetch_one(f"""WITH inventory AS (
        SELECT e.ENROLLMENT_ID,e.STUDENT_ID,e.ENROLLMENT_STATUS,o.OFFERING_ID,o.SEMESTER_ID,o.OFFERING_STATUS,c.COURSE_CODE,
        NVL((SELECT SUM(ac.WEIGHT_PERCENTAGE) FROM {t('GRADING_SCHEME')} gs JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.SCHEME_ID=gs.SCHEME_ID WHERE gs.OFFERING_ID=o.OFFERING_ID),0) AS TOTAL_WEIGHT,
        (SELECT COUNT(*) FROM {t('GRADING_SCHEME')} gs JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.SCHEME_ID=gs.SCHEME_ID WHERE gs.OFFERING_ID=o.OFFERING_ID AND ac.WEIGHT_PERCENTAGE>0 AND NOT EXISTS (SELECT 1 FROM {t('STUDENT_MARK')} m WHERE m.COMPONENT_ID=ac.COMPONENT_ID AND m.ENROLLMENT_ID=e.ENROLLMENT_ID)) AS MISSING_MARKS,
        {t('FN_COURSE_PERCENT')}(e.ENROLLMENT_ID) AS CALCULATED_PERCENT,g.GRADE_CODE AS PUBLISHED_GRADE,p.APPROVED_GRADE,TO_CHAR(p.APPROVED_AT,'YYYY-MM-DD HH24:MI:SS') AS APPROVED_AT,
        NVL((SELECT l.LOCK_STATE FROM {t('EDU73_GRADE_LOCK')} l WHERE l.SEMESTER_ID=o.SEMESTER_ID AND l.REVISION=(SELECT MAX(x.REVISION) FROM {t('EDU73_GRADE_LOCK')} x WHERE x.SEMESTER_ID=o.SEMESTER_ID)),'UNLOCKED') AS LOCK_STATE
        FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} o ON o.OFFERING_ID=e.OFFERING_ID JOIN {t('COURSE')} c ON c.COURSE_ID=o.COURSE_ID LEFT JOIN {t('COURSE_GRADE')} g ON g.ENROLLMENT_ID=e.ENROLLMENT_ID LEFT JOIN {t('EDU73_PUBLICATION')} p ON p.ENROLLMENT_ID=e.ENROLLMENT_ID WHERE e.ENROLLMENT_ID=?)
        SELECT i.*,(SELECT COUNT(*) FROM {t('GRADE_SCALE')} g WHERE i.CALCULATED_PERCENT BETWEEN g.MIN_PERCENTAGE AND g.MAX_PERCENTAGE) AS BAND_COUNT,
        (SELECT MIN(g.GRADE_CODE) FROM {t('GRADE_SCALE')} g WHERE i.CALCULATED_PERCENT BETWEEN g.MIN_PERCENTAGE AND g.MAX_PERCENTAGE) AS PROPOSED_GRADE FROM inventory i""",(eid,))
    def lock_enrollment(self,eid):
        return fetch_one(f"SELECT ENROLLMENT_ID FROM {t('ENROLLMENT')} WHERE ENROLLMENT_ID=? FOR UPDATE",(eid,))
    def reconciliation(self,user,offering,eid):
        from .reconciliation import reconcile
        return reconcile(user,offering,enrollment_id=eid)['students'][0]
    def change_lock(self,term,rev,state,actor,reason):execute_procedure(t('PR_E73_LOCK'),(term,rev,state,actor,reason))
    def approve(self,eid,percent,grade,actor,reason):execute_procedure(t('PR_E73_PUBLISH'),(eid,percent,grade,actor,reason))
