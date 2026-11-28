"""Oracle adapter using the established enrollment and activity-log procedures."""
from database.connection import oracle_transaction
from database.query import fetch_one, fetch_all, execute_procedure
from database.schema import object_name as t
from core.audit import log_activity
from core.constants import ActivityTypes


class OracleEnrollmentBatch:
    transaction = staticmethod(oracle_transaction)

    def snapshot(self, oid, ids, *, lock):
        offering = fetch_one(f'SELECT OFFERING_ID, OFFERING_STATUS, CAPACITY FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=?' + (' FOR UPDATE' if lock else ''), (oid,))
        if offering is None:
            return None, []
        count = fetch_one(f"SELECT COUNT(*) AS N FROM {t('ENROLLMENT')} WHERE OFFERING_ID=? AND ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED')", (oid,))
        offering['occupied'] = count['n']
        # Parent lock is held before semester policy lock; aligns with existing enrollment guard.
        window = fetch_one(f'''SELECT s.REGISTRATION_REVISION,
            CASE WHEN s.REGISTRATION_OPENS_UTC IS NULL THEN 'UNRESTRICTED'
                 WHEN SYS_EXTRACT_UTC(SYSTIMESTAMP)<s.REGISTRATION_OPENS_UTC THEN 'BEFORE_OPEN'
                 WHEN SYS_EXTRACT_UTC(SYSTIMESTAMP)>=s.REGISTRATION_CLOSES_UTC THEN 'CLOSED' ELSE 'OPEN' END AS WINDOW_STATUS
            FROM {t('COURSE_OFFERING')} co JOIN {t('SEMESTER')} s ON s.SEMESTER_ID=co.SEMESTER_ID
            WHERE co.OFFERING_ID=?''' + (' FOR UPDATE OF s.REGISTRATION_REVISION' if lock else ''), (oid,))
        offering['window_status'] = window['window_status']
        offering['registration_revision'] = int(window['registration_revision'])
        # Number of placeholders is bounded by policy. Every value is bound.
        placeholders = ','.join('?' for _ in ids)
        rows = fetch_all(f'''SELECT s.STUDENT_ID, s.STUDENT_STATUS, u.ACCOUNT_STATUS, u.ROLE,
            e.ENROLLMENT_STATUS FROM {t('STUDENT')} s JOIN {t('LMS_USER')} u ON u.USER_ID=s.USER_ID
            LEFT JOIN {t('ENROLLMENT')} e ON e.STUDENT_ID=s.STUDENT_ID AND e.OFFERING_ID=?
            WHERE s.STUDENT_ID IN ({placeholders}) ORDER BY s.STUDENT_ID''', (oid, *ids))
        return offering, rows

    def enroll(self, sid, oid):
        execute_procedure(t('PR_ENROLL_STUDENT'), (sid, oid))

    def audit(self, actor, sid, oid):
        log_activity(actor, ActivityTypes.ENROLLMENT_CREATED, f'Administrator batch enrolled student {sid} in offering {oid}')
