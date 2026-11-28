"""Read-only semester planning inventory for administrators.

The database must contain Migration 18's approved 43-table schema.  SQL names
are fixed via the existing schema helper, not composed from request strings.
"""
from datetime import date, datetime, timezone
from database.query import fetch_all
from database.schema import object_name
from .semester_planner_policy import analyze_offerings, rollover_preview, MAX_OFFERINGS, _positive_id


def _day(value):
    return value.date().isoformat() if isinstance(value, datetime) else value.isoformat() if isinstance(value, date) else (str(value) if value else None)


def snapshot(source_semester_id=None, target_semester_id=None):
    terms = fetch_all(f"""SELECT SEMESTER_ID, SEMESTER_NAME, ACADEMIC_YEAR,
                               SEMESTER_START_DATE, SEMESTER_END_DATE
                        FROM {object_name('SEMESTER')}
                        ORDER BY SEMESTER_START_DATE DESC, SEMESTER_ID DESC""")
    if len(terms) > 250:
        raise ValueError('Semester inventory exceeds safe preview limit.')
    offerings = fetch_all(f"""SELECT co.OFFERING_ID, co.COURSE_ID, co.SEMESTER_ID,
                    c.COURSE_CODE, c.COURSE_NAME, co.SECTION_CODE,
                    co.SLOT_DAY, co.START_TIME, co.END_TIME, co.CAPACITY, co.OFFERING_STATUS,
                    COUNT(CASE WHEN e.ENROLLMENT_STATUS='ENROLLED' THEN 1 END) AS ENROLLED_COUNT,
                    COUNT(CASE WHEN e.ENROLLMENT_STATUS='WAITLISTED' THEN 1 END) AS WAITLISTED_COUNT,
                    COUNT(CASE WHEN e.ENROLLMENT_STATUS='COMPLETED' THEN 1 END) AS COMPLETED_COUNT
                    FROM {object_name('COURSE_OFFERING')} co
                    JOIN {object_name('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
                    LEFT JOIN {object_name('ENROLLMENT')} e ON e.OFFERING_ID=co.OFFERING_ID
                    GROUP BY co.OFFERING_ID, co.COURSE_ID, co.SEMESTER_ID, c.COURSE_CODE, c.COURSE_NAME,
                             co.SECTION_CODE, co.SLOT_DAY, co.START_TIME, co.END_TIME, co.CAPACITY, co.OFFERING_STATUS
                    ORDER BY co.SEMESTER_ID DESC, c.COURSE_CODE, co.SECTION_CODE, co.OFFERING_ID
                    FETCH FIRST {MAX_OFFERINGS+1} ROWS ONLY""")
    if len(offerings) > MAX_OFFERINGS:
        raise ValueError('Offering inventory exceeds safe preview limit.')
    ids = [int(o['offering_id']) for o in offerings]
    instructor_rows = fetch_all(f"""SELECT oi.OFFERING_ID, oi.INSTRUCTOR_ID, i.INSTRUCTOR_NAME
                              FROM {object_name('OFFERING_INSTRUCTOR')} oi
                              JOIN {object_name('INSTRUCTOR')} i ON i.INSTRUCTOR_ID=oi.INSTRUCTOR_ID
                              ORDER BY oi.OFFERING_ID, oi.INSTRUCTOR_ID""") if ids else []
    permitted = set(ids)
    by_offering = {i: [] for i in ids}
    names = {i: [] for i in ids}
    for i in instructor_rows:
        oid = int(i['offering_id'])
        if oid in permitted:
            by_offering[oid].append(int(i['instructor_id']))
            names[oid].append(str(i.get('instructor_name') or ''))
    for o in offerings:
        oid = int(o['offering_id'])
        o['instructor_ids'] = by_offering[oid]
        o['instructor_names'] = names[oid]
        for field in ('offering_id','semester_id','course_id','capacity','enrolled_count','waitlisted_count','completed_count'):
            o[field] = int(o[field] or 0)
    for s in terms:
        for f in ('semester_start_date','semester_end_date'):
            s[f] = _day(s.get(f))
        s['semester_id'] = int(s['semester_id'])
    answer = {'semesters': terms, 'offerings': offerings, 'findings': analyze_offerings(offerings),
              'read_only': True, 'checked_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'limitations': 'Planning preview only. No courses, instructors, enrollments, files, marks or history are copied. Timetable conflicts use one stored weekly slot per offering; room data and student personal conflicts are not checked.'}
    if source_semester_id is not None or target_semester_id is not None:
        if source_semester_id is None or target_semester_id is None:
            raise ValueError('Both source and target semesters are required.')
        valid = {t['semester_id'] for t in terms}
        if _positive_id(source_semester_id, 'Source semester') not in valid or _positive_id(target_semester_id, 'Target semester') not in valid:
            raise ValueError('Source or target semester is unavailable.')
        answer['rollover_proposal'] = rollover_preview(offerings, source_semester_id, target_semester_id)
    return answer
