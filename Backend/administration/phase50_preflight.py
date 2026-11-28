"""Read-only application-account checks. No owner login, DDL, DML or secrets in report."""
from .phase48_inventory import expected_tables, visible_schema

# Explicit, source-controlled projections used by academic services. Zero-row probes
# establish SELECT/column accessibility, not business behavior or DML privileges.
PROBES = {
    26: {'STUDENT': ('STUDENT_ID','STUDENT_NAME','PROGRAM_ID'),
         'ENROLLMENT': ('ENROLLMENT_ID','STUDENT_ID','OFFERING_ID','ENROLLMENT_STATUS'),
         'COURSE_GRADE': ('ENROLLMENT_ID','GRADE_CODE','PUBLISHED_AT'),
         'GRADE_SCALE': ('GRADE_CODE','GRADE_POINT'),
         'COURSE_OFFERING': ('OFFERING_ID','COURSE_ID','SEMESTER_ID'),
         'EDU36_SUBMISSION_REQUEST': ('REQUEST_KEY',),
         'QUIZ_ATTEMPT': ('ATTEMPT_ID',)},
    27: {'SEMESTER': ('EDU41_POLICY_JSON',), 'EDU41_WAITLIST': ('STUDENT_ID','OFFERING_ID')},
    28: {'EDU45_PROGRAM_PLAN': ('PROGRAM_ID',), 'EDU45_OFFERING_PLAN': ('OFFERING_ID',),
         'EDU45_PROJECT': ('STUDENT_ID','SEMESTER_ID'), 'EDU45_MILESTONE': ('STUDENT_ID','SEMESTER_ID')},
    30: {'EDU47_REG_HOLD': ('STUDENT_ID','SEMESTER_ID','STATUS','REVISION')},
}

def assess(stage, names, invalid, flags, probe):
    expected = expected_tables(stage)
    names = set(names)
    visibility = visible_schema(names, flags)
    failures = []
    if names != expected:
        failures.append('Exact expected application table visibility mismatch')
    if type(invalid) is not int or invalid != 0:
        failures.append('Visible invalid objects require review')
    if visibility['status'] != 'PASS':
        failures.append('Schema visibility or feature configuration requires review')
    results = []
    for threshold, tables in PROBES.items():
        if stage < threshold:
            continue
        for table, columns in tables.items():
            try:
                probe(table, columns)
                results.append({'table':table, 'status':'PASS'})
            except Exception:
                results.append({'table':table, 'status':'REVIEW'})
                failures.append('SELECT projection unavailable: '+table)
    return {'status':'PASS' if not failures else 'REVIEW', 'expected_stage':stage,
            'visibility':visibility, 'projections':results, 'failures':failures,
            'note':'Read-only app-account check; not owner audit, trigger, DML, migration, recovery or UI acceptance.'}
