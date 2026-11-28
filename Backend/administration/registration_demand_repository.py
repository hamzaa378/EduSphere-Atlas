from database.query import fetch_one, fetch_all
from database.schema import object_name as t
from core.exceptions import NotFoundError
from .registration_demand import MAX_OFFERINGS


def demand_rows(term):
    if fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=?',(term,)) is None:raise NotFoundError('Semester not found.')
    rows=fetch_all(f'''SELECT co.OFFERING_ID,c.COURSE_CODE,co.SECTION_CODE,co.OFFERING_STATUS,co.CAPACITY,
       COUNT(CASE WHEN e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') THEN 1 END) AS OCCUPIED,
       COUNT(CASE WHEN e.ENROLLMENT_STATUS='WAITLISTED' THEN 1 END) AS WAITLISTED
       FROM {t('COURSE_OFFERING')} co JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
       LEFT JOIN {t('ENROLLMENT')} e ON e.OFFERING_ID=co.OFFERING_ID WHERE co.SEMESTER_ID=?
       GROUP BY co.OFFERING_ID,c.COURSE_CODE,co.SECTION_CODE,co.OFFERING_STATUS,co.CAPACITY
       ORDER BY co.OFFERING_ID FETCH FIRST {MAX_OFFERINGS+1} ROWS ONLY''',(term,))

    for row in rows:row["legacy_waitlisted"]=int(row["waitlisted"]);row["isolated_waitlisted"]=0
    from academics.registration_extension_repository import enabled
    if enabled():
        waiting=fetch_all(f"""SELECT w.OFFERING_ID,COUNT(*) AS N FROM {t('EDU41_WAITLIST')} w
          JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=w.OFFERING_ID WHERE co.SEMESTER_ID=? GROUP BY w.OFFERING_ID""",(term,))
        counts={int(r['offering_id']):int(r['n']) for r in waiting}
        for row in rows:
            row["isolated_waitlisted"]=counts.get(int(row["offering_id"]),0)
            row["waitlisted"]=row["legacy_waitlisted"]+row["isolated_waitlisted"]
    return rows
