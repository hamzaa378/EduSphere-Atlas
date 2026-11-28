"""All-or-none instructor batch link of existing questions to a quiz.

Each item is checked with the existing quiz authoring/attempt/ownership rules.
"""
import math
from core.exceptions import ValidationError
from core.constants import Roles
from accounts.authorization import require_role
from database.connection import oracle_transaction
from .services import QuizService


def prepare_attachment(payload):
    if not isinstance(payload, dict):
        raise ValidationError('Batch data must be an object.')
    questions = payload.get('question_ids')
    if not isinstance(questions, list) or not 1 <= len(questions) <= 50:
        raise ValidationError('Select 1–50 questions per batch.')
    if any(type(q) is not int or q <= 0 or q > 2_147_483_647 for q in questions):
        raise ValidationError('Question IDs must be positive integers.')
    if len(set(questions)) != len(questions):
        raise ValidationError('Duplicate question IDs in the attachment batch.')
    order = payload.get('start_order')
    if type(order) is not int or order < 1 or order+len(questions)-1 > 2_147_483_647:
        raise ValidationError('start_order must be a valid positive integer.')
    marks = payload.get('question_marks')
    if type(marks) not in (int, float) or not math.isfinite(marks) or not 0 < marks <= 1000:
        raise ValidationError('question_marks must be finite and between 0 and 1000.')
    return questions, order, marks


def attach_questions(user, quiz_id, payload):
    require_role(user.role, [Roles.INSTRUCTOR, Roles.ADMIN])
    if type(quiz_id) is not int or quiz_id <= 0:
        raise ValidationError('Invalid quiz ID.')
    questions, order, marks = prepare_attachment(payload)
    # Existing per-item checks are unchanged; outer transaction rolls back
    # any earlier link when a later one is rejected.
    with oracle_transaction():
        for i, qid in enumerate(questions):
            QuizService.add_question(user_id=user.user_id, user_role=user.role,
                                     instructor_id=user.instructor_id, quiz_id=quiz_id,
                                     question_id=qid, question_order=order+i,
                                     question_marks=marks)
    return {'attached_count': len(questions), 'quiz_id': quiz_id,
            'question_ids': questions, 'next_order': order+len(questions)}
