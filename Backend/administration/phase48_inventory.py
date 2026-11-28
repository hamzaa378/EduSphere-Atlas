"""Schema inventory rules. Exact known Migration26 inventory from owner snapshot.
No database access, and no assumption that visibility proves installation.
"""
BASE_TABLES = frozenset(['ACTIVITY_LOG', 'ADMIN', 'ANNOUNCEMENT', 'ASSESSMENT_COMPONENT', 'ASSIGNMENT', 'ASSIGNMENT_SUBMISSION', 'ATTENDANCE', 'CLASS_SESSION', 'COURSE', 'COURSE_GRADE', 'COURSE_MATERIAL', 'COURSE_OFFERING', 'DEPARTMENT', 'EDU15_POST', 'EDU15_STUDY_ITEM', 'EDU15_TEAM', 'EDU15_TEAM_EVENT', 'EDU15_TEAM_MEMBER', 'EDU15_TEAM_REVISION', 'EDU18_COMPLETION', 'EDU18_LESSON', 'EDU18_MODULE', 'EDU18_NOTIFICATION', 'EDU18_STUDY_GOAL', 'EDU21_APPEAL_EVENT', 'EDU21_EMAIL_DELIVERY', 'EDU21_GRADE_APPEAL', 'EDU21_NOTICE_PREF', 'EDU27_AUTH_SESSION', 'EDU31_ASSESSMENT_DRAFT', 'EDU31_GRADE_AMENDMENT', 'EDU36_SUBMISSION_REQUEST', 'ENROLLMENT', 'EXAM', 'GRADE_SCALE', 'GRADING_SCHEME', 'INSTRUCTOR', 'LMS_USER', 'OFFERING_INSTRUCTOR', 'PROGRAM', 'QUESTION', 'QUESTION_KEYWORD', 'QUESTION_NUMERIC_RULE', 'QUESTION_OPTION', 'QUIZ', 'QUIZ_ATTEMPT', 'QUIZ_GRADING', 'QUIZ_QUESTION', 'QUIZ_QUESTION_GRADE', 'QUIZ_RESPONSE', 'QUIZ_RESPONSE_MATCH', 'QUIZ_RESPONSE_OPTION', 'QUIZ_RESPONSE_ORDER', 'SEMESTER', 'STUDENT', 'STUDENT_MARK'])
ADDITIONS = {27: frozenset({'EDU41_WAITLIST'}), 28: frozenset({'EDU45_PROGRAM_PLAN','EDU45_OFFERING_PLAN','EDU45_PROJECT','EDU45_MILESTONE'}), 29: frozenset(), 30: frozenset({'EDU47_REG_HOLD'})}
MARKERS = {
    27: frozenset(['CK_E41_POLICY_JSON', 'EDU41_POLICY_JSON', 'FK_E41_WAIT_OFFER', 'FK_E41_WAIT_STUDENT', 'IX_E41_WAIT_FIFO', 'IX_E41_WAIT_STUDENT', 'PK_E41_WAITLIST', 'UQ_E41_WAITLIST']),
    28: frozenset(['CK_E45_MILE_FEEDBACK', 'CK_E45_MILE_NO', 'CK_E45_MILE_STATUS', 'CK_E45_OFFER_JSON', 'CK_E45_OFFER_REV', 'CK_E45_PROGRAM_JSON', 'CK_E45_PROGRAM_REV', 'CK_E45_PROJ_KIND', 'CK_E45_PROJ_REV', 'CK_E45_PROJ_STATUS', 'FK_E45_MILESTONE', 'FK_E45_OFFERING', 'FK_E45_OFFER_PROG', 'FK_E45_PROGRAM', 'FK_E45_PROJ_STUDENT', 'FK_E45_PROJ_SUP', 'FK_E45_PROJ_TERM', 'IX_E45_OFFER_PROG', 'IX_E45_PROJ_SUP', 'IX_E45_PROJ_TERM', 'PK_E45_MILESTONE', 'PK_E45_OFFERING', 'PK_E45_PROGRAM', 'PK_E45_PROJECT', 'TRG_E45_MILE_GUARD', 'TRG_E45_PROJECT_GUARD']),
    29: frozenset(['TRG_E46_DUP_ACTIVE', 'TRG_E46_OFFER_CONTEXT']),
    30: frozenset(['CK_E47_HOLD_CATEGORY', 'CK_E47_HOLD_REV', 'CK_E47_HOLD_STATUS', 'FK_E47_HOLD_ACTOR', 'FK_E47_HOLD_STUDENT', 'FK_E47_HOLD_TERM', 'IX_E47_HOLD_TERM', 'PK_E47_HOLD', 'TRG_E47_ENROLL_HOLD', 'TRG_E47_HOLD_WRITE']),
}

def expected_tables(stage):
    if stage not in range(26,31): raise ValueError('Unsupported stage')
    return BASE_TABLES.union(*(v for k,v in ADDITIONS.items() if k<=stage))

def expected_markers(stage):
    return frozenset().union(*(v for k,v in MARKERS.items() if k<=stage))

def owner_stage(tables,markers):
    matches=[n for n in range(26,31) if set(tables)==expected_tables(n) and set(markers)==expected_markers(n)]
    if len(matches)!=1: raise ValueError('Unknown or partial schema; inspect, do not retry DDL')
    return matches[0]

def visible_schema(names, flags):
    names=set(names)
    stages=[n for n in (26,27,28,30) if names==expected_tables(n)]
    stage=stages[0] if stages else None
    features=[]
    for key,required in [('registration',27),('academic',28),('holds',30)]:
        available=expected_tables(required)-BASE_TABLES <= names
        active=bool(flags.get(key,False))
        features.append({'name':key,'configured':active,'tables_visible':available,
                         'status':'REVIEW' if active and not available else 'CONFIGURED' if active else 'DISABLED'})
    return {'status':'PASS' if stage is not None and all(f['status']!='REVIEW' for f in features) else 'REVIEW',
            'visible_table_count':len(names),'visible_stage': '28 or 29' if stage==28 else str(stage) if stage else 'Unknown',
            'features':features,'missing_baseline_tables':sorted(BASE_TABLES-names),
            'unexpected_tables':sorted(names-expected_tables(30)),
            'note':'Table visibility only; feature flags do not establish successful migration, triggers, grants, backup or recovery.'}

def compare_upgrade(before, after, stage):
    if set(before)!=expected_tables(stage-1) or set(after)!=expected_tables(stage):
        raise ValueError('Unexpected table inventory')
    if any(after[k]!=v for k,v in before.items()): raise ValueError('Existing row counts changed')
    if any(after[k]!=0 for k in ADDITIONS[stage]): raise ValueError('New tables not empty')
