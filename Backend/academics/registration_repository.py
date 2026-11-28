"""Bounded Oracle projections. No new relations or privileges required."""
from database.query import fetch_one, fetch_all
from database.schema import object_name as t
from .registration_eligibility import MAX_ROSTER, evaluate
from .registration_config import policy_for
from core.exceptions import BusinessRuleError, NotFoundError


class OracleEligibility:
    def target(self, oid, *, lock=False):
        if lock:
            # Match existing parent-first enrollment lock order, then lock semester.
            parent=fetch_one(f'SELECT OFFERING_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(oid,))
            if parent is None:return None
            fetch_one(f'''SELECT s.SEMESTER_ID FROM {t('SEMESTER')} s JOIN {t('COURSE_OFFERING')} co ON co.SEMESTER_ID=s.SEMESTER_ID WHERE co.OFFERING_ID=? FOR UPDATE OF s.REGISTRATION_REVISION''',(oid,))
        return fetch_one(f'''SELECT co.OFFERING_ID,co.COURSE_ID,co.SEMESTER_ID,co.OFFERING_STATUS,co.CAPACITY,
            co.SLOT_DAY,co.START_TIME,co.END_TIME,c.CREDITS,
            (SELECT COUNT(*) FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=co.OFFERING_ID AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED')) AS OCCUPIED,
            CASE WHEN s.REGISTRATION_OPENS_UTC IS NULL THEN 'UNRESTRICTED'
              WHEN SYS_EXTRACT_UTC(SYSTIMESTAMP)<s.REGISTRATION_OPENS_UTC THEN 'BEFORE_OPEN'
              WHEN SYS_EXTRACT_UTC(SYSTIMESTAMP)>=s.REGISTRATION_CLOSES_UTC THEN 'CLOSED' ELSE 'OPEN' END AS WINDOW_STATUS
            FROM {t('COURSE_OFFERING')} co JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
            JOIN {t('SEMESTER')} s ON s.SEMESTER_ID=co.SEMESTER_ID WHERE co.OFFERING_ID=?''',(oid,))

    def student(self,sid):
        return fetch_one(f'''SELECT s.STUDENT_STATUS,s.PROGRAM_ID,u.ACCOUNT_STATUS,u.ROLE FROM {t('STUDENT')} s
            JOIN {t('LMS_USER')} u ON u.USER_ID=s.USER_ID WHERE s.STUDENT_ID=?''',(sid,))

    def history(self,sid,target):
        return fetch_all(f'''SELECT e.OFFERING_ID,e.ENROLLMENT_STATUS,co.COURSE_ID,co.SEMESTER_ID,co.OFFERING_STATUS,
           co.SLOT_DAY,co.START_TIME,co.END_TIME,c.CREDITS,gs.GRADE_POINT,
           CASE WHEN sem.SEMESTER_END_DATE<target_sem.SEMESTER_START_DATE AND cg.PUBLISHED_AT<=SYSTIMESTAMP THEN 1 ELSE 0 END AS PRIOR_TERM
           FROM {t('ENROLLMENT')} e JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=e.OFFERING_ID
           JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID JOIN {t('SEMESTER')} sem ON sem.SEMESTER_ID=co.SEMESTER_ID
           JOIN {t('SEMESTER')} target_sem ON target_sem.SEMESTER_ID=?
           LEFT JOIN {t('COURSE_GRADE')} cg ON cg.ENROLLMENT_ID=e.ENROLLMENT_ID
           LEFT JOIN {t('GRADE_SCALE')} gs ON gs.GRADE_CODE=cg.GRADE_CODE
           WHERE e.STUDENT_ID=? AND (co.SEMESTER_ID=? OR (e.ENROLLMENT_STATUS='COMPLETED' AND sem.SEMESTER_END_DATE<target_sem.SEMESTER_START_DATE))
           ORDER BY e.OFFERING_ID FETCH FIRST {MAX_ROSTER+1} ROWS ONLY''',(int(target['semester_id']),sid,int(target['semester_id'])))


def configured_policy(target, sid=None):
    from django.conf import settings
    from .registration_extension_repository import db_policy
    persistent=db_policy(target,sid)
    policy = persistent if persistent is not None else policy_for(settings.EDU40_REGISTRATION_POLICIES,target)
    # Mandatory baseline in application enrollment paths; institutional config cannot disable it.
    from academic_suite.phase47_repository import registration_held
    return {**policy, "prevent_duplicate": True, "_registration_hold": bool(sid is not None and registration_held(sid,int(target["semester_id"])))}


def enforce_configured(sid,oid):
    """Called inside existing enrollment transaction. Duplicate protection is mandatory.
    The semester lock serializes participating application enrollments in a term.
    Other direct SQL writers and concurrent timetable edits are outside this policy.
    """
    from .registration_extension_repository import queue_blocks_direct
    repo=OracleEligibility();target=repo.target(oid,lock=True)
    if target is None:raise NotFoundError('Offering not found.')
    if queue_blocks_direct(oid):raise BusinessRuleError('Waitlist priority: administrator promotion required.')
    policy=configured_policy(target,sid)
    if not policy:return
    result=evaluate(target,repo.history(sid,target),policy)
    if result['policy_blockers']:
        raise BusinessRuleError('Registration policy: '+', '.join(result['policy_blockers']))
