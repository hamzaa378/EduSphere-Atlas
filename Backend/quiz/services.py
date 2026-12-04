"""
EduSphere LMS

Quiz Service Layer

Frontend-ready quiz authoring, delivery, attempt, result and review services.
"""

from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
import json
import random
import uuid

from django.conf import settings

from database.connection import atomic_oracle, oracle_transaction
from database.query import execute

from accounts.authorization import require_role
from core.audit import log_activity
from core.constants import Roles, ActivityTypes
from core.exceptions import (
    ValidationError,
    PermissionDeniedError,
    NotFoundError,
    BusinessRuleError,
)
from core.validators import validate_required, validate_positive_integer
from assignments.repository import get_component, instructor_owns_offering
from academics.repository import student_has_offering

from .grading_revision import grading_revision, require_grading_revision, validate_release_snapshot
from .variants import (validate_variant_config, build_variant, parse_snapshot, require_snapshot,
                       validate_choice_variant_config, build_choice_variant)
from .auto_grader import auto_grade_attempt, synchronize_quiz_component_mark, load_responses
from .question_pool import validate_draw_count, select_question_ids, read_selected_question_ids
from .official_forms import official_pool_report, select_official_question_ids
from .coding_judge import (
    validate_config, parse_config, validate_submission, CodingConfigurationError,
    evaluate_code, JudgeUnavailable,
)
from database.query import fetch_one
from database.schema import object_name
from .repository import (
    create_quiz,
    get_quiz,
    get_quiz_context,
    get_quizzes,
    update_quiz_visibility,
    quiz_exists_for_component,
    create_question,
    get_question,
    get_question_by_text_type,
    set_coding_config,
    get_student_coding_metadata,
    get_enrollment_context_for_quiz_attempt,
    list_questions,
    list_questions_for_instructor,
    list_questions_for_bank_scope,
    get_question_options,
    get_option,
    add_question_to_quiz,
    create_question_option,
    get_quiz_content_rows,
    start_quiz_attempt,
    get_attempt,
    get_attempt_submission_state,
    question_belongs_to_quiz,
    get_open_attempt_for_student_quiz,
    get_pending_attempt_for_student_quiz,
    get_response,
    get_response_by_attempt_question,
    create_response,
    add_response_option,
    add_response_order,
    add_response_match,
    get_grading_for_attempt,
    get_question_grades,
    list_quiz_gradings,
    update_grading_review,
    release_grading,
    get_numeric_rule,
    set_numeric_rule,
    get_keywords,
    add_keyword,
    get_attempt_result_context,
    get_attempt_review_questions,
    get_selected_options,
    get_response_order_items,
    get_response_match_items,
    list_student_quiz_attempts,
    question_access_for_instructor,
    lock_attempt_for_answer_update,
    replace_response_text,
    clear_response_children,
    set_question_grade,
    submit_quiz_attempt,
    quiz_has_pending_attempts,
    quiz_has_attempts,
    question_has_attempts,
    update_question_randomization,
    set_question_variant_config, set_question_topic, get_quiz_variant_source,
    lock_attempt_variant_snapshot, read_attempt_variant_snapshot,
    save_attempt_variant_snapshot,
    lock_problem_family_root, latest_problem_family_version, mark_problem_version,
    list_problem_versions, has_newer_problem_version,
    lock_quiz_for_authoring,
    list_quiz_pool_items,
    set_quiz_draw_count,
    unlink_quiz_pool_question,
)


def _student_option_token(attempt_id, question_id, option_id):
    """Opaque, attempt-bound option handle (never reveal answer-order IDs)."""
    data = f"quiz-option:{int(attempt_id)}:{int(question_id)}:{int(option_id)}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), data, hashlib.sha256).hexdigest()[:32]


def _student_option_shuffle(items, attempt_id, question_id):
    """Unpredictable but stable on refresh; no correct OPTION_ORDER is sent."""
    data = f"quiz-display:{int(attempt_id)}:{int(question_id)}".encode()
    seed = hmac.new(settings.SECRET_KEY.encode(), data, hashlib.sha256).digest()
    result = list(items)
    random.Random(int.from_bytes(seed, "big")).shuffle(result)
    if len(result) > 1 and result == items:
        result = result[1:] + result[:1]
    return result


def _student_question_shuffle(questions, quiz_id, attempt_id, secret=None):
    """Question order is stable on refresh but is unique to the attempt seed.

    The server never sends the original QUESTION_ORDER to a student when this
    mode is enabled; grading still identifies the unchanged QUESTION_ID.
    """
    signing_key = (secret or settings.SECRET_KEY).encode()
    seed_data = f"question-order:{int(quiz_id)}:{int(attempt_id)}".encode()
    seed = hmac.new(signing_key, seed_data, hashlib.sha256).digest()
    shuffled = list(questions)
    random.Random(int.from_bytes(seed, 'big')).shuffle(shuffled)
    if len(shuffled) > 1 and shuffled == questions:
        shuffled = shuffled[1:] + shuffled[:1]
    return [dict(item, question_order=pos) for pos, item in enumerate(shuffled, 1)]


def _resolve_student_option_ids(attempt_id, question_id, handles):
    """Translate student-visible opaque handles into real FK option IDs.

    Handles are bound to the attempt and question, cannot be replayed for other
    attempts, and do not encode the database's answer order or matching keys.
    """
    options = get_question_options(int(question_id))
    handles_to_ids = {
        _student_option_token(attempt_id, question_id, row["option_id"]): int(row["option_id"])
        for row in options
    }
    if not isinstance(handles, list):
        raise ValidationError("Options must be submitted as an ordered list.")
    result = []
    for handle in handles:
        if not isinstance(handle, str) or handle not in handles_to_ids:
            raise ValidationError("Invalid option for this quiz attempt.")
        result.append(handles_to_ids[handle])
    return result


def _initialize_variants_for_new_attempt(quiz_id, attempt_id):
    """Serialize snapshot creation with Oracle row lock in start transaction."""
    row=lock_attempt_variant_snapshot(attempt_id)
    if row is None:
        raise BusinessRuleError('Attempt could not be locked for question variants.')
    if row.get('variant_snapshot') is not None:
        return
    source=get_quiz_variant_source(quiz_id)
    quiz=get_quiz(quiz_id)
    draw_count=quiz.get('question_draw_count') if quiz else None
    picked=None
    if draw_count is not None:
        # Official forms must still meet the component-score contract at the
        # instant an attempt starts; changes fail closed, no partial attempt.
        linked=get_quiz_content_rows(quiz_id, include_correct=True)
        if quiz.get('component_id') is not None:
            component=get_component(int(quiz['component_id']))
            if not component:raise BusinessRuleError('Official assessment component unavailable.')
            report=official_pool_report(linked,int(draw_count),component['max_marks'])
            if not report['eligible']:
                raise BusinessRuleError('Official question pool configuration is no longer valid.')
            picked=select_official_question_ids(linked,int(draw_count),component['max_marks'])
        else:
            picked=select_question_ids(linked,int(draw_count))
    questions={}
    for item in source:
        if picked is not None and int(item['question_id']) not in picked:
            continue
        if not item.get('variant_config'):
            continue
        kind=str(item.get('question_type')).upper()
        if kind not in ('NUMERICAL','MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'):
            raise BusinessRuleError('Unsupported configured question variant type.')
        try:
            config=json.loads(item['variant_config'])
        except (TypeError, ValueError) as exc:
            raise BusinessRuleError('Instructor variant configuration is invalid.') from exc
        if kind=='NUMERICAL':
            questions[str(item['question_id'])]=build_variant(config,item['question_text'])
        else:
            saved_options=get_question_options(int(item['question_id']),include_correct=False)
            # Stable ordering, independent of per-attempt display shuffling.
            if kind=='MCQ_SINGLE':
                ids=[int(opt['option_id']) for opt in saved_options]
                questions[str(item['question_id'])]=build_choice_variant(config,item['question_text'],ids)
            else:
                questions[str(item['question_id'])]=build_choice_variant(
                    config,item['question_text'],saved_options,question_type=kind)
    snapshot_data={'version':1,'questions':questions}
    if picked is not None:
        snapshot_data['selected_question_ids']=picked
    snapshot=json.dumps(snapshot_data,ensure_ascii=False,separators=(',',':'))
    if save_attempt_variant_snapshot(attempt_id,snapshot)!=1:
        raise BusinessRuleError('Unable to persist question variants.')


class QuizService:

    @staticmethod
    def create_quiz(
        user_id,
        instructor_id,
        user_role,
        component_id,
        quiz_title,
        open_at,
        close_at,
        duration_minutes,
        max_attempts,
        offering_id=None,
        randomize_questions="N",
        question_draw_count=None,
    ):
        if component_id in (None, '', 'null'):
            component_id = None
        else:
            validate_positive_integer(component_id, "component_id")
        if component_id is None:
            validate_required(offering_id, "offering_id")
            validate_positive_integer(offering_id, "offering_id")
        validate_required(quiz_title, "quiz_title")
        validate_required(max_attempts, "max_attempts")
        validate_positive_integer(max_attempts, "max_attempts")

        if randomize_questions not in ('Y', 'N'):
            raise ValidationError('Question randomization must be Y or N.')
        require_role(user_role, [Roles.INSTRUCTOR])
        question_draw_count=validate_draw_count(question_draw_count)
        if question_draw_count is not None and component_id is not None:
            raise ValidationError('Question subset drawing is restricted to practice quizzes.')

        component = get_component(component_id) if component_id is not None else None
        if component_id is not None and not component:
            raise NotFoundError("Assessment component not found.")
        if component and component["component_type"] != "QUIZ":
            raise ValidationError("Component type must be QUIZ.")
        actual_offering = int(component["offering_id"]) if component else int(offering_id)
        if offering_id not in (None, '') and int(offering_id) != actual_offering:
            raise ValidationError("Offering does not match the assessment component.")
        if not instructor_owns_offering(instructor_id, actual_offering):
            raise PermissionDeniedError(
                "Instructor does not own this offering."
            )

        try:
            if open_at:
                open_at = datetime.fromisoformat(open_at)
            if close_at:
                close_at = datetime.fromisoformat(close_at)
        except Exception as exc:
            raise ValidationError(
                "Invalid quiz date format. Use YYYY-MM-DDTHH:MM:SS."
            ) from exc

        if component_id is not None and quiz_exists_for_component(component_id):
            raise ValidationError("Quiz already exists for this component.")

        create_quiz(
            component_id,
            quiz_title,
            open_at,
            close_at,
            duration_minutes,
            max_attempts,
            offering_id=actual_offering if component_id is None else None,
            randomize_questions=randomize_questions,
            question_draw_count=question_draw_count,
        )

        log_activity(
            user_id=user_id,
            activity_type=ActivityTypes.QUIZ_CREATED,
            activity_description=f"Quiz created: {quiz_title}",
        )
        return {"message": "Quiz created successfully"}

    @staticmethod
    def question_randomization(instructor_id, user_role, quiz_id, enabled):
        require_role(user_role, [Roles.INSTRUCTOR])
        if enabled not in ('Y','N'):
            raise ValidationError('Question randomization must be Y or N.')
        quiz = get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError('Quiz not found.')
        if not instructor_owns_offering(instructor_id, quiz['offering_id']):
            raise PermissionDeniedError('Instructor does not own this course.')
        with oracle_transaction():
            lock_quiz_for_authoring(int(quiz_id))
            if quiz_has_attempts(int(quiz_id)):
                raise ValidationError('Cannot change question order after attempts begin.')
            if update_question_randomization(int(quiz_id), enabled) != 1:
                raise ValidationError('Quiz has attempts; question order cannot be changed.')
        return {'randomize_questions': enabled}

    @staticmethod
    @atomic_oracle
    def official_question_pool(user_role, instructor_id, quiz_id, draw_count, *, dry_run=True, acknowledge=False):
        """Staff-only atomic preview/activation; legacy practice paths unchanged.

        Existing snapshots, official grades and attempts are never rewritten.
        """
        require_role(user_role, [Roles.INSTRUCTOR])
        validate_positive_integer(quiz_id, 'quiz_id')
        if type(dry_run) is not bool or type(acknowledge) is not bool:
            raise ValidationError('dry_run and acknowledge must be booleans.')
        if not lock_quiz_for_authoring(int(quiz_id)):
            raise NotFoundError('Quiz not found.')
        quiz=get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError('Quiz not found.')
        if not instructor_owns_offering(instructor_id,quiz['offering_id']):
            raise PermissionDeniedError('Not assigned to this course.')
        if quiz['component_id'] is None:
            raise ValidationError('This endpoint is only for official graded quizzes.')
        component=get_component(int(quiz['component_id']))
        if not component or str(component['component_type']).upper()!='QUIZ':
            raise BusinessRuleError('Official quiz grading component missing or invalid.')
        if quiz_has_attempts(int(quiz_id)):
            raise BusinessRuleError('Official question pool cannot change after an attempt has started.')
        count=validate_draw_count(draw_count)
        rows=get_quiz_content_rows(int(quiz_id),include_correct=True)
        report=official_pool_report(rows,count,component['max_marks'])
        report.update({'quiz_id':int(quiz_id),'official':True,'dry_run':dry_run,
                       'current_draw_count':quiz.get('question_draw_count')})
        if dry_run:
            report['status']='PREVIEW_ONLY'
            return report
        if not acknowledge:
            raise ValidationError('Explicit instructor confirmation is required.')
        if count is not None and not report['eligible']:
            raise BusinessRuleError('Official pool is not ready: '+'; '.join(report['issues']))
        # None disables subset mode; it never modifies any existing attempt.
        if set_quiz_draw_count(int(quiz_id),count)!=1:
            raise BusinessRuleError('Unable to save official question pool.')
        report['status']='ACTIVE' if count is not None else 'DISABLED'
        report['note']='Subset settings are frozen once a student starts an attempt. No grades or attempts changed.'
        return report

    @staticmethod
    def _authorized_practice_pool(user_role, instructor_id, quiz_id):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(quiz_id, 'quiz_id')
        quiz=get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError('Quiz not found.')
        if user_role==Roles.INSTRUCTOR and not instructor_owns_offering(
                instructor_id,quiz['offering_id']):
            raise PermissionDeniedError('Instructor is not assigned to this quiz.')
        if quiz['component_id'] is not None:
            raise ValidationError('Question pools and subset draws are for practice quizzes only.')
        return quiz

    @staticmethod
    def assessment_readiness(user_role, instructor_id, quiz_id):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(quiz_id,'quiz_id')
        quiz=get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError('Quiz not found.')
        if user_role==Roles.INSTRUCTOR and not instructor_owns_offering(instructor_id,quiz['offering_id']):
            raise PermissionDeniedError('Instructor is not assigned to this quiz.')
        from .assessment_readiness import evaluate
        report=evaluate(get_quiz_content_rows(int(quiz_id),include_correct=True),
            official=quiz['component_id'] is not None,
            attempts_started=quiz_has_attempts(int(quiz_id)),
            draw_count=quiz.get('question_draw_count'), component_max=quiz.get('max_marks'))
        report['official_subset_selection_enabled']=(quiz['component_id'] is not None
            and quiz.get('question_draw_count') is not None)
        report['configured_draw_count']=int(quiz['question_draw_count']) if quiz.get('question_draw_count') is not None else None
        if report['official_subset_selection_enabled']:
            report['note']+=' Official subset mode is active; review accommodations and component marks before publication.'
        return {'quiz_id':int(quiz_id),'quiz_title':quiz['quiz_title'],**report}

    @staticmethod
    def authoring_layout(user_role, instructor_id, quiz_id):
        """Staff-only static layout, not a generated or live student attempt."""
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(quiz_id, 'quiz_id')
        quiz_id = int(quiz_id)
        quiz = get_quiz_context(quiz_id)
        if not quiz:
            raise NotFoundError('Quiz not found.')
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(instructor_id, quiz['offering_id']):
            raise PermissionDeniedError('Instructor is not assigned to this quiz.')
        from .authoring_plan import layout_preview
        return {'quiz_id': quiz_id, 'quiz_title': quiz['quiz_title'],
                'duration_minutes': quiz.get('duration_minutes'),
                'draw_count': quiz.get('question_draw_count'),
                'randomize_questions': quiz.get('randomize_questions'),
                'questions': layout_preview(get_quiz_content_rows(quiz_id, include_correct=False))}

    @staticmethod
    def question_pool(user_role, instructor_id, quiz_id):
        quiz=QuizService._authorized_practice_pool(user_role,instructor_id,quiz_id)
        items=list_quiz_pool_items(int(quiz_id))
        draw=quiz.get('question_draw_count')
        pool_size=len(items)
        issues=[]
        if not pool_size:
            issues.append('Attach questions to the quiz before opening attempts.')
        if draw is not None:
            if pool_size<int(draw):
                issues.append(f'Add at least {int(draw)-pool_size} more questions or lower the draw count.')
            if any(str(q['question_type'])!='MCQ_SINGLE' for q in items):
                issues.append('Random subset pools accept single-answer MCQs only.')
            if len({str(q['question_marks']) for q in items})>1:
                issues.append('All pooled MCQs must have equal marks.')
        return {'quiz_id':int(quiz_id),'quiz_title':quiz['quiz_title'],
                'pool_size':pool_size,'draw_count':draw,'max_pool_size':500,
                'has_attempts':bool(quiz_has_attempts(int(quiz_id))),
                'ready':not issues,'issues':issues,'questions':items}

    @staticmethod
    @atomic_oracle
    def update_question_pool(user_role, instructor_id, quiz_id, draw_count):
        QuizService._authorized_practice_pool(user_role,instructor_id,quiz_id)
        if not lock_quiz_for_authoring(int(quiz_id)):
            raise NotFoundError('Quiz not found.')
        if quiz_has_attempts(int(quiz_id)):
            raise BusinessRuleError('Pool and draw count are locked after the first attempt.')
        draw_count=validate_draw_count(draw_count)
        if draw_count is not None:
            items=list_quiz_pool_items(int(quiz_id))
            if any(str(q['question_type'])!='MCQ_SINGLE' for q in items):
                raise ValidationError('Remove non-single-answer questions before enabling subset drawing.')
            if len({str(q['question_marks']) for q in items})>1:
                raise ValidationError('Pooled questions need equal marks.')
        if set_quiz_draw_count(int(quiz_id),draw_count)!=1:
            raise BusinessRuleError('Unable to save pool settings.')
        return {'quiz_id':int(quiz_id),'question_draw_count':draw_count,
                'message':'Question draw count saved. Attach enough valid questions before students begin.'}

    @staticmethod
    @atomic_oracle
    def remove_question_from_pool(user_role, instructor_id, quiz_id, question_id):
        QuizService._authorized_practice_pool(user_role,instructor_id,quiz_id)
        validate_positive_integer(question_id,'question_id')
        if not lock_quiz_for_authoring(int(quiz_id)):
            raise NotFoundError('Quiz not found.')
        if quiz_has_attempts(int(quiz_id)):
            raise BusinessRuleError('Pool questions are locked after the first attempt.')
        if unlink_quiz_pool_question(int(quiz_id),int(question_id))!=1:
            raise NotFoundError('Question is not attached to this quiz.')
        return {'message':'Question detached from the practice pool.'}

    @staticmethod
    def list_quizzes(component_id, user_role, student_id=None, instructor_id=None, offering_id=None):
        require_role(user_role, [Roles.STUDENT, Roles.INSTRUCTOR, Roles.ADMIN])
        if offering_id not in (None, ''):
            validate_positive_integer(offering_id, "offering_id")
            resolved_offering = int(offering_id)
            resolved_component = None
        else:
            validate_positive_integer(component_id, "component_id")
            resolved_component = get_component(int(component_id))
            if not resolved_component:
                raise NotFoundError("Assessment component not found.")
            resolved_offering = int(resolved_component["offering_id"])
        if user_role == Roles.STUDENT and not student_has_offering(
            int(student_id or 0), resolved_offering
        ):
            raise PermissionDeniedError("This quiz belongs to another course.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(
            int(instructor_id or 0), resolved_offering
        ):
            raise PermissionDeniedError("Instructor is not assigned to this course.")
        return get_quizzes(component_id=component_id if resolved_component else None,
                          offering_id=resolved_offering if offering_id not in (None, '') else None)

    @staticmethod
    def update_visibility(
        user_id,
        instructor_id,
        user_role,
        quiz_id,
        allow_mark_view,
        allow_answer_review,
    ):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(quiz_id, "quiz_id")

        quiz = get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError("Quiz not found.")

        if user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(
                instructor_id,
                quiz["offering_id"],
            ):
                raise PermissionDeniedError(
                    "Instructor does not own this quiz."
                )

        if allow_mark_view not in ("Y", "N"):
            raise ValidationError("Invalid mark visibility value.")
        if allow_answer_review not in ("Y", "N"):
            raise ValidationError("Invalid answer visibility value.")

        update_quiz_visibility(
            int(quiz_id),
            allow_mark_view,
            allow_answer_review,
        )
        log_activity(
            user_id=user_id,
            activity_type=ActivityTypes.QUIZ_VISIBILITY_UPDATED,
            activity_description=f"Quiz {int(quiz_id)} visibility updated",
        )
        return {"message": "Quiz visibility updated successfully"}

    @staticmethod
    @atomic_oracle
    def create_question(user_id, question_text, question_type, true_false_correct=None,
                        options=None, coding_config=None, user_role=None, instructor_id=None):
        validate_required(question_text, "question_text")
        validate_required(question_type, "question_type")

        question_type = str(question_type).strip().upper()
        allowed_types = {
            "MCQ_SINGLE",
            "MCQ_MULTI",
            "TRUE_FALSE",
            "MATCHING",
            "ORDERING",
            "NUMERICAL",
            "SHORT_TEXT",
            "FILL_BLANK",
            "LONG_TEXT",
            "CODING",
        }
        if question_type not in allowed_types:
            raise ValidationError(
                "Unsupported question type."
            )

        if options is not None:
            if question_type not in ('MCQ_SINGLE','MCQ_MULTI') or not isinstance(options,list) or not 2<=len(options)<=12:
                raise ValidationError('MCQ composer requires 2–12 answer choices.')
            if any(not isinstance(opt,dict) or not isinstance(opt.get('text'),str) or not opt['text'].strip()
                   or len(opt['text'])>1000 or type(opt.get('correct')) is not bool for opt in options):
                raise ValidationError('Each answer choice needs text and an explicit correct flag.')
            if len({opt['text'].strip().casefold() for opt in options})!=len(options):
                raise ValidationError('Answer choices cannot be duplicates.')
            correct=sum(opt['correct'] for opt in options)
            if (question_type=='MCQ_SINGLE' and correct!=1) or (question_type=='MCQ_MULTI' and correct<1):
                raise ValidationError('Select the correct answer(s) before saving.')
        if coding_config is not None:
            if question_type!='CODING':
                raise ValidationError('Coding configuration is only valid for coding questions.')
            try:
                coding_config=validate_config(coding_config)
            except CodingConfigurationError as exc:
                raise ValidationError(str(exc)) from exc

        # Validate BEFORE any write, and identify the inserted CLOB row without
        # SELECT MAX(ID), which can return another instructor's concurrent row.
        if question_type == "TRUE_FALSE" and str(true_false_correct or "").strip().upper() not in ("YES", "NO"):
            raise ValidationError("true_false_correct must be YES or NO.")
        marker = "[EDUSPHERE-TEMP-" + uuid.uuid4().hex + "]"
        create_question(str(question_text) + "\n" + marker, question_type)
        created = fetch_one(
            f"SELECT QUESTION_ID FROM {object_name('QUESTION')} "
            "WHERE QUESTION_TYPE=? AND DBMS_LOB.INSTR(QUESTION_TEXT, ?) > 0",
            (question_type, marker),
        )
        if not created:
            raise BusinessRuleError("Question could not be safely identified.")
        question_id = int(created["question_id"])
        execute(
            f"UPDATE {object_name('QUESTION')} SET QUESTION_TEXT=? WHERE QUESTION_ID=?",
            (str(question_text), question_id),
        )

        # TRUE/FALSE is always authored as exactly two options.
        if question_type == "TRUE_FALSE":
            correct = str(true_false_correct or "").strip().upper()
            if correct not in ("YES", "NO"):
                raise ValidationError("true_false_correct must be YES or NO.")
            create_question_option(
                question_id=question_id,
                option_text="Yes",
                is_correct="Y" if correct == "YES" else "N",
                option_order=1,
            )
            create_question_option(
                question_id=question_id,
                option_text="No",
                is_correct="Y" if correct == "NO" else "N",
                option_order=2,
            )

        if options is not None:
            for position,opt in enumerate(options,1):
                create_question_option(question_id,opt['text'].strip(),
                                       'Y' if opt['correct'] else 'N',position)
        if coding_config is not None:
            set_coding_config(question_id,json.dumps(coding_config,ensure_ascii=False))

        log_activity(
            user_id=user_id,
            activity_type=ActivityTypes.QUESTION_CREATED,
            activity_description=f"QUESTION_ID={question_id};CREATED",
        )
        return {"message": "Question created successfully", "question_type": question_type, "question_id": question_id}

    @staticmethod
    @atomic_oracle
    def duplicate_static_question(user_role, user_id, instructor_id, source_question_id, new_text=None):
        """Independent static copy, not an attempt, quiz membership, or version-family edit."""
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(source_question_id, 'source_question_id')
        source_id = int(source_question_id)
        source = get_question(source_id)
        if not source:
            raise NotFoundError('Source question not found.')
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(source_id, instructor_id, user_id, edit=False):
            raise PermissionDeniedError('Question is outside your authorized question bank.')
        kind = source['question_type']
        if kind == 'CODING' or source.get('variant_config'):
            raise ValidationError('Use the existing coding copy workflow or author a fresh variant configuration. Static copying does not remap variant option IDs.')
        if kind not in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE','MATCHING','ORDERING','NUMERICAL','SHORT_TEXT','FILL_BLANK','LONG_TEXT'):
            raise ValidationError('Unsupported static question type.')
        text = source['question_text'] if new_text is None else new_text
        if not isinstance(text, str) or not text.strip() or len(text) > 11500:
            raise ValidationError('Provide nonblank question text of at most 11500 characters.')
        if not QuizService.question_readiness(user_role, instructor_id, user_id, source_id)['ready']:
            raise ValidationError('Resolve source question readiness issues before copying.')
        options = get_question_options(source_id, include_correct=True)
        # Structural validation also checks matching pairs and ordering uniqueness.
        from .assessment_readiness import evaluate
        rows = [dict(o, question_id=source_id, question_type=kind, question_order=1, question_marks=1) for o in options]
        if not rows:
            rows = [dict(question_id=source_id, question_type=kind, question_order=1, question_marks=1, option_id=None)]
        if evaluate(rows, official=False, attempts_started=False)['issues']:
            raise ValidationError('Source question has inconsistent answer structure.')
        rule = get_numeric_rule(source_id) if kind == 'NUMERICAL' else None
        keywords = get_keywords(source_id) if kind in ('SHORT_TEXT','FILL_BLANK','LONG_TEXT') else []
        kwargs = {}
        if kind == 'TRUE_FALSE':
            correct = next(o for o in options if o['is_correct'] == 'Y')
            label = str(correct['option_text']).strip().upper()
            if label not in ('YES','NO') or {str(o['option_text']).strip().upper() for o in options} != {'YES','NO'}:
                raise ValidationError('Only standard Yes/No true-false options can be copied.')
            kwargs['true_false_correct'] = label
        elif kind in ('MCQ_SINGLE','MCQ_MULTI'):
            kwargs['options'] = [{'text':o['option_text'],'correct':o['is_correct']=='Y'} for o in options]
        created = QuizService.create_question(user_id, text, kind, **kwargs)
        new_id = int(created['question_id'])
        if kind in ('MATCHING','ORDERING'):
            for o in options:
                create_question_option(new_id, o['option_text'], o['is_correct'], o['option_order'], o.get('match_side'), o.get('match_key'))
        if rule:
            set_numeric_rule(new_id, rule['expected_value'], rule['tolerance'])
        for k in keywords:
            add_keyword(new_id, k['keyword_order'], k['keyword_text'])
        if source.get('topic_tag'):
            if set_question_topic(new_id, source['topic_tag']) != 1:
                raise BusinessRuleError('Could not copy question topic.')
        return {'question_id':new_id,'source_question_id':source_id,'message':'Independent static question created. Review the copied answer configuration before attaching.'}

    @staticmethod
    @atomic_oracle
    def clone_coding_question(user_role, user_id, instructor_id, source_question_id):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(source_question_id, 'source_question_id')
        source_id = int(source_question_id)
        question = get_question(source_id)
        if not question:
            raise NotFoundError('Source coding problem not found.')
        if question['question_type'] != 'CODING':
            raise ValidationError('Only coding problems can be duplicated by this action.')
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            source_id, instructor_id, user_id, edit=False
        ):
            raise PermissionDeniedError('This coding problem is outside your question bank.')
        config = question.get('coding_config')
        if not config:
            raise ValidationError('Configure the original coding problem before duplicating it.')
        try:
            normalized = validate_config(parse_config(config))
        except CodingConfigurationError as exc:
            raise ValidationError('Original coding configuration is invalid.') from exc
        # The existing safe create method establishes ownership and logs creation.
        title = str(question['question_text'])
        if len(title) > 11500:
            raise ValidationError('Problem text is too long to duplicate.')
        created = QuizService.create_question(user_id, f'{title} (copy)', 'CODING')
        new_id = int(created['question_id'])
        updated = set_coding_config(new_id, json.dumps(normalized, ensure_ascii=False))
        if updated == 0:
            raise BusinessRuleError('Could not persist the copied grading configuration.')
        return {'question_id': new_id, 'source_question_id': source_id,
                'message': 'Reusable coding problem copied. Edit the new copy before assigning it.'}

    @staticmethod
    @atomic_oracle
    def create_coding_problem_version(user_role, user_id, instructor_id, source_question_id):
        """Append an independently editable revision; the old quiz references remain valid.

        Lock the family root so two instructors cannot allocate the same version.
        Only an author with edit permission can extend a version lineage.
        """
        require_role(user_role,[Roles.INSTRUCTOR,Roles.ADMIN])
        validate_positive_integer(source_question_id,'source_question_id')
        source_id=int(source_question_id)
        source=get_question(source_id)
        if not source:
            raise NotFoundError('Source coding problem not found.')
        if source['question_type']!='CODING':
            raise ValidationError('Versioning is available for coding problems only.')
        if user_role==Roles.INSTRUCTOR and not question_access_for_instructor(
                source_id,instructor_id,user_id,edit=True):
            raise PermissionDeniedError('Only the problem owner can publish a new version.')
        root=int(source.get('problem_root_id') or source_id)
        root_row=lock_problem_family_root(root)
        if not root_row or root_row['question_type']!='CODING':
            raise BusinessRuleError('Invalid coding problem root.')
        latest=latest_problem_family_version(root)
        if not latest or int(latest['question_id'])!=source_id:
            raise BusinessRuleError('Start a new version from the latest revision.')
        next_version=int(latest.get('problem_version') or 1)+1
        if next_version>999:
            raise BusinessRuleError('Maximum version number reached.')
        if not source.get('coding_config'):
            raise ValidationError('Configure the source tests before versioning.')
        try:
            normalized=validate_config(parse_config(source['coding_config']))
        except CodingConfigurationError as exc:
            raise ValidationError('Source coding test configuration is invalid.') from exc
        title=str(source['question_text'])
        # Avoid nesting version suffixes in long-lived families.
        title=title.rsplit(' [v',1)[0] if title.endswith(f' [v{next_version-1}]') else title
        if len(title)>11500:
            raise ValidationError('Problem text is too long.')
        created=QuizService.create_question(user_id,f'{title} [v{next_version}]','CODING')
        new_id=int(created['question_id'])
        if set_coding_config(new_id,json.dumps(normalized,ensure_ascii=False))!=1:
            raise BusinessRuleError('Coding tests could not be copied.')
        if mark_problem_version(new_id,root,next_version)!=1:
            raise BusinessRuleError('New revision metadata could not be saved.')
        return {'question_id':new_id,'root_question_id':root,'version':next_version,
                'message':'A new coding-problem revision was created. Existing quizzes are unchanged.'}

    @staticmethod
    def coding_problem_history(user_role, instructor_id, user_id, question_id):
        require_role(user_role,[Roles.INSTRUCTOR,Roles.ADMIN])
        validate_positive_integer(question_id,'question_id')
        qid=int(question_id)
        question=get_question(qid)
        if not question:
            raise NotFoundError('Problem not found.')
        if question['question_type']!='CODING':
            raise ValidationError('Version history is available for coding questions only.')
        if user_role==Roles.INSTRUCTOR and not question_access_for_instructor(
                qid,instructor_id,user_id,edit=True):
            raise PermissionDeniedError('Version history is available to the question owner.')
        root=int(question.get('problem_root_id') or qid)
        return {'root_question_id':root,'versions':list_problem_versions(root)}

    @staticmethod
    def question_readiness(user_role, instructor_id, user_id, question_id):
        """Read-only instructor validation, never returns correct answers/test cases."""
        require_role(user_role,[Roles.INSTRUCTOR,Roles.ADMIN])
        validate_positive_integer(question_id,'question_id')
        qid=int(question_id)
        question=get_question(qid)
        if not question:
            raise NotFoundError('Question not found.')
        if user_role==Roles.INSTRUCTOR and not question_access_for_instructor(
                qid,instructor_id,user_id,edit=False):
            raise PermissionDeniedError('Question is outside your authorized question bank.')
        qtype=str(question['question_type']).upper()
        issues=[]
        if qtype=='CODING':
            try:
                config=parse_config(question.get('coding_config'))
                validate_config(config)
            except (CodingConfigurationError,TypeError,ValueError):
                issues.append('Configure valid languages and grading test cases.')
        elif qtype in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE','ORDERING','MATCHING'):
            options=get_question_options(qid,include_correct=True)
            correct=[o for o in options if o.get('is_correct')=='Y']
            if qtype=='MCQ_SINGLE':
                if len(options)<2 or len(correct)!=1:
                    issues.append('Single-choice MCQ needs at least two options and exactly one correct key.')
                if question.get('variant_config'):
                    try:
                        config=json.loads(question['variant_config'])
                        validate_choice_variant_config(config,question['question_text'],
                                                       [int(o['option_id']) for o in options])
                    except (TypeError,ValueError,ValidationError):
                        issues.append('Arithmetic MCQ generator requires exactly four valid options.')
            elif qtype=='TRUE_FALSE':
                if len(correct)!=1:
                    issues.append('True/False question needs exactly one correct option.')
            elif qtype=='MCQ_MULTI':
                if not correct:
                    issues.append('Multiple-choice question needs at least one correct option.')
            if qtype in ('TRUE_FALSE','MCQ_MULTI') and question.get('variant_config'):
                try:
                    cfg=json.loads(question['variant_config'])
                    validate_choice_variant_config(cfg,question['question_text'],options,question_type=qtype)
                except (TypeError,ValueError,ValidationError):
                    issues.append('Choice variant configuration is invalid.')
            elif qtype=='ORDERING' and len(options)<2:
                issues.append('Ordering question needs at least two options.')
            elif qtype=='MATCHING' and not options:
                issues.append('Matching question needs linked left and right options.')
        elif qtype=='NUMERICAL':
            if question.get('variant_config'):
                try:validate_variant_config(json.loads(question['variant_config']),question['question_text'])
                except (TypeError,ValueError,ValidationError):
                    issues.append('Numerical variant configuration is invalid.')
            elif not get_numeric_rule(qid):
                issues.append('Configure an expected value and tolerance.')
        elif qtype in ('SHORT_TEXT','FILL_BLANK') and not get_keywords(qid):
            issues.append('Configure accepted answer keywords.')
        return {'question_id':qid,'question_type':qtype,
                'ready':not issues,'issues':issues,
                'message':'Checks question authoring completeness; a successful check does not replace reference-solution testing.'}

    @staticmethod
    def question_bank(user_role, instructor_id=None, user_id=None, offering_id=None, course_code=None):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        if offering_id not in (None,'') and course_code not in (None,''):
            raise ValidationError('Select a class OR course filter, not both.')
        if offering_id not in (None,''):
            validate_positive_integer(offering_id, 'offering_id')
            if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(instructor_id, int(offering_id)):
                raise PermissionDeniedError('Instructor does not teach this class.')
            return list_questions_for_bank_scope(user_id,instructor_id,offering_id=int(offering_id),admin=user_role==Roles.ADMIN)
        if course_code not in (None,''):
            if not isinstance(course_code,str) or not 1<=len(course_code)<=30 or not course_code.replace('_','').replace('-','').isalnum():
                raise ValidationError('Invalid course code.')
            if user_role == Roles.INSTRUCTOR:
                permitted = fetch_one(f"""SELECT 1 AS OK FROM {object_name('COURSE_OFFERING')} co
                  JOIN {object_name('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
                  JOIN {object_name('OFFERING_INSTRUCTOR')} oi ON oi.OFFERING_ID=co.OFFERING_ID
                  WHERE c.COURSE_CODE=? AND oi.INSTRUCTOR_ID=? FETCH FIRST 1 ROW ONLY""",
                  (course_code,int(instructor_id or 0)))
                if not permitted:
                    raise PermissionDeniedError('Instructor does not teach this course.')
            return list_questions_for_bank_scope(user_id,instructor_id,course_code=course_code,admin=user_role==Roles.ADMIN)
        if user_role == Roles.ADMIN:
            return list_questions()
        return list_questions_for_instructor(user_id, instructor_id)

    @staticmethod
    def question_detail(user_role, question_id, instructor_id=None, user_id=None):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, "question_id")
        question_id = int(question_id)

        question = get_question(question_id)
        if not question:
            raise NotFoundError("Question not found.")
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            question_id, instructor_id, user_id, edit=False
        ):
            raise PermissionDeniedError("Question is outside your authorized question bank.")

        # Return the parsed author-only rule once; the raw CLOB is not needed in JSON.
        safe_question = dict(question)
        safe_question.pop('coding_config', None)
        safe_question.pop('variant_config', None)
        return {
            "question": safe_question,
            "options": get_question_options(question_id, include_correct=True),
            "numeric_rule": get_numeric_rule(question_id),
            "variant_config": (json.loads(question['variant_config']) if question.get('variant_config') else None),
            "keywords": get_keywords(question_id),
            "coding_config": (
                parse_config(question['coding_config'])
                if question['question_type'] == 'CODING' and question.get('coding_config')
                else None
            ),
        }

    @staticmethod
    @atomic_oracle
    def configure_numeric_variant(user_role, question_id, instructor_id, user_id, config):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, 'question_id')
        qid = int(question_id)
        question = get_question(qid)
        if not question:
            raise NotFoundError('Question not found.')
        if question['question_type'] != 'NUMERICAL':
            raise ValidationError('Attempt variants are currently supported for numerical questions only.')
        if question_has_attempts(qid):
            raise BusinessRuleError('Variants and topic metadata cannot change after an attempt begins.')
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(qid, instructor_id, user_id, edit=True):
            raise PermissionDeniedError('Cannot change an attempted or unowned question.')
        # Revalidate within the write transaction. Empty config disables variants.
        encoded = None if config is None else json.dumps(
            validate_variant_config(config, question['question_text']), separators=(',', ':'))
        if set_question_variant_config(qid, encoded) != 1:
            raise BusinessRuleError('Variant configuration could not be saved.')
        return {'message':'Numerical variant configuration saved.', 'enabled':encoded is not None}

    @staticmethod
    def preview_numeric_variants(user_role, question_id, instructor_id, user_id, config, count=3):
        """Author-only preview; never persists values or exposes stored attempts."""
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, 'question_id')
        qid=int(question_id)
        question=get_question(qid)
        if not question:
            raise NotFoundError('Question not found.')
        if question['question_type']!='NUMERICAL':
            raise ValidationError('Variants are available only for numerical questions.')
        if user_role==Roles.INSTRUCTOR and not question_access_for_instructor(
                qid, instructor_id, user_id, edit=False):
            raise PermissionDeniedError('Cannot preview an unowned question.')
        if isinstance(count,bool) or not isinstance(count,int) or not 1<=count<=5:
            raise ValidationError('Preview count must be between 1 and 5.')
        normalized=validate_variant_config(config,question['question_text'])
        return {'question_id':qid,'previews':[
            build_variant(normalized,question['question_text']) for _ in range(count)],
            'disclaimer':'Temporary instructor-only examples; not used in a student attempt.'}

    @staticmethod
    @atomic_oracle
    def configure_choice_variant(user_role, question_id, instructor_id, user_id, config):
        require_role(user_role,[Roles.INSTRUCTOR,Roles.ADMIN])
        validate_positive_integer(question_id,'question_id')
        qid=int(question_id)
        question=get_question(qid)
        if not question:
            raise NotFoundError('Question not found.')
        qtype=str(question['question_type']).upper()
        if qtype not in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'):
            raise ValidationError('Arithmetic choice variants require MCQs or True/False questions.')
        if question_has_attempts(qid):
            raise BusinessRuleError('Cannot change variants after attempts have begun.')
        if user_role==Roles.INSTRUCTOR and not question_access_for_instructor(
                qid,instructor_id,user_id,edit=True):
            raise PermissionDeniedError('Cannot modify this question.')
        encoded=None
        if config is not None:
            options=get_question_options(qid,include_correct=False)
            normalized=validate_choice_variant_config(
                config,question['question_text'],
                [int(o['option_id']) for o in options] if qtype=='MCQ_SINGLE' else options,
                question_type=qtype)
            encoded=json.dumps(normalized,separators=(',',':'))
        if set_question_variant_config(qid,encoded)!=1:
            raise BusinessRuleError('Could not save MCQ variant configuration.')
        return {'question_id':qid,'enabled':encoded is not None,
                'message':'Arithmetic MCQ variants saved.'}

    @staticmethod
    def preview_choice_variants(user_role, question_id, instructor_id, user_id, config, count=3):
        require_role(user_role,[Roles.INSTRUCTOR,Roles.ADMIN])
        validate_positive_integer(question_id,'question_id')
        qid=int(question_id)
        q=get_question(qid)
        if not q:
            raise NotFoundError('Question not found.')
        qtype=str(q['question_type']).upper()
        if qtype not in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'):
            raise ValidationError('Preview is available only for supported choice questions.')
        if user_role==Roles.INSTRUCTOR and not question_access_for_instructor(
                qid,instructor_id,user_id,edit=False):
            raise PermissionDeniedError('Cannot preview an unowned question.')
        rows=get_question_options(qid,include_correct=False)
        ids=[int(x['option_id']) for x in rows] if qtype=='MCQ_SINGLE' else rows
        normalized=validate_choice_variant_config(config,q['question_text'],ids,question_type=qtype)
        return {'question_id':qid,'previews':[
            build_choice_variant(normalized,q['question_text'],ids,question_type=qtype)
            for _ in range(count)],
            'disclaimer':'Instructor-only preview. These answers are not stored on student attempts.'}

    @staticmethod
    @atomic_oracle
    def configure_question_topic(user_role, question_id, instructor_id, user_id, topic):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, 'question_id')
        qid=int(question_id)
        if not get_question(qid):
            raise NotFoundError('Question not found.')
        if question_has_attempts(qid):
            raise BusinessRuleError('Topics cannot change after quiz attempts begin.')
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(qid, instructor_id, user_id, edit=True):
            raise PermissionDeniedError('Cannot edit topic of attempted or unowned question.')
        value=str(topic or '').strip()
        if len(value)>80 or (value and not __import__('re').fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _./-]{0,79}',value)):
            raise ValidationError('Topic must be at most 80 letters/numbers with safe punctuation.')
        if set_question_topic(qid,value or None)!=1:
            raise BusinessRuleError('Topic could not be saved.')
        return {'message':'Question topic saved.', 'topic':value or None}

    @staticmethod
    @atomic_oracle
    def add_question(
        user_id,
        user_role,
        instructor_id,
        quiz_id,
        question_id,
        question_order,
        question_marks,
    ):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(quiz_id, "quiz_id")
        validate_positive_integer(question_id, "question_id")
        validate_positive_integer(question_order, "question_order")

        try:
            question_marks = float(question_marks)
        except (TypeError, ValueError) as exc:
            raise ValidationError("question_marks must be numeric.") from exc
        if question_marks <= 0:
            raise ValidationError("question_marks must be positive.")

        if not lock_quiz_for_authoring(int(quiz_id)):
            raise NotFoundError("Quiz not found.")
        quiz = get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        question = get_question(int(question_id))
        if not question:
            raise NotFoundError("Question not found.")
        if quiz.get('question_draw_count') is not None:
            if quiz.get('component_id') is not None:
                raise BusinessRuleError('Disable the official subset before changing pool membership, then review and reactivate it.')
            if len(list_quiz_pool_items(int(quiz_id))) >= 500:
                raise ValidationError('A question pool may contain at most 500 questions.')
            if question['question_type'] != 'MCQ_SINGLE':
                raise ValidationError('Random question pools currently accept single-answer MCQs only.')
            if quiz_has_attempts(int(quiz_id)):
                raise BusinessRuleError('Cannot change the question pool after attempts begin.')
        if question['question_type'] == 'CODING' and not question.get('coding_config'):
            raise ValidationError('Configure allowed languages and coding test cases before attaching.')
        if quiz_has_pending_attempts(int(quiz_id)):
            raise BusinessRuleError(
                "Finish and grade all existing quiz attempts before adding new questions. "
                "Existing answers and previously attempted question keys remain locked."
            )
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            int(question_id), instructor_id, user_id, edit=False
        ):
            raise PermissionDeniedError("Question is outside your authorized question bank.")

        if user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(
                instructor_id,
                quiz["offering_id"],
            ):
                raise PermissionDeniedError(
                    "Instructor does not own this quiz."
                )

        add_question_to_quiz(
            int(quiz_id),
            int(question_id),
            int(question_order),
            question_marks,
        )
        log_activity(
            user_id=user_id,
            activity_type=ActivityTypes.QUIZ_QUESTION_ADDED,
            activity_description=(
                f"Question {int(question_id)} added to quiz {int(quiz_id)}"
            ),
        )
        return {"message": "Question added successfully. Earlier graded attempts are unchanged."}

    @staticmethod
    @atomic_oracle
    def configure_coding(user_role, question_id, config, instructor_id=None, user_id=None):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, 'question_id')
        question_id = int(question_id)
        question = get_question(question_id)
        if not question:
            raise NotFoundError('Question not found.')
        if question['question_type'] != 'CODING':
            raise ValidationError('Coding tests can only be configured for CODING questions.')
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            question_id, instructor_id, user_id, edit=True
        ):
            raise PermissionDeniedError('Only the question owner can edit unused coding tests.')
        if question_has_attempts(question_id):
            raise BusinessRuleError('Coding tests cannot change after a student starts an attempt.')
        root=int(question.get('problem_root_id') or question_id)
        version=int(question.get('problem_version') or 1)
        if has_newer_problem_version(question_id,root,version):
            raise BusinessRuleError('Older coding-problem revisions are locked. Create a new version instead.')
        try:
            normalized = validate_config(config)
        except CodingConfigurationError as exc:
            raise ValidationError(str(exc)) from exc
        set_coding_config(question_id, json.dumps(normalized, ensure_ascii=False))
        return {'message': 'Coding languages and test cases saved.', 'test_count': len(normalized['tests'])}

    @staticmethod
    def preflight_coding_reference(user_role, question_id, instructor_id, user_id,
                                   language, code):
        """Validate an instructor's reference program against saved hidden tests.

        This is an authoring-only, read-only action. A student cannot call it;
        neither the reference source nor individual expected answers are saved.
        """
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, 'question_id')
        qid = int(question_id)
        question = get_question(qid)
        if not question:
            raise NotFoundError('Question not found.')
        if question['question_type'] != 'CODING':
            raise ValidationError('Reference validation requires a coding question.')
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            qid, instructor_id, user_id, edit=False
        ):
            raise PermissionDeniedError('Coding question is outside your authorized bank.')
        try:
            config = parse_config(question.get('coding_config'))
            solution = validate_submission({'language': language, 'code': code}, config['languages'])
            if not solution['code'].strip():
                raise ValidationError('Enter a non-empty reference program.')
            case_results = []
            score, passed, note = evaluate_code(
                question['coding_config'], json.dumps(solution), Decimal('100'),
                instructor_diagnostics=case_results)
        except CodingConfigurationError as exc:
            raise ValidationError(str(exc)) from exc
        except JudgeUnavailable as exc:
            raise BusinessRuleError('Judge is temporarily unavailable; reference check did not complete.') from exc
        from quiz.config_readiness import describe
        return {'all_passed': bool(passed), 'weighted_percent': float(score),
                'summary': note, 'total_cases': len(config['tests']),
                'case_results': case_results, 'diagnostics_available': bool(case_results),
                'configuration_readiness': describe(config),
                'saved': False, 'official_marks_updated': False}

    @staticmethod
    def add_option(
        user_id,
        question_id,
        option_text,
        is_correct,
        option_order,
        match_side=None,
        match_key=None,
        user_role=None,
        instructor_id=None,
    ):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, "question_id")
        validate_required(option_text, "option_text")
        validate_positive_integer(option_order, "option_order")

        is_correct = str(is_correct).strip().upper() if is_correct is not None else None
        if is_correct not in ("Y", "N"):
            raise ValidationError("is_correct must be Y or N.")
        if not get_question(int(question_id)):
            raise NotFoundError("Question not found.")

        question = get_question(int(question_id))
        if question_has_attempts(int(question_id)):
            raise BusinessRuleError("Question answers are locked after an associated quiz has been attempted.")
        if question['question_type'] in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE') and question.get('variant_config'):
            raise BusinessRuleError('Disable arithmetic MCQ variants before editing options.')
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            int(question_id), instructor_id, user_id, edit=True
        ):
            raise PermissionDeniedError("You may only modify your own unused questions.")
        if question["question_type"] == "MATCHING":
            match_side = str(match_side or "").strip().upper()
            if match_side not in ("L", "R"):
                raise ValidationError("MATCHING options require match_side L or R.")
            if not str(match_key or "").strip():
                raise ValidationError("MATCHING options require a shared match_key.")
        else:
            match_side = None
            match_key = None

        create_question_option(
            int(question_id),
            option_text,
            is_correct,
            int(option_order),
            match_side,
            match_key,
        )
        log_activity(
            user_id=user_id,
            activity_type=ActivityTypes.QUESTION_OPTION_CREATED,
            activity_description=(
                f"Option {int(option_order)} created for question {int(question_id)}"
            ),
        )
        return {"message": "Option added successfully"}

    @staticmethod
    def configure_numeric_rule(user_role, question_id, expected_value, tolerance, instructor_id=None, user_id=None):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, "question_id")
        question = get_question(int(question_id))
        if not question:
            raise NotFoundError("Question not found.")
        if question_has_attempts(int(question_id)):
            raise BusinessRuleError("Question answers are locked after an associated quiz has been attempted.")
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            int(question_id), instructor_id, user_id, edit=True
        ):
            raise PermissionDeniedError("You may only modify your own unused questions.")
        if question["question_type"] != "NUMERICAL":
            raise ValidationError("Numeric grading rules are only valid for NUMERICAL questions.")
        from .rc3b_exchange import numeric
        expected_value=Decimal(numeric(expected_value))
        tolerance=Decimal(numeric(tolerance,tolerance=True))
        set_numeric_rule(int(question_id), expected_value, tolerance)
        return {"message": "Numeric grading rule saved."}

    @staticmethod
    def add_question_keyword(user_role, question_id, keyword_order, keyword_text, instructor_id=None, user_id=None):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(question_id, "question_id")
        validate_positive_integer(keyword_order, "keyword_order")
        validate_required(keyword_text, "keyword_text")
        question = get_question(int(question_id))
        if not question:
            raise NotFoundError("Question not found.")
        if question_has_attempts(int(question_id)):
            raise BusinessRuleError("Question answers are locked after an associated quiz has been attempted.")
        if user_role == Roles.INSTRUCTOR and not question_access_for_instructor(
            int(question_id), instructor_id, user_id, edit=True
        ):
            raise PermissionDeniedError("You may only modify your own unused questions.")
        if question["question_type"] not in ("SHORT_TEXT", "FILL_BLANK"):
            raise ValidationError(
                "Keywords are only valid for SHORT_TEXT or FILL_BLANK questions."
            )
        add_keyword(int(question_id), int(keyword_order), str(keyword_text).strip())
        return {"message": "Keyword added."}

    @staticmethod
    def quiz_content(
        user_role,
        student_id,
        instructor_id,
        quiz_id,
    ):
        require_role(
            user_role,
            [Roles.STUDENT, Roles.INSTRUCTOR, Roles.ADMIN],
        )
        validate_positive_integer(quiz_id, "quiz_id")
        quiz_id = int(quiz_id)

        quiz = get_quiz_context(quiz_id)
        if not quiz:
            raise NotFoundError("Quiz not found.")

        include_correct = False
        attempt = None

        if user_role == Roles.STUDENT:
            attempt = get_open_attempt_for_student_quiz(student_id, quiz_id)
            if not attempt:
                raise BusinessRuleError(
                    "Start the quiz attempt before loading quiz content."
                )
            # Do not serve question content after the server-side deadline, even
            # when an unsubmitted attempt row still exists in Oracle.
            state = get_attempt_submission_state(int(attempt["attempt_id"]))
            if not state or state.get("submission_state") != "READY":
                raise BusinessRuleError(
                    "This quiz attempt has expired or closed. Submit saved answers to finalize."
                )
        elif user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(
                instructor_id,
                quiz["offering_id"],
            ):
                raise PermissionDeniedError(
                    "Instructor is not assigned to this quiz offering."
                )
            include_correct = True
        else:
            include_correct = True

        rows = get_quiz_content_rows(quiz_id, include_correct=include_correct)
        selected_ids=None
        if attempt and quiz.get('question_draw_count') is not None:
            snap=read_attempt_variant_snapshot(int(attempt['attempt_id']))
            selected_ids=read_selected_question_ids(
                snap.get('variant_snapshot') if snap else None, required=True)
            available={int(r['question_id']) for r in rows}
            if len(selected_ids)!=int(quiz['question_draw_count']) or not selected_ids <= available:
                raise BusinessRuleError('Saved attempt question pool is inconsistent.')
            rows=[r for r in rows if int(r['question_id']) in selected_ids]
        questions = []
        by_id = {}
        code_question_ids = list({int(r['question_id']) for r in rows
                                  if str(r['question_type']).upper() == 'CODING'})
        coding_metadata = get_student_coding_metadata(code_question_ids)

        for row in rows:
            question_id = int(row["question_id"])
            question = by_id.get(question_id)
            if question is None:
                question = {
                    "question_id": question_id,
                    "question_order": row["question_order"],
                    "question_marks": row["question_marks"],
                    "question_text": row["question_text"],
                    "question_type": row["question_type"],
                    "options": [],
                }
                if str(row['question_type']).upper() == 'CODING':
                    question['coding_languages'] = coding_metadata.get(question_id, {}).get('languages', [])
                    question['sample_tests'] = coding_metadata.get(question_id, {}).get('sample_tests', [])
                    for key in ('assessment_mode','function_signature'):
                        if key in coding_metadata.get(question_id, {}):
                            question[key] = coding_metadata[question_id][key]
                if str(row["question_type"]).upper() == "FILL_BLANK":
                    keyword_rows = get_keywords(question_id)
                    # Students need only the number and positions of blanks.
                    # KEYWORD_TEXT is an instructor-only answer key.
                    question["keywords"] = (
                        keyword_rows if include_correct else
                        [{"keyword_order": k["keyword_order"]} for k in keyword_rows]
                    )
                by_id[question_id] = question
                questions.append(question)

            if row.get("option_id") is not None:
                qtype = str(row["question_type"]).upper()
                secret_option = not include_correct and qtype in ("ORDERING", "MATCHING")
                option = {
                    "option_id": (
                        _student_option_token(attempt["attempt_id"], question_id, row["option_id"])
                        if secret_option else int(row["option_id"])
                    ),
                    "option_text": row["option_text"],
                }
                if include_correct:
                    option.update({
                        "option_order": row["option_order"],
                        "match_side": row.get("match_side"),
                        "match_key": row.get("match_key"),
                        "is_correct": row["is_correct"],
                    })
                elif qtype == "MATCHING":
                    # Side is necessary for the UI, but the matching key is secret.
                    option["match_side"] = row.get("match_side")
                question["options"].append(option)

        if not include_correct:
            for question in questions:
                qtype = str(question["question_type"]).upper()
                if qtype in ("MCQ_SINGLE", "MCQ_MULTI", "TRUE_FALSE", "ORDERING", "MATCHING"):
                    # Stable per-attempt random order prevents the instructor's
                    # authoring order from becoming a visible answer clue.
                    question["options"] = _student_option_shuffle(
                        question["options"], attempt["attempt_id"], question["question_id"]
                    )

        if attempt and quiz.get('randomize_questions') == 'Y':
            # Per-attempt display order only; answer FKs and grading stay fixed.
            questions = _student_question_shuffle(
                questions, quiz_id, attempt['attempt_id'])

        if attempt:
            raw_snapshot=read_attempt_variant_snapshot(int(attempt['attempt_id']))
            variants=parse_snapshot(raw_snapshot.get('variant_snapshot') if raw_snapshot else None)
            source=get_quiz_variant_source(quiz_id)
            require_snapshot((str(q['question_id']) for q in source if q.get('variant_config')
                              and (selected_ids is None or int(q['question_id']) in selected_ids)),variants)
            for question in questions:
                variant=(variants or {}).get(str(question['question_id']))
                if variant:
                    question['question_text']=variant['question_text']
                    if variant.get('kind') in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'):
                        options_by_id={str(o['option_id']):o for o in question['options']}
                        if set(options_by_id)!=set(variant['option_texts']):
                            raise BusinessRuleError('Saved variant option list does not match question content.')
                        for option_id,label in variant['option_texts'].items():
                            options_by_id[option_id]['option_text']=label
                    # Never copy expected_value, correct_option_id or grading configuration to students.

        saved_responses = {}
        if attempt:
            saved_by_question = load_responses(int(attempt["attempt_id"]))
            for q in questions:
                qid = int(q["question_id"])
                saved = saved_by_question.get(qid)
                if not saved:
                    continue
                qtype = str(q["question_type"]).upper()
                if qtype == "MCQ_MULTI":
                    answer = [str(n) for n in saved["selected_ids"]]
                elif qtype in ("MCQ_SINGLE", "TRUE_FALSE"):
                    answer = str(saved["selected_ids"][0]) if saved["selected_ids"] else ""
                elif qtype == "ORDERING":
                    answer = [_student_option_token(attempt["attempt_id"], qid, x["option_id"])
                              for x in sorted(saved["order_items"], key=lambda x: int(x["position_order"]))]
                elif qtype == "MATCHING":
                    answer = [{"left_option_id": _student_option_token(attempt["attempt_id"], qid, x["left_option_id"]),
                               "right_option_id": _student_option_token(attempt["attempt_id"], qid, x["right_option_id"])}
                              for x in saved["match_items"]]
                elif qtype == 'CODING':
                    try:
                        answer = json.loads(saved['response_text'] or '{}')
                        if not isinstance(answer, dict):
                            answer = {'language': 'python', 'code': ''}
                    except (ValueError, TypeError):
                        answer = {'language': 'python', 'code': ''}
                elif qtype == "FILL_BLANK":
                    try:
                        answer = json.loads(saved["response_text"] or "[]")
                    except (ValueError, TypeError):
                        answer = []
                else:
                    answer = saved["response_text"] or ""
                saved_responses[qid] = answer

        quiz_data = (
            {key: quiz.get(key) for key in (
                "quiz_id", "quiz_title", "component_id", "open_at", "close_at",
                "duration_minutes", "max_attempts", "offering_id", "is_practice",
                "course_code", "course_name", "section_code",
            )}
            if user_role == Roles.STUDENT else dict(quiz)
        )
        # Explicit student allowlist: future quiz-context columns cannot
        # accidentally expose answer or marking metadata in this payload.
        # Correct-answer visibility is never implied by metadata; student content
        # deliberately contains no IS_CORRECT values.
        return {
            "quiz": quiz_data,
            "attempt_id": attempt["attempt_id"] if attempt else None,
            "attempt_started_at": attempt.get("started_at") if attempt else None,
            "saved_responses": saved_responses,
            "question_count": len(questions),
            "questions": questions,
        }

    @staticmethod
    def pending_attempt(student_id, user_role, quiz_id):
        """Return only the caller's pending attempt ID and finalization state.

        Expired and closed attempts cannot view questions or change answers,
        but can be finalized using the existing authenticated submit endpoint.
        """
        require_role(user_role, [Roles.STUDENT])
        validate_positive_integer(quiz_id, "quiz_id")
        if not get_quiz(int(quiz_id)):
            raise NotFoundError("Quiz not found.")
        pending = get_pending_attempt_for_student_quiz(int(student_id), int(quiz_id))
        if not pending:
            return {"attempt_id": None, "submission_state": None}
        attempt_id = int(pending["attempt_id"])
        state = get_attempt_submission_state(attempt_id)
        if not state or state.get("submission_state") == "ALREADY_SUBMITTED":
            return {"attempt_id": None, "submission_state": None}
        return {
            "attempt_id": attempt_id,
            "submission_state": state["submission_state"],
        }

    @staticmethod
    @atomic_oracle
    def start_attempt(user_id, student_id, user_role, quiz_id):
        require_role(user_role, [Roles.STUDENT])
        validate_positive_integer(quiz_id, "quiz_id")

        quiz = get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if not lock_quiz_for_authoring(int(quiz_id)):
            raise NotFoundError("Quiz not found.")
        # An ambiguous network retry must not allocate another attempt or
        # regenerate an existing student's variant snapshot.
        from assignments.repository import student_has_assignment_offering
        quiz=get_quiz_context(int(quiz_id))
        if not quiz or not student_has_assignment_offering(int(student_id),int(quiz['offering_id'])):
            raise PermissionDeniedError('Active course enrollment required.')
        pending=get_pending_attempt_for_student_quiz(int(student_id),int(quiz_id))
        if pending:
            state=get_attempt_submission_state(int(pending['attempt_id']))
            if state and state.get('submission_state')=='READY':
                return {'message':'Existing quiz attempt recovered','attempt_id':int(pending['attempt_id']),'attempt_no':int(pending['attempt_no']),'recovered':True}
            raise BusinessRuleError('Finalize the existing closed or expired attempt before starting another.')
        attempt = start_quiz_attempt(int(quiz_id), int(student_id))
        if not attempt:
            raise ValidationError(
                "Quiz attempt was created but could not be loaded."
            )

        _initialize_variants_for_new_attempt(int(quiz_id), int(attempt['attempt_id']))

        log_activity(
            user_id=user_id,
            activity_type=ActivityTypes.QUIZ_ATTEMPT_STARTED,
            activity_description=(
                f"Quiz attempt started: {int(quiz_id)} "
                f"attempt {int(attempt['attempt_no'])}"
            ),
        )
        return {
            "message": "Quiz attempt started successfully",
            "attempt_id": int(attempt["attempt_id"]),
            "attempt_no": int(attempt["attempt_no"]),
        }

    @staticmethod
    @atomic_oracle
    def submit_response(
        user_id,
        student_id,
        user_role,
        attempt_id,
        question_id,
        response_text,
        ordered_option_ids=None,
        matching_pairs=None,
        selected_option_ids=None,
    ):
        require_role(user_role, [Roles.STUDENT])
        validate_positive_integer(attempt_id, "attempt_id")
        validate_positive_integer(question_id, "question_id")

        # Reject foreign attempts before acquiring their row lock. Recheck
        # ownership and finalization once the lock has actually been acquired.
        attempt = get_attempt(int(attempt_id))
        if not attempt:
            raise NotFoundError("Quiz attempt not found.")
        if int(attempt["student_id"]) != int(student_id):
            raise PermissionDeniedError("This quiz attempt belongs to another student.")
        # Serializes student autosave and submission under the same parent row.
        attempt = lock_attempt_for_answer_update(int(attempt_id))
        if not attempt:
            raise NotFoundError("Quiz attempt not found.")
        if int(attempt["student_id"]) != int(student_id):
            raise PermissionDeniedError(
                "This quiz attempt belongs to another student."
            )
        if attempt.get("submitted_at") is not None:
            raise BusinessRuleError("This quiz attempt has already been submitted.")
        state = get_attempt_submission_state(int(attempt_id))
        if not state or state.get("submission_state") != "READY":
            raise BusinessRuleError("This quiz attempt has expired or closed. Submit it to finalize saved answers.")

        q = get_question(int(question_id))
        if not q:
            raise NotFoundError("Question not found.")

        if not question_belongs_to_quiz(int(attempt["quiz_id"]), int(question_id)):
            raise ValidationError("Question does not belong to this quiz.")
        owner_quiz=get_quiz(int(attempt['quiz_id']))
        if owner_quiz and owner_quiz.get('question_draw_count') is not None:
            saved=read_attempt_variant_snapshot(int(attempt_id))
            selected=read_selected_question_ids(
                saved.get('variant_snapshot') if saved else None, required=True)
            if int(question_id) not in selected:
                raise PermissionDeniedError('This question is not in your attempt.')

        # FILL_BLANK answers are stored in the existing RESPONSE_TEXT column
        # as an ordered JSON array.  Each array element represents one blank.
        if q["question_type"] == "FILL_BLANK":
            if not isinstance(response_text, list):
                raise ValidationError(
                    "FILL_BLANK response_text must be an ordered list of answers."
                )
            if any(not isinstance(value, str) for value in response_text):
                raise ValidationError(
                    "Each FILL_BLANK answer must be text."
                )
            response_text = json.dumps(
                response_text,
                ensure_ascii=False,
                separators=(",", ":"),
            )

        if q['question_type'] == 'CODING':
            try:
                config = parse_config(q.get('coding_config'))
                response_text = json.dumps(
                    validate_submission(response_text, config['languages']),
                    ensure_ascii=False, separators=(',', ':'),
                )
            except CodingConfigurationError as exc:
                raise ValidationError(str(exc)) from exc

        # The student endpoint accepts opaque handles for these two types;
        # only server-side code translates them into Oracle OPTION_ID values.
        if q["question_type"] == "ORDERING":
            ordered_option_ids = _resolve_student_option_ids(
                attempt_id, question_id, ordered_option_ids or []
            )
            if len(set(ordered_option_ids)) != len(ordered_option_ids):
                raise ValidationError("An ordering option cannot appear more than once.")
        elif q["question_type"] == "MATCHING":
            raw_pairs = matching_pairs or []
            if not isinstance(raw_pairs, list) or any(not isinstance(p, dict) for p in raw_pairs):
                raise ValidationError("matching_pairs must be a list of left/right option objects.")
            left = _resolve_student_option_ids(
                attempt_id, question_id, [p.get("left_option_id") for p in raw_pairs]
            )
            right = _resolve_student_option_ids(
                attempt_id, question_id, [p.get("right_option_id") for p in raw_pairs]
            )
            matching_pairs = [
                {"left_option_id": l, "right_option_id": r}
                for l, r in zip(left, right)
            ]
            if len(set(left)) != len(left) or len(set(right)) != len(right):
                raise ValidationError("Each left/right matching option may occur only once.")
            sides = {int(o["option_id"]): o.get("match_side") for o in get_question_options(int(question_id))}
            if any(sides.get(l) != "L" or sides.get(r) != "R" for l, r in zip(left, right)):
                raise ValidationError("Each match must pair a left option with a right option.")

        if q["question_type"] in ("MCQ_SINGLE", "MCQ_MULTI", "TRUE_FALSE"):
            if selected_option_ids is None:
                selected_option_ids = []
            if not isinstance(selected_option_ids, list):
                raise ValidationError("selected_option_ids must be a list.")
            allowed = {int(o["option_id"]) for o in get_question_options(int(question_id))}
            # Do not silently coerce booleans or fractional option identifiers.
            if len(selected_option_ids) > len(allowed):
                raise ValidationError("Too many selected options.")
            for value in selected_option_ids:
                validate_positive_integer(value, "option_id")
            selections = [int(value) for value in selected_option_ids]
            if len(selections) != len(set(selections)) or any(i not in allowed for i in selections):
                raise ValidationError("Duplicate or invalid selected option.")
            if q["question_type"] != "MCQ_MULTI" and len(selections) > 1:
                raise ValidationError("Only one option can be selected for this question.")
        else:
            selections = []

        existing = get_response_by_attempt_question(int(attempt_id), int(question_id))
        if existing:
            response = existing
            replace_response_text(int(existing["response_id"]), response_text)
            clear_response_children(int(existing["response_id"]))
        else:
            response = create_response(int(attempt_id), int(question_id), response_text)
        if not response:
            raise ValidationError(
                "Quiz response was created but could not be reloaded."
            )

        for option_id in selections:
            add_response_option(int(response["response_id"]), option_id)

        if q["question_type"] == "ORDERING":
            for pos, option_id in enumerate(ordered_option_ids or [], start=1):
                add_response_order(int(response["response_id"]), pos, int(option_id))

        if q["question_type"] == "MATCHING":
            for pair in matching_pairs or []:
                add_response_match(
                    int(response["response_id"]),
                    int(pair["left_option_id"]),
                    int(pair["right_option_id"]),
                )

        log_activity(
            user_id=user_id,
            activity_type=ActivityTypes.QUIZ_RESPONSE_SUBMITTED,
            activity_description=(
                f"Response submitted for question {int(question_id)} "
                f"in attempt {int(attempt_id)}"
            ),
        )
        return {
            "message": "Response submitted successfully",
            "response_id": int(response["response_id"]),
            "attempt_id": int(response["attempt_id"]),
            "question_id": int(response["question_id"]),
        }

    @staticmethod
    @atomic_oracle
    def add_response_option(
        student_id,
        user_role,
        response_id,
        option_id,
    ):
        require_role(user_role, [Roles.STUDENT])
        validate_positive_integer(response_id, "response_id")
        validate_positive_integer(option_id, "option_id")

        response = get_response(response_id)
        if not response:
            raise NotFoundError("Quiz response not found.")
        if int(response["student_id"]) != int(student_id):
            raise PermissionDeniedError(
                "This quiz response belongs to another student."
            )
        # All answer writes, including this legacy append route, use the same
        # parent lock as replacement/autosave and finalization.
        attempt_id = int(response["attempt_id"])
        attempt = lock_attempt_for_answer_update(attempt_id)
        if not attempt:
            raise NotFoundError("Quiz attempt not found.")
        if int(attempt["student_id"]) != int(student_id):
            raise PermissionDeniedError("This quiz attempt belongs to another student.")
        if attempt.get("submitted_at") is not None:
            raise BusinessRuleError("This quiz attempt has already been submitted.")
        response = get_response(int(response_id))
        if not response or int(response["attempt_id"]) != attempt_id:
            raise NotFoundError("Quiz response not found.")
        if int(response["student_id"]) != int(student_id):
            raise PermissionDeniedError("This quiz response belongs to another student.")
        state = get_attempt_submission_state(attempt_id)
        if not state or state.get("submission_state") != "READY":
            raise BusinessRuleError("This quiz attempt has expired or closed.")

        option = get_option(int(option_id))
        if not option:
            raise NotFoundError("Question option not found.")
        if int(option["question_id"]) != int(response["question_id"]):
            raise ValidationError(
                "Selected option does not belong to the response question."
            )

        question_id = int(response["question_id"])
        question = get_question(question_id)
        if not question or question.get("question_type") not in ("MCQ_SINGLE", "MCQ_MULTI", "TRUE_FALSE"):
            raise ValidationError("This response does not accept choice options.")
        quiz_id = int(attempt["quiz_id"])
        if not question_belongs_to_quiz(quiz_id, question_id):
            raise ValidationError("Question does not belong to this quiz.")
        quiz = get_quiz(quiz_id)
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if quiz.get("question_draw_count") is not None:
            snapshot = read_attempt_variant_snapshot(attempt_id)
            selected = read_selected_question_ids(snapshot.get("variant_snapshot") if snapshot else None, required=True)
            if question_id not in selected:
                raise PermissionDeniedError("This question is not in your attempt.")
        existing = {int(row["option_id"]) for row in get_selected_options(int(response_id))}
        if int(option_id) in existing:
            return {"message": "Response option added successfully"}
        if existing and question["question_type"] != "MCQ_MULTI":
            raise ValidationError("Only one option can be selected for this question.")
        add_response_option(int(response_id), int(option_id))
        return {"message": "Response option added successfully"}

    @staticmethod
    def submit_attempt(user_id, student_id, user_role, attempt_id):
        require_role(user_role, [Roles.STUDENT])
        validate_positive_integer(attempt_id, "attempt_id")

        attempt = get_attempt(attempt_id)
        if not attempt:
            raise NotFoundError("Quiz attempt not found.")
        if int(attempt["student_id"]) != int(student_id):
            raise PermissionDeniedError(
                "This quiz attempt belongs to another student."
            )

        # Commit finalization before invoking the potentially slow coding judge.
        # Re-read under the same parent lock used by every student answer write.
        with oracle_transaction():
            attempt = lock_attempt_for_answer_update(int(attempt_id))
            if not attempt:
                raise NotFoundError("Quiz attempt not found.")
            if int(attempt["student_id"]) != int(student_id):
                raise PermissionDeniedError("This quiz attempt belongs to another student.")
            state = get_attempt_submission_state(int(attempt_id))
            if not state:
                raise NotFoundError("Quiz attempt not found.")
            if attempt.get("submitted_at") is not None or state["submission_state"] == "ALREADY_SUBMITTED":
                raise BusinessRuleError("Quiz attempt has already been submitted.")
            if state["submission_state"] not in ("READY", "DURATION_EXPIRED", "QUIZ_CLOSED"):
                raise BusinessRuleError("Quiz attempt cannot be finalized in its current state.")
            # Expiry prevents further answer writes, not finalization of saved answers.
            submit_quiz_attempt(int(attempt_id))
            log_activity(
                user_id=user_id,
                activity_type=ActivityTypes.QUIZ_ATTEMPT_SUBMITTED,
                activity_description=f"Quiz attempt submitted: {int(attempt_id)}",
            )
        try:
            # Internal grade values must NEVER be serialized in a student
            # submission response. The flag may still prohibit mark viewing.
            auto_grade_attempt(int(attempt_id))
            grading_state = "PROCESSED"
        except Exception:
            # Submission is authoritative. Grading can be retried by an
            # instructor; do not disclose Oracle errors to the student.
            grading_state = "RETRY_REQUIRED"
        return {
            "message": "Quiz attempt submitted successfully",
            "grading": {"status": grading_state},
        }

    @staticmethod
    def attempt_result(student_id, user_role, attempt_id):
        require_role(user_role, [Roles.STUDENT])
        validate_positive_integer(attempt_id, "attempt_id")
        attempt_id = int(attempt_id)

        result = get_attempt_result_context(attempt_id)
        if not result:
            raise NotFoundError("Quiz attempt not found.")
        if int(result["student_id"]) != int(student_id):
            raise PermissionDeniedError(
                "This quiz attempt belongs to another student."
            )
        if result["submitted_at"] is None:
            raise BusinessRuleError(
                "Quiz result is available only after the attempt is submitted."
            )
        if result["allow_mark_view"] != "Y":
            raise PermissionDeniedError(
                "Quiz marks are not currently visible."
            )
        # Prevent grade-oracle probing across retakes. An unsubmitted attempt
        # must never make previous marks visible just by using the last slot.
        if not result.get("review_allowed"):
            raise PermissionDeniedError(
                "Quiz marks become visible after all attempts are submitted or the quiz closes."
            )
        if result.get("component_id") is not None and result.get("grading_status") != "RELEASED":
            raise PermissionDeniedError("Official quiz marks have not been released.")
        # Auto-graded practice quizzes are viewable after the end-of-attempt gate when the instructor
        # enables mark visibility. Manual-review quizzes remain hidden until
        # an instructor has reviewed them.
        if result.get("grading_status") not in ("AUTO_GRADED", "REVIEWED", "RELEASED") or (
            int(result.get("long_text_count") or 0) and result.get("grading_status") == "AUTO_GRADED"
        ):
            raise PermissionDeniedError("Quiz marks are pending instructor review.")

        return {
            "attempt_id": result["attempt_id"],
            "attempt_no": result["attempt_no"],
            "quiz_id": result["quiz_id"],
            "quiz_title": result["quiz_title"],
            "component_id": result["component_id"],
            "component_name": result["component_name"],
            "offering_id": result["offering_id"],
            "submitted_at": result["submitted_at"],
            "max_marks": result["max_marks"],
            "grading_id": result["grading_id"],
            "mark_id": None,  # No single STUDENT_MARK row belongs to this attempt.
            "marks_obtained": result["final_marks"],
            "recorded_at": result["graded_at"],
            "mark_scope": "QUIZ_ATTEMPT_FINAL_MARK",
        }

    @staticmethod
    def retry_auto_grading(user_id, instructor_id, user_role, attempt_id):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        validate_positive_integer(attempt_id, "attempt_id")

        attempt = get_attempt(int(attempt_id))
        if not attempt:
            raise NotFoundError("Quiz attempt not found.")
        if attempt["submitted_at"] is None:
            raise BusinessRuleError("Only successfully submitted attempts can be auto-graded.")

        quiz = get_quiz_context(int(attempt["quiz_id"]))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(
            instructor_id, quiz["offering_id"]
        ):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")

        grading = auto_grade_attempt(
            int(attempt_id),
            recorder_user_id=int(user_id) if user_role == Roles.INSTRUCTOR else None,
        )
        return grading

    @staticmethod
    def instructor_grading_list(user_role, instructor_id, quiz_id):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        quiz = get_quiz_context(int(quiz_id))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(
            instructor_id, quiz["offering_id"]
        ):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")
        return list_quiz_gradings(int(quiz_id))

    @staticmethod
    @atomic_oracle
    def instructor_grading_detail(user_role, instructor_id, attempt_id):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        grading = get_grading_for_attempt(int(attempt_id))
        if not grading:
            raise NotFoundError("Automatic grading record not found.")
        quiz = get_quiz_context(int(grading["quiz_id"]))
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(
            instructor_id, quiz["offering_id"]
        ):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")
        # Read the header and question rows under the cooperating grading lock
        # so the revision describes exactly the snapshot shown to the instructor.
        enrollment = get_enrollment_context_for_quiz_attempt(int(attempt_id))
        if not enrollment:
            raise BusinessRuleError("Quiz enrollment not found.")
        from .auto_grader import lock_quiz_enrollment
        lock_quiz_enrollment(int(enrollment["enrollment_id"]))
        grading = get_grading_for_attempt(int(attempt_id))
        if not grading:
            raise NotFoundError("Automatic grading record not found.")
        quiz = get_quiz_context(int(grading["quiz_id"]))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(instructor_id, quiz["offering_id"]):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")
        grades = get_question_grades(int(grading["grading_id"]))
        return {"grading": grading, "question_grades": grades,
                "grading_revision": grading_revision(grading, grades)}

    @staticmethod
    @atomic_oracle
    def review_grading(
        user_id,
        instructor_id,
        user_role,
        attempt_id,
        final_marks=None,
        notes=None,
        question_reviews=None,
        expected_revision=None,
    ):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        grading = get_grading_for_attempt(int(attempt_id))
        if not grading:
            raise NotFoundError("Automatic grading record not found.")
        quiz = get_quiz_context(int(grading["quiz_id"]))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(
            instructor_id, quiz["offering_id"]
        ):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")

        enrollment = get_enrollment_context_for_quiz_attempt(int(attempt_id))
        if not enrollment:
            raise BusinessRuleError("Quiz enrollment not found.")
        from .auto_grader import lock_quiz_enrollment
        lock_quiz_enrollment(int(enrollment["enrollment_id"]))
        grading = get_grading_for_attempt(int(attempt_id))
        if not grading:
            raise BusinessRuleError("This grading record is not open for review.")
        quiz = get_quiz_context(int(grading["quiz_id"]))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(instructor_id, quiz["offering_id"]):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")
        grades = get_question_grades(int(grading["grading_id"]))
        require_grading_revision(expected_revision, grading, grades)
        if grading.get("grading_status") not in ("AUTO_GRADED", "REVIEWED"):
            raise BusinessRuleError("This grading record is not open for review.")
        if notes is not None and (not isinstance(notes, str) or len(notes.encode("utf-8")) > 1000):
            raise ValidationError("Instructor notes must be text of at most 1000 UTF-8 bytes.")
        long_text = {int(g["question_id"]): g for g in grades if g["question_type"] == "LONG_TEXT"}
        reviewable = {int(g["question_id"]): g for g in grades if g["question_type"] in ("LONG_TEXT", "CODING")}
        if question_reviews is None:
            question_reviews = []
        if not isinstance(question_reviews, list) or len(question_reviews) > len(reviewable):
            raise ValidationError("question_reviews must be a list with at most one entry per reviewable question.")
        new_scores = {int(g["question_id"]): Decimal(str(g["marks_awarded"])) for g in grades}
        updated = set()
        saved_feedback = {}
        from .verdict_summary import merge_review_note
        for item in question_reviews:
            if not isinstance(item, dict):
                raise ValidationError("Each question review must be an object.")
            try:
                qid = item["question_id"]
                if type(qid) is not int or qid <= 0: raise ValueError("Invalid question ID")
                marks = Decimal(str(item["marks_awarded"]))
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                raise ValidationError("Invalid question review marks or question ID.") from exc
            if qid not in reviewable or qid in updated:
                raise ValidationError("Each coding or long-text question may be reviewed once.")
            if not marks.is_finite() or marks < 0 or marks > Decimal(str(reviewable[qid]["max_marks"])) or marks.as_tuple().exponent < -2:
                raise ValidationError("Reviewed marks must be within the question maximum.")
            feedback = item.get("feedback")
            if not isinstance(feedback,str) or not feedback.strip() or len(feedback.strip().encode("utf-8")) > 1000:
                raise ValidationError("Provide up to 1000 characters of rubric feedback per reviewed answer.")
            try:
                saved_feedback[qid] = merge_review_note(reviewable[qid].get('grading_note') if reviewable[qid]['question_type']=='CODING' else None, feedback.strip())
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            updated.add(qid)
            new_scores[qid] = marks
        if not set(long_text) <= updated:
            raise ValidationError("Every long-text question needs marks and rubric feedback before review.")
        computed_total = sum(new_scores.values(), Decimal("0"))
        if not computed_total.is_finite() or computed_total > Decimal(str(grading["max_marks"])):
            raise ValidationError("Question-level marks exceed the quiz maximum.")
        is_practice = grading['component_id'] is None
        if is_practice and final_marks is not None:
            try:
                awarded = Decimal(str(final_marks))
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ValidationError("Practice final marks must be numeric.") from exc
            if (not awarded.is_finite() or awarded < 0
                    or awarded > Decimal(str(grading['max_marks']))
                    or awarded.as_tuple().exponent < -2):
                raise ValidationError("Practice marks must be 0–quiz maximum, with at most two decimals.")
            if awarded != computed_total and (not isinstance(notes, str) or not notes.strip()):
                raise ValidationError("Explain instructor-adjusted practice marks in the notes.")
            final_marks = float(awarded)
        else:
            # Graded quizzes must equal their question-level sum, without overrides.
            if final_marks is not None:
                try:
                    requested = Decimal(str(final_marks))
                except (InvalidOperation, TypeError, ValueError) as exc:
                    raise ValidationError("Final marks must be numeric.") from exc
                if not requested.is_finite() or abs(requested - computed_total) > Decimal('0.011'):
                    raise ValidationError("Final marks must equal the sum of question-level marks.")
            final_marks = float(computed_total)

        for item in question_reviews:
            qid = int(item["question_id"])
            mark = new_scores[qid]
            changed_row = set_question_grade(
                int(grading["grading_id"]), qid, mark,
                "Y" if mark == Decimal(str(reviewable[qid]["max_marks"])) else "N",
                saved_feedback[qid],
            )
            if changed_row != 1:
                raise BusinessRuleError("Unable to update the question's grading record.")
            if reviewable[qid]['question_type']=='CODING':
                log_activity(user_id,'CODING_MARK_REVIEWED',f'attempt={int(attempt_id)}; question={qid}; previous={reviewable[qid]["marks_awarded"]}; reviewed={mark}')

        changed = update_grading_review(
            int(grading["grading_id"]),
            final_marks,
            int(user_id),
            notes,
        )
        if changed == 0:
            raise BusinessRuleError("Only auto-graded or reviewed attempts can be updated.")

        # The one STUDENT_MARK row represents the highest graded attempt.
        # Do not overwrite it blindly with the attempt just reviewed.
        if grading["component_id"] is not None:
            synchronize_quiz_component_mark(
                int(grading["component_id"]),
                int(enrollment["enrollment_id"]),
                int(grading["quiz_id"]),
                int(grading["student_id"]),
                int(user_id),
            )
        return {"message": "Question-level review and final mark stored atomically.", "final_marks": final_marks}

    @staticmethod
    @atomic_oracle
    def release_grading(
        user_id,
        instructor_id,
        user_role,
        attempt_id,
        expected_revision=None,
    ):
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])
        grading = get_grading_for_attempt(int(attempt_id))
        if not grading:
            raise NotFoundError("Automatic grading record not found.")
        quiz = get_quiz_context(int(grading["quiz_id"]))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(
            instructor_id, quiz["offering_id"]
        ):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")

        # Serialize release with manual review and auto-grading, then refresh
        # authorization and grading state after any wait for the enrollment lock.
        enrollment = get_enrollment_context_for_quiz_attempt(int(attempt_id))
        if not enrollment:
            raise BusinessRuleError("Quiz enrollment not found.")
        from .auto_grader import lock_quiz_enrollment
        lock_quiz_enrollment(int(enrollment["enrollment_id"]))
        grading = get_grading_for_attempt(int(attempt_id))
        if not grading:
            raise BusinessRuleError("Review the automatic grade before releasing it.")
        quiz = get_quiz_context(int(grading["quiz_id"]))
        if not quiz:
            raise NotFoundError("Quiz not found.")
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(instructor_id, quiz["offering_id"]):
            raise PermissionDeniedError("Instructor is not assigned to this quiz offering.")
        grades = get_question_grades(int(grading["grading_id"]))
        require_grading_revision(expected_revision, grading, grades)
        if grading.get("grading_status") != "REVIEWED":
            raise BusinessRuleError("Review the automatic grade before releasing it.")
        validate_release_snapshot(grading, grades)
        changed = release_grading(int(grading["grading_id"]))
        if changed == 0:
            raise BusinessRuleError("Review the automatic grade before releasing it.")

        return {"message": "Quiz marks released. Student visibility still follows the quiz mark-view control."}

    @staticmethod
    def student_attempts(student_id, user_role, offering_id=None, practice_only=False):
        require_role(user_role, [Roles.STUDENT])
        if offering_id not in (None, ''):
            validate_positive_integer(offering_id, 'offering_id')
            offering_id = int(offering_id)
        if practice_only and offering_id is None:
            raise ValidationError('offering_id is required for course-only practice scores.')
        rows = list_student_quiz_attempts(int(student_id))
        attempts = []
        for row in rows:
            is_practice = row['component_id'] is None
            if practice_only:
                if not is_practice or int(row['offering_id']) != offering_id:
                    continue
            elif is_practice:
                # Global attempt history and My Performance contain graded quizzes only.
                continue
            elif offering_id is not None and int(row['offering_id']) != offering_id:
                continue
            allow_marks = str(row.get("allow_mark_view", "N")).upper() == "Y"
            status = row.get("grading_status")
            marks_available = allow_marks and bool(row.get("review_allowed")) and status in ("AUTO_GRADED", "REVIEWED", "RELEASED") and not (
                status == "AUTO_GRADED" and int(row.get("long_text_count") or 0) > 0
            )
            if not is_practice and status != "RELEASED":
                marks_available = False
            attempts.append({
                "attempt_id": row["attempt_id"],
                "quiz_id": row["quiz_id"],
                "attempt_no": row["attempt_no"],
                "quiz_title": row["quiz_title"],
                "component_id": row["component_id"],
                "is_practice": row["component_id"] is None,
                "component_name": row["component_name"],
                "component_max_marks": row["component_max_marks"],
                "quiz_max_marks": row["quiz_max_marks"],
                "course_code": row["course_code"],
                "course_name": row["course_name"],
                "offering_id": row["offering_id"],
                "started_at": row["started_at"],
                "submitted_at": row["submitted_at"],
                "grading_status": status,
                "marks_visible": marks_available,
                "marks_obtained": row["final_marks"] if marks_available else None,
                "max_marks": row["quiz_max_marks"] if marks_available else None,
                "answer_review_visible": (
                    str(row.get("allow_answer_review", "N")).upper() == "Y"
                    and bool(row.get("review_allowed")) and marks_available
                ),
            })
        return {"attempts": attempts}

    @staticmethod
    def attempt_review(student_id, user_role, attempt_id):
        require_role(user_role, [Roles.STUDENT])
        validate_positive_integer(attempt_id, "attempt_id")
        attempt_id = int(attempt_id)

        context = get_attempt_result_context(attempt_id)
        if not context:
            raise NotFoundError("Quiz attempt not found.")
        if int(context["student_id"]) != int(student_id):
            raise PermissionDeniedError(
                "This quiz attempt belongs to another student."
            )
        if context["submitted_at"] is None:
            raise BusinessRuleError(
                "Quiz review is available only after the attempt is submitted."
            )
        # Review includes per-question marks and correctness. Never expose it
        # while the separate mark-publication control is disabled.
        if context.get("allow_mark_view") != "Y":
            raise PermissionDeniedError("Quiz marks are not currently visible.")
        if context["allow_answer_review"] != "Y" or not context.get("review_allowed"):
            raise PermissionDeniedError(
                "Answer keys are hidden until all attempts are used or the quiz closes."
            )
        if context.get("component_id") is not None and context.get("grading_status") != "RELEASED":
            raise PermissionDeniedError("Official quiz marks have not been released.")
        if context.get("grading_status") not in ("REVIEWED", "RELEASED") and (
            int(context.get("long_text_count") or 0) or context.get("grading_status") != "AUTO_GRADED"
        ):
            raise PermissionDeniedError("Quiz answers are pending instructor review.")

        # Student review is deliberately response-only. The instructor's
        # visibility flag permits viewing one's own work, NOT answer keys.
        # Never read or serialize QUESTION_OPTION.IS_CORRECT, OPTION_ORDER,
        # MATCH_KEY, numerical rules, keywords or CODING_CONFIG on this path.
        # Correctness and per-question grading notes can also leak keys through
        # repeated attempts; those remain instructor-only.
        question_rows = get_attempt_review_questions(attempt_id)
        raw_snapshot = read_attempt_variant_snapshot(attempt_id)
        variants = parse_snapshot(raw_snapshot.get('variant_snapshot') if raw_snapshot else None) or {}
        questions = []
        for row in question_rows:
            qid = int(row["question_id"])
            response_id = row.get("response_id")
            selected = get_selected_options(response_id)
            variant = variants.get(str(qid), {})
            if variant.get('kind') in ('MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'):
                selected=[{**opt,'option_text':variant['option_texts'].get(str(opt['option_id']),opt['option_text'])}
                          for opt in selected]
            question = {
                "question_id": qid,
                "question_order": row["question_order"],
                "question_marks": row["question_marks"],
                "question_text": variants.get(str(qid),{}).get('question_text', row['question_text']),
                "question_type": str(row["question_type"]).upper(),
                "response_text": row.get("response_text"),
                "options": [
                    {"option_text": item["option_text"], "is_selected": True}
                    for item in selected
                ],
                "response_order": [
                    {"position_order": item["position_order"], "option_text": item["option_text"]}
                    for item in get_response_order_items(response_id)
                ],
                "response_matches": [
                    {"left_option_text": item["left_option_text"],
                     "right_option_text": item["right_option_text"]}
                    for item in get_response_match_items(response_id)
                ],
            }
            questions.append(question)

        return {
            "attempt_id": context["attempt_id"],
            "attempt_no": context["attempt_no"],
            "quiz_id": context["quiz_id"],
            "quiz_title": context["quiz_title"],
            "submitted_at": context["submitted_at"],
            "question_count": len(questions),
            "grading_status": context.get("grading_status"),
            "questions": questions,
        }
