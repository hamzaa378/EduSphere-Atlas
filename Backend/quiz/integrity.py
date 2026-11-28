"""Best-effort quiz integrity *observations* using the existing Oracle activity log.

Only Oracle/Django decide attempt ownership, deadline and grades. Browser-reported
visibility/clipboard events are not conclusive proof of misconduct: client-side
JavaScript can be disabled or manipulated and background requests can be lost.
No clipboard text, student code, browsing history or keypresses are stored here.
"""
import uuid

from core.audit import log_activity
from core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError, ValidationError
from database.query import fetch_one
from database.schema import object_name
from .repository import get_attempt, get_quiz_context

EVENT_TYPES = {
    'TAB_HIDDEN': 'QUIZ_TAB_HIDDEN',
    'PASTE_BLOCKED': 'QUIZ_PASTE_BLOCKED',
    'HEARTBEAT': 'QUIZ_HEARTBEAT',
}
MAX_EVENTS_PER_ATTEMPT = 250


def _validate_attempt(attempt_id):
    try:
        ident = int(attempt_id)
    except (TypeError, ValueError) as exc:
        raise ValidationError('Invalid quiz attempt.') from exc
    if ident <= 0:
        raise ValidationError('Invalid quiz attempt.')
    attempt = get_attempt(ident)
    if not attempt:
        raise NotFoundError('Quiz attempt not found.')
    return attempt


def _event_total(user_id, attempt_id, event_type=None):
    sql = (f"SELECT COUNT(*) AS TOTAL FROM {object_name('ACTIVITY_LOG')} "
           "WHERE USER_ID=? AND ACTIVITY_DESCRIPTION LIKE ?")
    args = [int(user_id), f'attempt={int(attempt_id)};%']
    if event_type:
        sql += ' AND ACTIVITY_TYPE=?'
        args.append(event_type)
    row = fetch_one(sql, tuple(args))
    return int(row['total']) if row else 0


def _student_user_id(student_id):
    row = fetch_one(f"SELECT USER_ID FROM {object_name('STUDENT')} WHERE STUDENT_ID=?", (student_id,))
    if not row:
        raise NotFoundError('Student not found.')
    return int(row['user_id'])


def _counts(user_id, attempt_id):
    return {
        'tab_hidden': _event_total(user_id, attempt_id, EVENT_TYPES['TAB_HIDDEN']),
        'paste_blocked': _event_total(user_id, attempt_id, EVENT_TYPES['PASTE_BLOCKED']),
        # Reporting gaps are *signals*, not proof: the browser can be closed,
        # disconnected, or tampered with. Never auto-fail from this count.
        'heartbeats_received': _event_total(user_id, attempt_id, EVENT_TYPES['HEARTBEAT']),
    }


def record_integrity_event(user_id, student_id, attempt_id, kind, event_id, question_id=None):
    attempt = _validate_attempt(attempt_id)
    if int(attempt['student_id']) != int(student_id):
        raise PermissionDeniedError('This is not your quiz attempt.')
    if attempt.get('submitted_at') is not None:
        raise BusinessRuleError('Quiz attempt is already submitted.')
    if kind not in EVENT_TYPES:
        raise ValidationError('Unsupported quiz activity event.')
    try:
        event_uuid = uuid.UUID(str(event_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError('Invalid event identifier.') from exc
    if event_uuid.version != 4:
        raise ValidationError('Invalid event identifier.')
    if question_id not in (None, ''):
        try:
            question = int(question_id)
        except (TypeError, ValueError) as exc:
            raise ValidationError('Invalid question identifier.') from exc
        if question <= 0:
            raise ValidationError('Invalid question identifier.')
    else:
        question = 0

    user_id = int(user_id)
    ident = int(attempt_id)
    event_name = EVENT_TYPES[kind]
    prefix = f'attempt={ident};event={event_uuid};'
    duplicate = fetch_one(
        f"SELECT COUNT(*) AS TOTAL FROM {object_name('ACTIVITY_LOG')} "
        "WHERE USER_ID=? AND ACTIVITY_TYPE=? AND ACTIVITY_DESCRIPTION LIKE ?",
        (user_id, event_name, prefix + '%'),
    )
    if duplicate and int(duplicate['total']) > 0:
        return _counts(user_id, ident)
    if _event_total(user_id, ident) >= MAX_EVENTS_PER_ATTEMPT:
        raise BusinessRuleError('Maximum number of quiz activity events reached.')
    # Do not accept timestamps or clipboard contents from the browser.
    log_activity(user_id, event_name, prefix + f'question={question}')
    return _counts(user_id, ident)


def instructor_integrity_summary(user_role, instructor_id, attempt_id):
    attempt = _validate_attempt(attempt_id)
    quiz = get_quiz_context(int(attempt['quiz_id']))
    if not quiz:
        raise NotFoundError('Quiz not found.')
    if user_role == 'INSTRUCTOR':
        # Import only after authentication. Never trust a browser-supplied offering.
        from assignments.repository import instructor_owns_offering
        if not instructor_owns_offering(int(instructor_id or 0), int(quiz['offering_id'])):
            raise PermissionDeniedError('Instructor is not assigned to this course.')
    elif user_role != 'ADMIN':
        raise PermissionDeniedError('Only course instructors and admins can review activity.')
    return {'attempt_id': int(attempt_id),
            'note': 'Browser-reported activity only; counts can be incomplete and are not proof of misconduct.',
            **_counts(_student_user_id(attempt['student_id']), attempt_id)}
