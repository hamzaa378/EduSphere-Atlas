"""All-or-none instructor batch link of existing questions to a quiz."""
from core.exceptions import ValidationError, NotFoundError, PermissionDeniedError
from core.constants import Roles
from accounts.authorization import require_role
from database.connection import oracle_transaction
from assignments.repository import instructor_owns_offering
from .repository import lock_quiz_for_authoring, get_quiz_context, list_quiz_pool_items
from .services import QuizService
from .authoring_plan import attachment_plan, check_existing


def prepare_attachment(payload):
    """Legacy uniform-mark parser contract."""
    try:
        plan = attachment_plan(payload)
        if 'items' in payload:
            raise ValueError('Expected uniform marks.')
        return [q for q, _, _ in plan], plan[0][1], float(plan[0][2])
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def attach_questions(user, quiz_id, payload):
    require_role(user.role, [Roles.INSTRUCTOR, Roles.ADMIN])
    if type(quiz_id) is not int or quiz_id <= 0:
        raise ValidationError('Invalid quiz ID.')
    try:
        plan = attachment_plan(payload)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    with oracle_transaction():
        if not lock_quiz_for_authoring(quiz_id):
            raise NotFoundError('Quiz not found.')
        quiz = get_quiz_context(quiz_id)
        if not quiz:
            raise NotFoundError('Quiz not found.')
        if user.role == Roles.INSTRUCTOR and not instructor_owns_offering(user.instructor_id, quiz['offering_id']):
            raise PermissionDeniedError('Instructor does not own this quiz.')
        try:
            check_existing(plan, list_quiz_pool_items(quiz_id), pooled=quiz.get('question_draw_count') is not None,
                           component_max=quiz.get('max_marks') if quiz.get('component_id') is not None else None)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        # Complete server-side readiness before any links, even for direct API clients.
        for qid, _, _ in plan:
            report = QuizService.question_readiness(user.role, user.instructor_id, user.user_id, qid)
            if not report['ready']:
                raise ValidationError(f'Question {qid} needs authoring review before attaching.')
        for qid, order, marks in plan:
            QuizService.add_question(user_id=user.user_id, user_role=user.role,
                                     instructor_id=user.instructor_id, quiz_id=quiz_id,
                                     question_id=qid, question_order=order,
                                     question_marks=float(marks))
    return {'attached_count': len(plan), 'quiz_id': quiz_id,
            'question_ids': [q for q, _, _ in plan], 'next_order': plan[-1][1]+1,
            'total_marks': str(sum(m for _, _, m in plan))}
