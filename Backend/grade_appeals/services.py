"""Audited quiz grade-appeal intake and adjudication, WITHOUT silently changing marks.

All requests are Oracle-scoped to the student's own attempt or an authorized
course instructor. A resolved UPHELD appeal is a review decision, not a grade
amendment. Existing RELEASED grade records remain immutable by design.
"""
from core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError, ValidationError
from database.query import execute, fetch_all, fetch_one
from database.connection import oracle_transaction
from database.schema import object_name as t


def _id(value, label='ID'):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValidationError(f'{label} must be a positive integer.')
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValidationError(f'{label} must be a positive integer.') from exc
    if number < 1 or number > 2147483647 or str(value).strip() != str(number):
        raise ValidationError(f'{label} must be a positive integer.')
    return number


def _text(raw, label, minimum=10, maximum=2000):
    if not isinstance(raw, str) or not minimum <= len(raw.strip()) <= maximum:
        raise ValidationError(f'{label} must contain {minimum}–{maximum} characters.')
    return raw.strip()


def _role(user):
    return str(getattr(user, 'role', '')).upper()


def _attempt(attempt_id):
    """No answer key, hidden test case or private student profile is returned."""
    row = fetch_one(f'''SELECT qa.ATTEMPT_ID,qa.STUDENT_ID,qa.SUBMITTED_AT,
       q.QUIZ_ID,q.QUIZ_TITLE,q.ALLOW_MARK_VIEW,g.GRADING_ID,g.GRADING_STATUS,
       g.RELEASED_AT,g.FINAL_MARKS,g.MAX_MARKS,gs.OFFERING_ID
       FROM {t('QUIZ_ATTEMPT')} qa
       JOIN {t('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
       JOIN {t('ASSESSMENT_COMPONENT')} c ON c.COMPONENT_ID=q.COMPONENT_ID
       JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=c.SCHEME_ID
       JOIN {t('QUIZ_GRADING')} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID
       WHERE qa.ATTEMPT_ID=?''', (_id(attempt_id, 'attempt_id'),))
    if not row:
        raise NotFoundError('A graded quiz attempt was not found.')
    return row


def _student_access(user, context):
    if _role(user) != 'STUDENT' or not getattr(user, 'student_id', None) or int(context['student_id']) != int(user.student_id):
        raise PermissionDeniedError('This appeal belongs to another student.')


def _staff_access(user, offering_id):
    role = _role(user)
    if role == 'ADMIN':
        return
    if role != 'INSTRUCTOR' or not getattr(user, 'instructor_id', None):
        raise PermissionDeniedError('Only an assigned instructor or administrator may review appeals.')
    authorized = fetch_one(f'''SELECT 1 AS OK FROM {t('OFFERING_INSTRUCTOR')}
       WHERE OFFERING_ID=? AND INSTRUCTOR_ID=?''', (int(offering_id), int(user.instructor_id)))
    if not authorized:
        raise PermissionDeniedError('Instructor is not assigned to this course.')


def _appeal(appeal_id, *, locked=False):
    suffix = ' FOR UPDATE' if locked else ''
    row = fetch_one(f'''SELECT APPEAL_ID,ATTEMPT_ID,STUDENT_ID,REASON,APPEAL_STATUS,
      BASELINE_MARKS,REVIEW_NOTE,REVIEWED_BY_USER_ID,CREATED_AT,UPDATED_AT,RESOLVED_AT
      FROM {t('EDU21_GRADE_APPEAL')} WHERE APPEAL_ID=?{suffix}''',
      (_id(appeal_id, 'appeal_id'),))
    if not row:
        raise NotFoundError('Appeal not found.')
    return row


def create(user, attempt_id, reason):
    reason = _text(reason, 'Reason', 20, 2000)
    context = _attempt(attempt_id)
    _student_access(user, context)
    if (context['submitted_at'] is None or context['grading_status'] != 'RELEASED'
            or context['released_at'] is None or context['allow_mark_view'] != 'Y'):
        raise BusinessRuleError('An appeal can be opened only for a released and visible grade.')
    # Reuse the official attempt-result visibility gate (including retake-window
    # protections), not only the raw ALLOW_MARK_VIEW column.
    from quiz.services import QuizService
    QuizService.attempt_result(student_id=int(user.student_id),user_role='STUDENT',
                               attempt_id=int(context['attempt_id']))
    with oracle_transaction():
        # Unique attempt constraint guards against races; the grade lock serializes review intake.
        fetch_one(f'''SELECT GRADING_ID FROM {t('QUIZ_GRADING')} WHERE GRADING_ID=? FOR UPDATE''',
                  (int(context['grading_id']),))
        previous = fetch_one(f'''SELECT APPEAL_ID FROM {t('EDU21_GRADE_APPEAL')}
           WHERE ATTEMPT_ID=?''', (int(context['attempt_id']),))
        if previous:
            raise BusinessRuleError('An appeal for this attempt already exists.')
        execute(f'''INSERT INTO {t('EDU21_GRADE_APPEAL')}
           (ATTEMPT_ID,STUDENT_ID,REASON,BASELINE_MARKS)
           VALUES (?,?,?,?)''', (int(context['attempt_id']),int(user.student_id),reason,context['final_marks']))
        row = fetch_one(f'''SELECT APPEAL_ID FROM {t('EDU21_GRADE_APPEAL')}
           WHERE ATTEMPT_ID=?''',(int(context['attempt_id']),))
        execute(f'''INSERT INTO {t('EDU21_APPEAL_EVENT')}
           (APPEAL_ID,EVENT_TYPE,ACTOR_USER_ID,NOTE) VALUES (?,'OPEN',?,?)''',
           (int(row['appeal_id']),int(user.user_id),'Appeal submitted by student.'))
    return {'appeal_id': int(row['appeal_id']), 'status':'OPEN', 'grade_changed': False}


def list_my(user):
    if _role(user) != 'STUDENT' or not getattr(user, 'student_id', None):
        raise PermissionDeniedError('Student access required.')
    return fetch_all(f'''SELECT a.APPEAL_ID,a.ATTEMPT_ID,a.APPEAL_STATUS,a.REASON,
      a.BASELINE_MARKS,a.REVIEW_NOTE,a.CREATED_AT,a.UPDATED_AT,a.RESOLVED_AT,
      q.QUIZ_TITLE
      FROM {t('EDU21_GRADE_APPEAL')} a
      JOIN {t('QUIZ_ATTEMPT')} qa ON qa.ATTEMPT_ID=a.ATTEMPT_ID
      JOIN {t('QUIZ')} q ON q.QUIZ_ID=qa.QUIZ_ID
      WHERE a.STUDENT_ID=? ORDER BY a.CREATED_AT DESC,a.APPEAL_ID DESC
      FETCH FIRST 200 ROWS ONLY''',(int(user.student_id),))


def list_staff(user, quiz_id):
    qid = _id(quiz_id, 'quiz_id')
    quiz = fetch_one(f'''SELECT gs.OFFERING_ID FROM {t('QUIZ')} q
       JOIN {t('ASSESSMENT_COMPONENT')} c ON c.COMPONENT_ID=q.COMPONENT_ID
       JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=c.SCHEME_ID
       WHERE q.QUIZ_ID=?''', (qid,))
    if not quiz:
        raise NotFoundError('Quiz not found.')
    _staff_access(user, quiz['offering_id'])
    return fetch_all(f'''SELECT a.APPEAL_ID,a.ATTEMPT_ID,a.APPEAL_STATUS,a.REASON,
      a.BASELINE_MARKS,a.REVIEW_NOTE,a.CREATED_AT,a.UPDATED_AT,a.RESOLVED_AT,
      s.STUDENT_NAME, s.ADMISSION_NO, qa.ATTEMPT_NO
      FROM {t('EDU21_GRADE_APPEAL')} a
      JOIN {t('QUIZ_ATTEMPT')} qa ON qa.ATTEMPT_ID=a.ATTEMPT_ID
      JOIN {t('STUDENT')} s ON s.STUDENT_ID=a.STUDENT_ID
      WHERE qa.QUIZ_ID=? ORDER BY a.CREATED_AT DESC,a.APPEAL_ID DESC
      FETCH FIRST 200 ROWS ONLY''',(qid,))


def history(user, appeal_id):
    a = _appeal(appeal_id)
    context = _attempt(a['attempt_id'])
    if _role(user) == 'STUDENT':
        _student_access(user, context)
    else:
        _staff_access(user, context['offering_id'])
    return {'appeal': a, 'events': fetch_all(f'''SELECT EVENT_TYPE,ACTOR_USER_ID,NOTE,CREATED_AT
         FROM {t('EDU21_APPEAL_EVENT')} WHERE APPEAL_ID=? ORDER BY EVENT_ID''',
         (int(a['appeal_id']),))}


def _student_notification(context, appeal_id, state):
    # Store a generic private notification; never include marks/reasons in e-mail.
    dedupe=f'APPEAL:{int(appeal_id)}:{state}'
    execute(f'''INSERT INTO {t('EDU18_NOTIFICATION')}
       (USER_ID,OFFERING_ID,NOTICE_TYPE,TITLE,BODY,RESOURCE_PATH,DEDUPE_KEY)
       SELECT s.USER_ID,?,'APPEAL',?, 'Your grade review status has changed. Sign in for details.',
           '/student/quiz-attempts', ?
       FROM {t('STUDENT')} s WHERE s.STUDENT_ID=? AND NOT EXISTS
         (SELECT 1 FROM {t('EDU18_NOTIFICATION')} n
           WHERE n.USER_ID=s.USER_ID AND n.DEDUPE_KEY=?)''',
         (int(context['offering_id']),f'Grade appeal: {state.replace("_"," ").title()}',
          dedupe,int(context['student_id']),dedupe))


def review(user, appeal_id, state, note):
    if not isinstance(state, str) or state not in ('IN_REVIEW','UPHELD','REJECTED'):
        raise ValidationError('Review status must be IN_REVIEW, UPHELD or REJECTED.')
    note = _text(note,'Review note',20 if state != 'IN_REVIEW' else 0,2000)
    with oracle_transaction():
        a = _appeal(appeal_id, locked=True)
        context = _attempt(a['attempt_id'])
        _staff_access(user, context['offering_id'])
        if a['appeal_status'] not in ('OPEN','IN_REVIEW'):
            raise BusinessRuleError('Finalized or withdrawn appeals cannot be changed.')
        if a['appeal_status']=='IN_REVIEW' and state=='IN_REVIEW':
            raise BusinessRuleError('Appeal is already under review.')
        execute(f'''UPDATE {t('EDU21_GRADE_APPEAL')}
          SET APPEAL_STATUS=?,REVIEW_NOTE=?,REVIEWED_BY_USER_ID=?,UPDATED_AT=SYSTIMESTAMP,
              RESOLVED_AT=CASE WHEN ?='IN_REVIEW' THEN NULL ELSE SYSTIMESTAMP END
          WHERE APPEAL_ID=?''', (state,note,int(user.user_id),state,int(a['appeal_id'])))
        execute(f'''INSERT INTO {t('EDU21_APPEAL_EVENT')}
          (APPEAL_ID,EVENT_TYPE,ACTOR_USER_ID,NOTE) VALUES (?,?,?,?)''',
          (int(a['appeal_id']),state,int(user.user_id),note))
        _student_notification(context,a['appeal_id'],state)
    return {'appeal_id':int(a['appeal_id']), 'status':state,
            'grade_changed':False,'requires_separate_amendment':state=='UPHELD'}


def withdraw(user, appeal_id):
    with oracle_transaction():
        a = _appeal(appeal_id, locked=True)
        context = _attempt(a['attempt_id'])
        _student_access(user, context)
        if a['appeal_status'] not in ('OPEN','IN_REVIEW'):
            raise BusinessRuleError('Only an open appeal may be withdrawn.')
        execute(f'''UPDATE {t('EDU21_GRADE_APPEAL')}
           SET APPEAL_STATUS='WITHDRAWN',UPDATED_AT=SYSTIMESTAMP WHERE APPEAL_ID=?''',
           (int(a['appeal_id']),))
        execute(f'''INSERT INTO {t('EDU21_APPEAL_EVENT')}
           (APPEAL_ID,EVENT_TYPE,ACTOR_USER_ID,NOTE)
           VALUES (?,'WITHDRAWN',?,'Withdrawn by student')''',
           (int(a['appeal_id']),int(user.user_id)))
    return {'appeal_id':int(a['appeal_id']), 'status':'WITHDRAWN'}
