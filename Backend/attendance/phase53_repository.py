"""Bound Oracle aggregation over existing attendance relations."""
from database.query import fetch_one, fetch_all
from database.schema import object_name
from .phase53_review import MAX_ROWS


class OracleAttendanceReview:
    def authorized(self, oid, iid):
        scope = '' if iid is None else f'''AND EXISTS (SELECT 1 FROM {object_name('OFFERING_INSTRUCTOR')} oi
            WHERE oi.OFFERING_ID=co.OFFERING_ID AND oi.INSTRUCTOR_ID=?)'''
        return fetch_one(f'''SELECT co.OFFERING_ID FROM {object_name('COURSE_OFFERING')} co
            WHERE co.OFFERING_ID=? {scope}''', (oid,) if iid is None else (oid,iid)) is not None

    def rows(self, oid, iid):
        # Repeat the instructor scope in the data query, not only in the prior gate.
        scope = '' if iid is None else f'''AND EXISTS (SELECT 1 FROM {object_name('OFFERING_INSTRUCTOR')} oi
            WHERE oi.OFFERING_ID=e.OFFERING_ID AND oi.INSTRUCTOR_ID=?)'''
        return fetch_all(f'''SELECT e.ENROLLMENT_ID,e.STUDENT_ID,s.STUDENT_NAME,s.ADMISSION_NO,
            COUNT(cs.SESSION_ID) AS EXPECTED, COUNT(a.ATTENDANCE_ID) AS RECORDED,
            SUM(CASE WHEN a.ATTENDANCE_STATUS='PRESENT' THEN 1 ELSE 0 END) AS PRESENT,
            SUM(CASE WHEN a.ATTENDANCE_STATUS='ABSENT' THEN 1 ELSE 0 END) AS ABSENT,
            SUM(CASE WHEN a.ATTENDANCE_STATUS='LATE' THEN 1 ELSE 0 END) AS LATE,
            SUM(CASE WHEN a.ATTENDANCE_STATUS='EXCUSED' THEN 1 ELSE 0 END) AS EXCUSED
            FROM {object_name('ENROLLMENT')} e
            JOIN {object_name('STUDENT')} s ON s.STUDENT_ID=e.STUDENT_ID
            LEFT JOIN {object_name('CLASS_SESSION')} cs ON cs.OFFERING_ID=e.OFFERING_ID
                AND cs.SESSION_DATE<TRUNC(SYSDATE) AND cs.SESSION_DATE>=TRUNC(e.ENROLLMENT_DATE)
            LEFT JOIN {object_name('ATTENDANCE')} a ON a.SESSION_ID=cs.SESSION_ID AND a.STUDENT_ID=e.STUDENT_ID
            WHERE e.OFFERING_ID=? AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') {scope}
            GROUP BY e.ENROLLMENT_ID,e.STUDENT_ID,s.STUDENT_NAME,s.ADMISSION_NO
            ORDER BY e.ENROLLMENT_ID FETCH FIRST {MAX_ROWS+1} ROWS ONLY''', (oid,) if iid is None else (oid,iid))
