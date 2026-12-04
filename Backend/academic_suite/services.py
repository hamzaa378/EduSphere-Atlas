"""Phase 31 bounded, role-scoped academic workflows.

All identifiers are bound parameters; no answer text or hidden tests leave these APIs.
Changing an existing STUDENT_MARK requires an approved, independently-reviewed
request. Course reuse creates unpopulated assessment *components*, not exams.
"""
import json
from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError, NotFoundError
from database.query import fetch_one, fetch_all, execute, execute_procedure
from database.connection import oracle_transaction
from database.schema import object_name as t
from . import policy
from .phase51_coverage import coverage
from learning.services import _offering_access


def valid(fn, *args):
    try:
        return fn(*args)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def _teacher(user, offering_id):
    if getattr(user, 'role', '') != 'INSTRUCTOR':
        raise PermissionDeniedError('Only assigned instructors may author this class.')
    return _offering_access(user, offering_id, edit=True)


def _staff(user, offering_id):
    if getattr(user,'role','') == 'ADMIN':
        return valid(policy.identifier, offering_id, 'offering_id')
    if getattr(user,'role','') != 'INSTRUCTOR':
        raise PermissionDeniedError('Only authorized teaching staff may view these records.')
    return _offering_access(user, offering_id)


def _question_access(user, draft):
    from quiz.repository import get_question, question_access_for_instructor
    ids = {qid for section in draft['sections'] for qid in section['question_ids']}
    if len(ids) > 500:
        raise ValidationError('Draft exceeds question-bank limits.')
    for qid in ids:
        if not get_question(qid) or not question_access_for_instructor(
                qid, user.instructor_id, user.user_id, edit=False):
            # Same result for missing and inaccessible questions.
            raise PermissionDeniedError('The draft references an unavailable question.')


def _lock_draft_questions(drafts):
    # Shared lock with bank removal; revalidate after entering the transaction.
    ids=sorted({qid for draft in drafts for section in draft['sections'] for qid in section['question_ids']})
    for qid in ids:
        if not fetch_one(f'SELECT QUESTION_ID FROM {t("QUESTION")} WHERE QUESTION_ID=? FOR UPDATE',(qid,)):
            raise BusinessRuleError('A question was removed before the draft could be saved.')


def _draft_for_user(user, draft_id, lock=False):
    did = valid(policy.identifier,draft_id,'draft_id')
    row=fetch_one(f'''SELECT DRAFT_ID,OFFERING_ID,AUTHOR_USER_ID,TITLE,CONFIG_JSON,
            STATUS,ROW_VERSION,UPDATED_AT FROM {t('EDU31_ASSESSMENT_DRAFT')}
            WHERE DRAFT_ID=? {'FOR UPDATE' if lock else ''}''',(did,))
    if not row:
        raise NotFoundError('Assessment draft not found.')
    _teacher(user,row['offering_id'])
    if int(row['author_user_id']) != int(user.user_id):
        raise PermissionDeniedError('Only the author can edit this draft.')
    return row


def list_drafts(user, offering_id):
    oid=_teacher(user,offering_id)
    rows=fetch_all(f'''SELECT DRAFT_ID,TITLE,STATUS,ROW_VERSION,UPDATED_AT
         FROM {t('EDU31_ASSESSMENT_DRAFT')} WHERE OFFERING_ID=?
         AND AUTHOR_USER_ID=? ORDER BY DRAFT_ID DESC FETCH FIRST 100 ROWS ONLY''',
         (oid,int(user.user_id)))
    return {'drafts':rows,'limit':100}


def save_draft(user,offering_id,payload):
    oid=_teacher(user,offering_id)
    draft=valid(policy.assessment_draft,payload)
    _question_access(user,draft)
    with oracle_transaction():
        fetch_one(f'SELECT OFFERING_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(oid,))
        _lock_draft_questions([draft])
        _teacher(user,oid)
        _question_access(user,draft)
        execute(f'''INSERT INTO {t('EDU31_ASSESSMENT_DRAFT')}
          (OFFERING_ID,AUTHOR_USER_ID,TITLE,CONFIG_JSON) VALUES (?,?,?,?)''',
          (oid,int(user.user_id),draft['title'],policy.canonical_draft(draft)))
        row=fetch_one(f'''SELECT DRAFT_ID FROM {t('EDU31_ASSESSMENT_DRAFT')}
           WHERE OFFERING_ID=? AND AUTHOR_USER_ID=? ORDER BY DRAFT_ID DESC FETCH FIRST 1 ROW ONLY''',
           (oid,int(user.user_id)))
    return {'draft_id':int(row['draft_id']),'status':'DRAFT','selected_count':draft['selected_count'],
            'planned_total_marks':draft['planned_total_marks'],
            'official_randomization_executable':False}


def draft_detail(user,draft_id):
    row=_draft_for_user(user,draft_id)
    return {'draft_id':row['draft_id'],'status':row['status'],'version':row['row_version'],
            'configuration':json.loads(row['config_json'])}


def update_draft(user,draft_id,payload):
    if not isinstance(payload,dict) or 'version' not in payload or 'draft' not in payload:
        raise ValidationError('A draft and expected version are required.')
    version=valid(policy.identifier,payload['version'],'version')
    draft=valid(policy.assessment_draft,payload['draft'])
    _question_access(user,draft)
    with oracle_transaction():
        row=_draft_for_user(user,draft_id,lock=True)
        if row['status']!='DRAFT' or int(row['row_version'])!=version:
            raise BusinessRuleError('Draft changed since it was loaded. Reload before saving.')
        _lock_draft_questions([draft])
        _teacher(user,row['offering_id'])
        _question_access(user,draft)
        changed=execute(f'''UPDATE {t('EDU31_ASSESSMENT_DRAFT')}
            SET TITLE=?,CONFIG_JSON=?,ROW_VERSION=ROW_VERSION+1,UPDATED_AT=SYSTIMESTAMP
            WHERE DRAFT_ID=? AND ROW_VERSION=? AND STATUS='DRAFT' ''',
            (draft['title'],policy.canonical_draft(draft),int(row['draft_id']),version))
        if changed!=1:raise BusinessRuleError('Draft update conflict.')
    return {'draft_id':int(row['draft_id']),'version':version+1,'status':'DRAFT'}


def gradebook(user,offering_id,missing='exclude', enrollment_id=None):
    oid=_staff(user,offering_id)
    if missing not in ('exclude','zero'):raise ValidationError('Invalid missing-score policy.')
    components=fetch_all(f'''SELECT c.COMPONENT_ID,c.COMPONENT_NAME,c.COMPONENT_TYPE,c.WEIGHT_PERCENTAGE,c.MAX_MARKS
       FROM {t('GRADING_SCHEME')} gs JOIN {t('ASSESSMENT_COMPONENT')} c ON c.SCHEME_ID=gs.SCHEME_ID
       WHERE gs.OFFERING_ID=? ORDER BY c.COMPONENT_ID FETCH FIRST 201 ROWS ONLY''',(oid,))
    if len(components)>200:raise BusinessRuleError('Gradebook exceeds the safe component limit.')
    params=[oid]
    only=''
    if enrollment_id is not None:
        only=' AND e.ENROLLMENT_ID=?'
        params.append(valid(policy.identifier,enrollment_id,'enrollment_id'))
    enrollments=fetch_all(f'''SELECT e.ENROLLMENT_ID,e.STUDENT_ID
       FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=?
       AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') {only}
       ORDER BY e.ENROLLMENT_ID FETCH FIRST 201 ROWS ONLY''',tuple(params))
    if len(enrollments)>200:raise BusinessRuleError('Use a smaller course roster or request a single enrollment.')
    # Bound the mark scan to the requested enrollment when the instructor drills in.
    # Oracle uses bound parameters; never interpolate user-provided identifiers.
    mark_filter = ' AND e.ENROLLMENT_ID=?' if enrollment_id is not None else ''
    mark_params = (oid, valid(policy.identifier,enrollment_id,'enrollment_id')) if enrollment_id is not None else (oid,)
    marks=fetch_all(f'''SELECT m.MARK_ID,m.ENROLLMENT_ID,m.COMPONENT_ID,m.MARKS_OBTAINED
       FROM {t('STUDENT_MARK')} m
       JOIN {t('ENROLLMENT')} e ON e.ENROLLMENT_ID=m.ENROLLMENT_ID
       WHERE e.OFFERING_ID=? AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') {mark_filter} FETCH FIRST 40001 ROWS ONLY''',mark_params)
    if len(marks)>40000:
        raise BusinessRuleError('Gradebook exceeds the safe marks limit; request a smaller cohort.')
    maps={}; mark_ids={}
    eligible_ids={int(e['enrollment_id']) for e in enrollments}
    component_meta={int(c['component_id']):c for c in components}
    for row in marks:
        enrollment=int(row['enrollment_id']);component=int(row['component_id'])
        if enrollment not in eligible_ids or component not in component_meta or (enrollment,component) in mark_ids:
            raise BusinessRuleError('Inconsistent gradebook records; refresh or request administrator review.')
        maps.setdefault(enrollment,{})[component]=row['marks_obtained']
        mark_ids[(enrollment,component)]=int(row['mark_id'])
    results=[]
    for e in enrollments:
        eid=int(e['enrollment_id'])
        entry=valid(policy.weighted_total,components,maps.get(eid,{}),missing)
        # Mark IDs are only returned by the already instructor/admin-restricted gradebook.
        # They make review requests discoverable without any student-facing data path.
        for item in entry['components']:
            cid=int(item['component_id']);meta=component_meta[cid]
            item.update({'component_name':meta['component_name'],
                         'component_type':meta['component_type'],
                         'mark_id':mark_ids.get((eid,cid)) if item['has_mark'] else None})
        results.append({'enrollment_id':eid,'student_id':int(e['student_id']),**entry})
    return {'offering_id':oid,'missing_policy':missing,'students':results,'component_count':len(components),
            'coverage':valid(coverage,components,results),
            'note':'Private instructor preview only. No marks are published or changed.'}


def _mark(mark_id,lock=False):
    mid=valid(policy.identifier,mark_id,'mark_id')
    row=fetch_one(f'''SELECT m.MARK_ID,m.COMPONENT_ID,m.ENROLLMENT_ID,m.MARKS_OBTAINED,
       c.MAX_MARKS,c.COMPONENT_TYPE,gs.OFFERING_ID,e.ENROLLMENT_STATUS
       FROM {t('STUDENT_MARK')} m
       JOIN {t('ASSESSMENT_COMPONENT')} c ON c.COMPONENT_ID=m.COMPONENT_ID
       JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=c.SCHEME_ID
       JOIN {t('ENROLLMENT')} e ON e.ENROLLMENT_ID=m.ENROLLMENT_ID AND e.OFFERING_ID=gs.OFFERING_ID
       WHERE m.MARK_ID=? {'FOR UPDATE OF m.MARKS_OBTAINED' if lock else ''}''',(mid,))
    if not row:raise NotFoundError('Recorded mark not found.')
    return row


def request_amendment(user,mark_id,proposed_marks,reason):
    if getattr(user,'role',None)!='INSTRUCTOR':
        raise PermissionDeniedError('Only an assigned instructor may request a mark correction.')
    row=_mark(mark_id)
    _offering_access(user,int(row['offering_id']))  # Allow corrections after a course closes
    if row['enrollment_status'] not in ('ENROLLED','COMPLETED'):raise BusinessRuleError('Enrollment is not eligible for correction.')
    if str(row['component_type']).upper()=='QUIZ':
        raise BusinessRuleError('Quiz grades must be reviewed through quiz grading; manual amendment is blocked.')
    value=valid(policy.score,proposed_marks,row['max_marks'])
    reason=valid(policy.text,reason,'Reason',20,1000)
    if value==valid(policy.score,row['marks_obtained']):
        raise ValidationError('The proposed mark is unchanged.')
    with oracle_transaction():
        if not fetch_one(f"SELECT ENROLLMENT_ID FROM {t('ENROLLMENT')} WHERE ENROLLMENT_ID=? FOR UPDATE",(int(row['enrollment_id']),)):
            raise NotFoundError('Enrollment not found.')
        locked=_mark(mark_id,lock=True)
        _offering_access(user,int(locked['offering_id']))
        if locked['enrollment_status'] not in ('ENROLLED','COMPLETED') or locked['enrollment_id']!=row['enrollment_id'] or locked['component_id']!=row['component_id']:
            raise BusinessRuleError('Enrollment or component changed. Reload.')
        if locked['component_type']=='QUIZ' or locked['max_marks']!=row['max_marks'] or locked['offering_id']!=row['offering_id']:
            raise BusinessRuleError('Assessment changed. Reload.')
        valid(policy.score,value,locked['max_marks'])
        if valid(policy.score,locked['marks_obtained'])!=valid(policy.score,row['marks_obtained']):
            raise BusinessRuleError('The official mark changed. Reload before requesting a correction.')
        execute(f'''INSERT INTO {t('EDU31_GRADE_AMENDMENT')}
          (MARK_ID,EXPECTED_MARKS,PROPOSED_MARKS,REQUESTED_BY_USER_ID,REASON)
          VALUES (?,?,?,?,?)''',(int(row['mark_id']),row['marks_obtained'],value,int(user.user_id),reason))
        rec=fetch_one(f'''SELECT REQUEST_ID FROM {t('EDU31_GRADE_AMENDMENT')}
          WHERE MARK_ID=? AND STATUS='PENDING' ''',(int(row['mark_id']),))
    return {'request_id':int(rec['request_id']),'status':'PENDING','official_mark_changed':False}


def amendment_queue(user,status='PENDING'):
    if getattr(user,'role',None)!='ADMIN':
        raise PermissionDeniedError('Only administrators may review grade amendments.')
    if status not in ('PENDING','APPROVED','REJECTED'):raise ValidationError('Invalid status filter.')
    rows=fetch_all(f'''SELECT REQUEST_ID,MARK_ID,EXPECTED_MARKS,PROPOSED_MARKS,
       REQUESTED_BY_USER_ID,REASON,STATUS,DECIDED_BY_USER_ID,DECISION_NOTE,
       CREATED_AT,DECIDED_AT FROM {t('EDU31_GRADE_AMENDMENT')}
       WHERE STATUS=? ORDER BY REQUEST_ID DESC FETCH FIRST 100 ROWS ONLY''',(status,))
    return {'requests':rows,'status':status}


def decide_amendment(user,request_id,decision,note):
    if getattr(user,'role',None)!='ADMIN':
        raise PermissionDeniedError('An administrator must independently approve mark corrections.')
    if decision not in ('APPROVED','REJECTED'):raise ValidationError('Decision must be APPROVED or REJECTED.')
    note=valid(policy.text,note,'Decision note',15,1000)
    rid=valid(policy.identifier,request_id,'request_id')
    with oracle_transaction():
        row=fetch_one(f'''SELECT REQUEST_ID,MARK_ID,EXPECTED_MARKS,PROPOSED_MARKS,
              REQUESTED_BY_USER_ID,STATUS FROM {t('EDU31_GRADE_AMENDMENT')}
              WHERE REQUEST_ID=? FOR UPDATE''',(rid,))
        if not row:raise NotFoundError('Grade amendment request not found.')
        if row['status']!='PENDING':raise BusinessRuleError('This request has already been decided.')
        if int(row['requested_by_user_id'])==int(user.user_id):
            raise PermissionDeniedError('The requesting user cannot approve their own correction.')
        peek=_mark(row['mark_id'])
        # Maintain the same enrollment -> mark lock order as normal grading.
        if not fetch_one(f'SELECT ENROLLMENT_ID FROM {t("ENROLLMENT")} '
                  'WHERE ENROLLMENT_ID=? FOR UPDATE',(int(peek['enrollment_id']),)):
            raise NotFoundError('Enrollment not found.')
        locked=_mark(row['mark_id'],lock=True)
        if valid(policy.score,locked['marks_obtained'])!=valid(policy.score,row['expected_marks']):
            raise BusinessRuleError('Official mark changed since the request. No amendment was applied.')
        if decision=='APPROVED':
            if locked['enrollment_status'] not in ('ENROLLED','COMPLETED') or locked['enrollment_id']!=peek['enrollment_id'] or locked['component_id']!=peek['component_id']:
                raise BusinessRuleError('Enrollment or component changed. Reload.')
            if locked['component_type']=='QUIZ':raise BusinessRuleError('Quiz corrections must use quiz review.')
            valid(policy.score,row['proposed_marks'],locked['max_marks'])
            updated=execute(f'''UPDATE {t('STUDENT_MARK')} SET MARKS_OBTAINED=?,
                RECORDED_BY_USER_ID=?,RECORDED_AT=SYSTIMESTAMP
                WHERE MARK_ID=? AND MARKS_OBTAINED=?''',
                (row['proposed_marks'],int(user.user_id),int(row['mark_id']),row['expected_marks']))
            if updated!=1:raise BusinessRuleError('Concurrent grade change detected.')
            published=fetch_one(f'SELECT COURSE_GRADE_ID FROM {t("COURSE_GRADE")} '
                                'WHERE ENROLLMENT_ID=?',(int(locked['enrollment_id']),))
            if published:
                # A published course grade must be recalculated *atomically*.
                # Failure in the existing Oracle publication procedure rolls
                # back both the amended mark and the approval decision.
                from .reconciliation import reconcile
                evidence=reconcile(user,int(locked['offering_id']),enrollment_id=int(locked['enrollment_id']))['students'][0]
                if set(evidence['blockers'])-{'PUBLISHED_GRADE_MISMATCH'} or not evidence['proposed_grade']:
                    raise BusinessRuleError('Resolve reconciliation blockers before recalculating a published grade.')
                execute_procedure(t('PR_PUBLISH_GRADE'),(int(locked['enrollment_id']),))
                current=reconcile(user,int(locked['offering_id']),enrollment_id=int(locked['enrollment_id']))['students'][0]
                if not current['ready'] or current['published_grade']!=evidence['proposed_grade']:
                    raise BusinessRuleError('Recalculated grade failed reconciliation.')
        changed=execute(f'''UPDATE {t('EDU31_GRADE_AMENDMENT')}
            SET STATUS=?,DECIDED_BY_USER_ID=?,DECISION_NOTE=?,DECIDED_AT=SYSTIMESTAMP
            WHERE REQUEST_ID=? AND STATUS='PENDING' ''',(decision,int(user.user_id),note,rid))
        if changed!=1:raise BusinessRuleError('Concurrent amendment decision.')
        execute_procedure(t('PR_LOG_ACTIVITY'),(int(user.user_id),'GRADE_AMENDMENT_DECIDED',f"request={rid}; mark={row['mark_id']}; decision={decision}; before={row['expected_marks']}; proposed={row['proposed_marks']}",None))
    return {'request_id':rid,'status':decision,'official_mark_changed':decision=='APPROVED'}



RECOVERY_CATALOG_LIMIT = 200


def recovery_options(user):
    """Minimal, student-owned recovery choices; no marks, responses or test cases.

    IDs are internal API handles used by the selected activity. The caller never
    needs to type or know them. Enrollment is checked in Oracle, not in the UI.
    Both lists are capped to prevent unbounded academic-history responses.
    """
    if getattr(user, 'role', None) != 'STUDENT' or not getattr(user, 'student_id', None):
        raise PermissionDeniedError('Only students can view their recovery activities.')
    student_id = int(user.student_id)
    assignments = fetch_all(f"""SELECT a.ASSIGNMENT_ID, a.ASSIGNMENT_TITLE,
           a.DUE_DATE, e.OFFERING_ID, c.COURSE_CODE, c.COURSE_NAME
        FROM {t('ASSIGNMENT')} a
        LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
        LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        JOIN {t('ENROLLMENT')} e ON e.OFFERING_ID=COALESCE(gs.OFFERING_ID,a.OFFERING_ID)
        JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=e.OFFERING_ID
        JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
        WHERE e.STUDENT_ID=? AND e.ENROLLMENT_STATUS='ENROLLED'
        ORDER BY c.COURSE_CODE, a.DUE_DATE DESC NULLS LAST, a.ASSIGNMENT_ID DESC
        FETCH FIRST 201 ROWS ONLY""", (student_id,))
    attempts = fetch_all(f"""SELECT qa.ATTEMPT_ID,qa.ATTEMPT_NO,qa.SUBMITTED_AT,
           q.QUIZ_ID,q.QUIZ_TITLE,co.OFFERING_ID,c.COURSE_CODE,c.COURSE_NAME
        FROM {t('QUIZ_ATTEMPT')} qa
        JOIN {t('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
        LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
        LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=COALESCE(gs.OFFERING_ID,q.OFFERING_ID)
        JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
        WHERE qa.STUDENT_ID=?
        ORDER BY qa.ATTEMPT_ID DESC FETCH FIRST 201 ROWS ONLY""", (student_id,))
    if len(assignments) > RECOVERY_CATALOG_LIMIT or len(attempts) > RECOVERY_CATALOG_LIMIT:
        raise BusinessRuleError('Recovery history is too large for this view. Open the activity from its course instead.')
    # Strict projection: never serialize full database rows or grading metadata.
    return {
        'assignments': [{
            'id': int(row['assignment_id']), 'title': str(row['assignment_title']),
            'course_code': str(row['course_code']), 'course_name': str(row['course_name']),
            'offering_id': int(row['offering_id']), 'due_date': row.get('due_date'),
        } for row in assignments],
        'quizzes': [{
            'id': int(row['attempt_id']), 'quiz_id': int(row['quiz_id']),
            'title': str(row['quiz_title']), 'attempt_no': int(row['attempt_no']),
            'course_code': str(row['course_code']), 'course_name': str(row['course_name']),
            'offering_id': int(row['offering_id']),
            'submitted': row.get('submitted_at') is not None,
        } for row in attempts],
        'limit_per_kind': RECOVERY_CATALOG_LIMIT,
    }

def recovery_receipt(user,attempt_id):
    """Authoritative quiz recovery state; no saved answers or unreleased marks."""
    if getattr(user,'role',None)!='STUDENT' or not getattr(user,'student_id',None):
        raise PermissionDeniedError('Only the attempt owner can recover a quiz.')
    aid=valid(policy.identifier,attempt_id,'attempt_id')
    row=fetch_one(f'''SELECT a.ATTEMPT_ID,a.STUDENT_ID,a.SUBMITTED_AT,a.QUIZ_ID,
       a.STARTED_AT,q.CLOSE_AT,q.DURATION_MINUTES,
       CASE WHEN a.SUBMITTED_AT IS NOT NULL THEN 'ALREADY_SUBMITTED'
            WHEN q.CLOSE_AT IS NOT NULL AND SYSTIMESTAMP>q.CLOSE_AT THEN 'QUIZ_CLOSED'
            WHEN q.DURATION_MINUTES IS NOT NULL AND SYSTIMESTAMP>
               a.STARTED_AT+NUMTODSINTERVAL(q.DURATION_MINUTES,'MINUTE') THEN 'DURATION_EXPIRED'
            ELSE 'READY' END AS SUBMISSION_STATE
       FROM {t('QUIZ_ATTEMPT')} a JOIN {t('QUIZ')} q ON q.QUIZ_ID=a.QUIZ_ID
       WHERE a.ATTEMPT_ID=? AND a.STUDENT_ID=?''',(aid,int(user.student_id)))
    if not row:raise NotFoundError('No accessible attempt found.')
    count=fetch_one(f'''SELECT COUNT(*) AS N FROM {t('QUIZ_RESPONSE')} WHERE ATTEMPT_ID=?''',(aid,))
    return {'attempt_id':aid,'quiz_id':int(row['quiz_id']),
       'status':policy.safe_receipt_state(row['submitted_at'],row['submission_state']),
       'saved_response_count':int(count['n']),
       'server_acknowledged':True,'answers_included':False,
       'message':'Server state is authoritative. A local draft is not proof of submission.'}


def assignment_receipt(user,assignment_id):
    if getattr(user,'role',None)!='STUDENT' or not getattr(user,'student_id',None):
        raise PermissionDeniedError('Only a student can view their submission receipt.')
    aid=valid(policy.identifier,assignment_id,'assignment_id')
    sid=int(user.student_id)
    # A receipt is available only for an enrolled activity or the student's own
    # historical submission. Both cases require an Oracle-side ownership check.
    permitted=fetch_one(f'''SELECT a.ASSIGNMENT_ID FROM {t('ASSIGNMENT')} a
       LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
       LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
       WHERE a.ASSIGNMENT_ID=? AND (
         EXISTS (SELECT 1 FROM {t('ENROLLMENT')} e
             WHERE e.STUDENT_ID=? AND e.ENROLLMENT_STATUS='ENROLLED'
               AND e.OFFERING_ID=COALESCE(gs.OFFERING_ID,a.OFFERING_ID))
         OR EXISTS (SELECT 1 FROM {t('ASSIGNMENT_SUBMISSION')} own
             WHERE own.ASSIGNMENT_ID=a.ASSIGNMENT_ID AND own.STUDENT_ID=?))''', (aid,sid,sid))
    if not permitted:
        raise NotFoundError('No accessible assignment found.')
    rows=fetch_all(f'''SELECT s.SUBMISSION_ID,s.SUBMISSION_VERSION,s.SUBMISSION_STATUS,s.SUBMITTED_AT
       FROM {t('ASSIGNMENT_SUBMISSION')} s WHERE s.ASSIGNMENT_ID=? AND s.STUDENT_ID=?
       ORDER BY s.SUBMISSION_VERSION DESC FETCH FIRST 10 ROWS ONLY''',(aid,sid))
    return {'assignment_id':aid,'submissions':rows,'server_acknowledged':True,
            'message':'The server records listed here are authoritative; retry only after checking the latest version.'}


def _reusable_private_drafts(user, source, target):
    # Sanitize author-owned plans; stale/inaccessible questions block the copy.
    existing=fetch_one(f'''SELECT COUNT(*) AS N FROM {t('EDU31_ASSESSMENT_DRAFT')}
        WHERE OFFERING_ID=?''',(target,))
    if int(existing['n']):
        raise BusinessRuleError('Destination already has assessment drafts; choose an empty section.')
    rows=fetch_all(f'''SELECT TITLE,CONFIG_JSON FROM {t('EDU31_ASSESSMENT_DRAFT')}
        WHERE OFFERING_ID=? AND AUTHOR_USER_ID=? AND STATUS='DRAFT'
        ORDER BY DRAFT_ID FETCH FIRST 21 ROWS ONLY''',(source,int(user.user_id)))
    if len(rows)>20:raise BusinessRuleError('More than 20 private drafts; copy a smaller set manually.')
    result=[]
    for row in rows:
        try:
            raw=json.loads(row['config_json'])
            # Discard stored derived fields; revalidate every allowed input.
            accepted={key:raw[key] for key in ('title','instructions','mode','sections') if key in raw}
            draft=valid(policy.assessment_draft,accepted)
        except (TypeError,ValueError,KeyError) as exc:
            raise BusinessRuleError('One source draft needs repair before reuse.') from exc
        _question_access(user,draft)
        result.append(draft)
    return result


def course_reuse(user,source_id,target_id,dry_run=True,include_learning=False,include_assessment_drafts=False):
    """Clone *only* scheme/component definitions and independently drafted lessons.

    No enrollment, recorded marks, actual quizzes, question content, hidden tests,
    attempts, submissions or student names are copied. Optional author-owned
    private assessment drafts remain non-executable proposals.
    """
    if any(type(flag) is not bool for flag in (dry_run,include_learning,include_assessment_drafts)):
        raise ValidationError('Course reuse options must be boolean.')
    if getattr(user, 'role', '') != 'INSTRUCTOR':
        raise PermissionDeniedError('Only assigned instructors may reuse courses.')
    source=_offering_access(user,source_id)
    target=_teacher(user,target_id)
    if source==target:raise ValidationError('Source and destination must differ.')
    def inspect():
        source_scheme=fetch_one(f'''SELECT SCHEME_ID,SCHEME_NAME FROM {t('GRADING_SCHEME')}
            WHERE OFFERING_ID=?''',(source,))
        if not source_scheme:raise BusinessRuleError('Source has no grading scheme.')
        existing=fetch_one(f'''SELECT COUNT(*) AS N FROM {t('GRADING_SCHEME')}
            WHERE OFFERING_ID=?''',(target,))
        if int(existing['n']):raise BusinessRuleError('Target already has a grading scheme.')
        enrollments=fetch_one(f'''SELECT COUNT(*) AS N FROM {t('ENROLLMENT')}
            WHERE OFFERING_ID=?''',(target,))
        if int(enrollments['n']):
            raise BusinessRuleError('Destination has enrolled or historical students; use a fresh teaching section.')
        components=fetch_all(f'''SELECT COMPONENT_NAME,COMPONENT_TYPE,WEIGHT_PERCENTAGE,MAX_MARKS
            FROM {t('ASSESSMENT_COMPONENT')} WHERE SCHEME_ID=? ORDER BY COMPONENT_ID
            FETCH FIRST 201 ROWS ONLY''',(int(source_scheme['scheme_id']),))
        if len(components)>200:raise BusinessRuleError('Too many components to copy safely.')
        valid(policy.weighted_total,[dict(c,component_id=i+1) for i,c in enumerate(components)],{},'zero')
        return source_scheme,components
    if dry_run:
        sch,cs=inspect()
        cloned=_reusable_private_drafts(user,source,target) if include_assessment_drafts else []
        learning=None
        if include_learning:
            from learning.services import copy_learning_path
            learning=copy_learning_path(user,target,{'source_offering_id':source,'dry_run':True})
        return {'dry_run':True,'scheme_name':sch['scheme_name'],'component_count':len(cs),
                'assessment_draft_count':len(cloned),
                'assessment_draft_titles':[row['title'] for row in cloned],
                'learning':learning,
                'note':'Copies unpopulated grading definitions, optional private assessment plans and draft learning content. No live exams, assignments, answers, or student records.'}
    with oracle_transaction():
        for oid in sorted([source,target]):
            fetch_one(f'''SELECT OFFERING_ID FROM {t('COURSE_OFFERING')} WHERE OFFERING_ID=? FOR UPDATE''',(oid,))
        _offering_access(user,source)
        _teacher(user,target)
        sch,cs=inspect()
        cloned=_reusable_private_drafts(user,source,target) if include_assessment_drafts else []
        _lock_draft_questions(cloned)
        execute(f'''INSERT INTO {t('GRADING_SCHEME')}(OFFERING_ID,SCHEME_NAME) VALUES (?,?)''',
                (target,sch['scheme_name']))
        dst=fetch_one(f'''SELECT SCHEME_ID FROM {t('GRADING_SCHEME')} WHERE OFFERING_ID=?''',(target,))
        for c in cs:
            execute(f'''INSERT INTO {t('ASSESSMENT_COMPONENT')}
               (SCHEME_ID,COMPONENT_NAME,COMPONENT_TYPE,WEIGHT_PERCENTAGE,MAX_MARKS)
               VALUES (?,?,?,?,?)''',
               (int(dst['scheme_id']),c['component_name'],c['component_type'],
                c['weight_percentage'],c['max_marks']))
        for draft in cloned:
            execute(f'''INSERT INTO {t('EDU31_ASSESSMENT_DRAFT')}
                (OFFERING_ID,AUTHOR_USER_ID,TITLE,CONFIG_JSON,STATUS)
                VALUES (?,?,?,?,'DRAFT')''',
                (target,int(user.user_id),draft['title'],policy.canonical_draft(draft)))
        learning=None
        if include_learning:
            # Joins the same Oracle transaction; failure rolls back ALL copied material.
            from learning.services import copy_learning_path
            learning=copy_learning_path(user,target,{'source_offering_id':source,'dry_run':False})
    return {'dry_run':False,'created_components':len(cs),'created_assessment_drafts':len(cloned),'learning':learning,
            'status':'DRAFT_TEMPLATES',
            'message':'Review draft lessons, assessment plans and grading components before creating real activities.'}
