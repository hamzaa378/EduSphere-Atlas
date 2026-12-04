"""
EduSphere LMS

Assignment Service Layer

Commit 6

Handles:
- Assignment creation
- Assignment submission
"""

from datetime import datetime
import json
from decimal import Decimal, InvalidOperation


from accounts.authorization import (
    require_role,
)


from core.constants import (
    Roles,
    ActivityTypes,
)


from core.validators import (
    validate_required,
    validate_positive_integer,
    validate_hosted_url,
)


from core.exceptions import (
    ValidationError,
    PermissionDeniedError,
    NotFoundError,
)


from core.audit import log_activity


from database.connection import oracle_transaction
from .review_revision import review_projection, require_review_revisions, resulting_revisions
from .submission_content import prepare_submission
from .idempotency import validate_key, payload_digest, replay_result
from .web_project import parse_web_project
from quiz.coding_judge import (
    validate_config, parse_config, validate_submission,
    evaluate_code, run_custom_code, CodingConfigurationError, JudgeUnavailable,
)
from core.exceptions import BusinessRuleError

from .repository import (
    get_component,
    create_assignment,
    get_assignments,
    get_assignment,
    get_latest_submission_version,
    create_submission,
    get_student_submissions,
    instructor_owns_offering,
    assignment_exists_for_component,
    get_assignment_submissions,
    student_has_assignment_offering,
    record_submission_feedback,
    lock_assignment_for_submission,
    get_coding_config,
    assignment_has_submissions,
    update_coding_config,
    get_submission_content,
    get_idempotent_submission, insert_idempotent_submission,
    offering_assignment_analytics,
)



class AssignmentService:


    @staticmethod
    def create_assignment(
        user_id,
        instructor_id,
        user_role,
        component_id,
        title,
        description,
        due_date,
        allow_resubmission,
        offering_id=None,
        practice_max_marks=None,
        submission_mode="ANY",
        coding_config=None,
        web_project_mode="N",
    ):


        # -------------------------
        # Validation
        # -------------------------

        if component_id in (None, '', 'null'):
            component_id = None
            validate_required(offering_id, "offering_id")
            validate_positive_integer(offering_id, "offering_id")
        else:
            validate_positive_integer(component_id, "component_id")


        validate_required(
            title,
            "assignment_title"
        )


        validate_required(
            due_date,
            "due_date"
        )


        # -------------------------
        # Authorization
        # -------------------------

        require_role(
            user_role,
            [
                Roles.INSTRUCTOR
            ]
        )


        # -------------------------
        # Component Verification
        # -------------------------

        component = get_component(component_id) if component_id is not None else None
        if component_id is not None and not component:
            raise NotFoundError("Assessment component not found.")
        if component and component["component_type"] != "ASSIGNMENT":
            raise ValidationError("Component type must be ASSIGNMENT.")


        # -------------------------
        # Instructor Ownership
        # -------------------------

        actual_offering_id = int(component["offering_id"]) if component else int(offering_id)
        if offering_id not in (None, '') and int(offering_id) != actual_offering_id:
            raise ValidationError("Offering does not match the assessment component.")


        if not instructor_owns_offering(
            instructor_id,
            actual_offering_id,
        ):

            raise PermissionDeniedError(
                "Instructor does not own this offering."
            )


        # -------------------------
        # Duplicate Assignment Check
        # -------------------------

        if component_id is not None and assignment_exists_for_component(
            component_id
        ):

            raise ValidationError(
                "Assignment already exists for this component."
            )


        # -------------------------
        # Convert Due Date
        # -------------------------

        try:

            due_date = datetime.fromisoformat(
                due_date
            )

        except Exception:

            raise ValidationError(
                "Invalid due_date format. Use YYYY-MM-DDTHH:MM:SS."
            )


        # Practice points are local to this course and are not assessment weights.
        if component_id is None:
            try:
                practice_max_marks = Decimal(str(
                    10 if practice_max_marks in (None, '') else practice_max_marks
                ))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise ValidationError("Practice maximum must be a valid number.") from exc
            if (not practice_max_marks.is_finite() or practice_max_marks <= 0
                    or practice_max_marks > 999999.99
                    or practice_max_marks.as_tuple().exponent < -2):
                raise ValidationError("Practice maximum must be 0.01–999999.99 with at most two decimals.")
        elif practice_max_marks not in (None, ''):
            raise ValidationError("Official graded assignments cannot have practice points.")

        if web_project_mode not in ('Y','N'):
            raise ValidationError('Invalid web project setting.')
        if web_project_mode=='Y' and submission_mode!='ANY':
            raise ValidationError('Web projects use manual rubric grading, not the coding judge.')
        if submission_mode not in ('ANY', 'CODE_ONLY'):
            raise ValidationError('Submission mode must be ANY or CODE_ONLY.')
        normalized_config = None
        if submission_mode == 'CODE_ONLY':
            try:
                normalized_config = json.dumps(validate_config(coding_config), ensure_ascii=False)
            except CodingConfigurationError as exc:
                raise ValidationError(str(exc)) from exc
        elif coding_config not in (None, ''):
            raise ValidationError('Only coding assignments accept coding configuration.')

        # -------------------------
        # Create Assignment
        # -------------------------

        create_assignment(
            component_id,
            title,
            description,
            due_date,
            allow_resubmission,
            offering_id=actual_offering_id if component_id is None else None,
            practice_max_marks=float(practice_max_marks) if component_id is None else None,
            submission_mode=submission_mode,
            coding_config=normalized_config,
            web_project_mode=web_project_mode,
        )


        # -------------------------
        # Audit
        # -------------------------

        log_activity(
            user_id=user_id,

            activity_type=(
                ActivityTypes.ASSIGNMENT_CREATED
            ),

            activity_description=(
                f"Assignment created: {title}"
            ),
        )


        return {
            "message":
                "Assignment created successfully"
        }



    @staticmethod
    def list_assignments(component_id, user_role, student_id=None, instructor_id=None, offering_id=None):
        require_role(user_role, [Roles.STUDENT, Roles.INSTRUCTOR, Roles.ADMIN])
        if offering_id not in (None, ''):
            validate_positive_integer(offering_id, "offering_id")
            actual = int(offering_id)
            component_id = None
        else:
            validate_positive_integer(component_id, "component_id")
            component = get_component(int(component_id))
            if not component:
                raise NotFoundError("Assessment component not found.")
            actual = int(component['offering_id'])
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(int(instructor_id or 0), actual):
            raise PermissionDeniedError("Instructor is not assigned to this offering.")
        if user_role == Roles.STUDENT and not student_has_assignment_offering(int(student_id or 0), actual):
            raise PermissionDeniedError("Student is not enrolled in this offering.")
        rows = get_assignments(component_id=component_id, offering_id=actual if offering_id not in (None,'') else None)
        if user_role == Roles.STUDENT:
            from academic_suite.phase69_repository import student_deadlines
            return student_deadlines(rows, int(student_id))
        return rows

    @staticmethod
    def submit_assignment(user_id, student_id, user_role, assignment_id,
                          submission_kind, submission_text=None,
                          source_language=None, uploaded_file=None, idempotency_key=None):
        validate_positive_integer(assignment_id, 'assignment_id')
        require_role(user_role, [Roles.STUDENT])
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if not student_has_assignment_offering(student_id, assignment['offering_id']):
            raise PermissionDeniedError('Student is not enrolled in this offering.')
        key = validate_key(idempotency_key)
        submission = prepare_submission(submission_kind, submission_text,
                                        source_language, uploaded_file)
        digest = payload_digest(submission) if key else None
        if assignment.get('web_project_mode')=='Y':
            if submission['kind']!='TEXT':
                raise ValidationError('Web project assignment must be submitted through the web editor.')
            parse_web_project(submission['content'])
        if assignment['submission_mode'] == 'CODE_ONLY' and submission['kind'] != 'CODE':
            raise ValidationError('This assignment requires a code submission.')
        if assignment['submission_mode'] != 'CODE_ONLY' and submission['kind'] == 'CODE':
            raise ValidationError('Code submissions require a configured coding assignment.')

        # A known retry can be answered before invoking the expensive coding
        # judge; ownership and validation have already been checked.
        if key:
            prior = get_idempotent_submission(assignment_id, student_id, key)
            if prior:
                return replay_result(prior, digest)

        auto_marks = auto_feedback = judge_status = None
        from quiz.verdict_history import enabled as history_enabled, append_history
        capture_history = history_enabled()
        verdict_details = []
        if submission['kind'] == 'CODE':
            config_row = get_coding_config(assignment_id)
            try:
                config = parse_config(config_row['coding_config'])
                validate_submission({'language': submission['language'],
                                     'code': submission['content']}, config['languages'])
                max_score = (assignment['practice_max_marks'] if assignment['component_id'] is None
                             else get_component(assignment['component_id'])['max_marks'])
                result, _correct, auto_feedback = evaluate_code(
                    config_row['coding_config'],
                    json.dumps({'language': submission['language'], 'code': submission['content']}),
                    max_score,
                    **({"instructor_diagnostics": verdict_details} if capture_history else {}),
                )
                auto_marks = float(result)
                judge_status = 'COMPILE_ERROR' if auto_feedback.startswith('Compilation failed') else 'GRADED'
            except CodingConfigurationError as exc:
                raise ValidationError(str(exc)) from exc
            except JudgeUnavailable as exc:
                # Do not store a failed judge as zero or consume an attempt/version.
                raise BusinessRuleError('Judge is temporarily unavailable. Retry later.') from exc

        with oracle_transaction():
            lock_assignment_for_submission(assignment_id)
            import os
            if os.getenv('EDU73_GRADE_GOVERNANCE_ENABLED','0')=='1':
                from academic_suite.phase73_group_repository import official_member
                if official_member(assignment_id,student_id):
                    raise BusinessRuleError('Use the official group consent workflow for this assignment.')
            # The second check MUST be under the same row lock as version
            # allocation, preventing two concurrent retries creating versions.
            if key:
                prior = get_idempotent_submission(assignment_id, student_id, key)
                if prior:
                    return replay_result(prior, digest)
            if submission['kind']!='CODE':
                current_assignment=get_assignment(assignment_id)
                if not current_assignment or current_assignment['component_id']!=assignment['component_id'] or current_assignment['submission_mode']!=assignment['submission_mode'] or current_assignment.get('web_project_mode')!=assignment.get('web_project_mode') or current_assignment['offering_id']!=assignment['offering_id'] or not student_has_assignment_offering(student_id,current_assignment['offering_id']):
                    raise BusinessRuleError('Assignment access or configuration changed. Reload before submitting.')
                assignment=current_assignment
            if submission['kind']=='CODE':
                # Refuse to persist marks from a changed configuration.
                current_config = get_coding_config(assignment_id)
                if not current_config or current_config['coding_config'] != config_row['coding_config']:
                    raise BusinessRuleError('Coding configuration changed during evaluation. Retry later.')
                current_assignment=get_assignment(assignment_id)
                if not current_assignment or current_assignment['component_id']!=assignment['component_id'] or current_assignment['submission_mode']!='CODE_ONLY' or not student_has_assignment_offering(student_id,current_assignment['offering_id']):
                    raise BusinessRuleError('Assignment access or assessment changed during evaluation. Retry later.')
                current_max=(current_assignment['practice_max_marks'] if current_assignment['component_id'] is None else get_component(current_assignment['component_id'])['max_marks'])
                if Decimal(str(current_max))!=Decimal(str(max_score)):
                    raise BusinessRuleError('Assessment maximum changed during evaluation. Retry later.')
                assignment=current_assignment
            previous_version = get_latest_submission_version(assignment_id, student_id)
            if previous_version > 0 and assignment['allow_resubmission'] == 'N':
                raise PermissionDeniedError('Resubmission is not allowed.')
            version = previous_version + 1
            create_submission(assignment_id, student_id, version, submission,
                              auto_marks=auto_marks, auto_feedback=auto_feedback,
                              judge_status=judge_status,
                              is_practice=assignment['component_id'] is None)
            if key:
                insert_idempotent_submission(assignment_id,student_id,key,digest,version)

            if capture_history and verdict_details:
                append_history(user_id, 'assignment', {'assignment_id':int(assignment_id),'student_id':int(student_id),'version':int(version)}, config_row['coding_config'], verdict_details)
            log_activity(user_id=user_id, activity_type=ActivityTypes.ASSIGNMENT_SUBMITTED,
                         activity_description=f'Assignment {assignment_id} submitted version {version}')
        return {'message': 'Assignment stored in EduSphere successfully',
                'submission_version': version,
                'replayed': False, 'server_acknowledged': True,
                'auto_marks': auto_marks if assignment['component_id'] is None else None,
                'auto_feedback': auto_feedback if assignment['component_id'] is None else None,
                'official_marks_updated': False}

    @staticmethod
    def submission_content(user_role, student_id, instructor_id, assignment_id, submission_id):
        validate_positive_integer(assignment_id, 'assignment_id')
        validate_positive_integer(submission_id, 'submission_id')
        assignment_id, submission_id = int(assignment_id), int(submission_id)
        if user_role not in (Roles.STUDENT, Roles.INSTRUCTOR):
            raise PermissionDeniedError('Role cannot read assignment submissions.')
        identity = student_id if user_role == Roles.STUDENT else instructor_id
        try:
            validate_positive_integer(identity, 'academic identity')
        except ValidationError:
            raise PermissionDeniedError('Academic identity required.') from None
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if user_role == Roles.STUDENT:
            if not student_has_assignment_offering(student_id, assignment['offering_id']):
                raise PermissionDeniedError('Student is not enrolled.')
        elif not instructor_owns_offering(instructor_id, assignment['offering_id']):
            raise PermissionDeniedError('Instructor is not assigned to this offering.')
        # Recheck membership in the same SQL statement that reads private content.
        item = get_submission_content(assignment_id, submission_id,
            student_id=student_id if user_role == Roles.STUDENT else None,
            instructor_id=instructor_id if user_role == Roles.INSTRUCTOR else None)
        if not item:
            raise NotFoundError('Submission not found.')
        if user_role == Roles.STUDENT and int(item['student_id']) != int(student_id):
            raise PermissionDeniedError('Cannot read another student submission.')
        if item.get('submission_id') != submission_id:
            raise NotFoundError('Submission not found.')
        return item

    @staticmethod
    def coding_configuration(instructor_id, assignment_id, new_config=None, update=False):
        validate_positive_integer(assignment_id, 'assignment_id')
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if not instructor_owns_offering(instructor_id, assignment['offering_id']):
            raise PermissionDeniedError('Instructor is not assigned to this offering.')
        if assignment['submission_mode'] != 'CODE_ONLY':
            raise ValidationError('This is not a coding assignment.')
        if update:
            try:
                data = validate_config(new_config)
            except CodingConfigurationError as exc:
                raise ValidationError(str(exc)) from exc
            with oracle_transaction():
                lock_assignment_for_submission(assignment_id)
                current=get_assignment(assignment_id)
                if not current or current['submission_mode']!='CODE_ONLY' or not instructor_owns_offering(instructor_id,current['offering_id']):
                    raise PermissionDeniedError('Coding assignment access changed.')
                if assignment_has_submissions(assignment_id):
                    raise ValidationError('Test cases are locked after the first submission.')
                update_coding_config(assignment_id, json.dumps(data, ensure_ascii=False))
        row = get_coding_config(assignment_id)
        return parse_config(row['coding_config'])

    @staticmethod
    def preflight_reference_solution(instructor_id, assignment_id, language, code):
        """Instructor-only dry run against the *complete* configured test suite.

        Nothing is saved. A passing reference solution is a useful authoring
        check; it is not a substitute for reviewing the problem/test cases.
        """
        validate_positive_integer(assignment_id, 'assignment_id')
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if not instructor_owns_offering(instructor_id, assignment['offering_id']):
            raise PermissionDeniedError('Instructor is not assigned to this offering.')
        if assignment['submission_mode'] != 'CODE_ONLY':
            raise ValidationError('Reference validation requires a coding assignment.')
        row = get_coding_config(assignment_id)
        try:
            config = parse_config(row['coding_config'])
            solution = validate_submission({'language': language, 'code': code}, config['languages'])
            if not solution['code'].strip():
                raise ValidationError('Enter a non-empty reference solution.')
            case_results = []
            marks, all_passed, summary = evaluate_code(
                row['coding_config'], json.dumps(solution), Decimal('100'), instructor_diagnostics=case_results)
        except CodingConfigurationError as exc:
            raise ValidationError(str(exc)) from exc
        except JudgeUnavailable as exc:
            raise BusinessRuleError('Judge unavailable; reference validation did not complete.') from exc
        from quiz.config_readiness import describe
        return {'all_passed': bool(all_passed), 'weighted_percent': float(marks),
                'summary': summary, 'total_cases': len(config['tests']),
                'case_results': case_results, 'diagnostics_available': bool(case_results),
                'configuration_readiness': describe(config),
                'saved': False, 'official_marks_updated': False}

    @staticmethod
    def enabled_languages(user_role, student_id, instructor_id, assignment_id):
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if user_role == Roles.STUDENT:
            if not student_has_assignment_offering(student_id, assignment['offering_id']):
                raise PermissionDeniedError('Student is not enrolled.')
        elif user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(instructor_id, assignment['offering_id']):
                raise PermissionDeniedError('Instructor not assigned to offering.')
        else:
            raise PermissionDeniedError('Role not allowed.')
        if assignment['submission_mode'] != 'CODE_ONLY':
            raise ValidationError('Not a coding assignment.')
        config = parse_config(get_coding_config(assignment_id)['coding_config'])
        return {'languages': config['languages'], **{k:config[k] for k in ('assessment_mode','function_signature') if k in config}}  # Never include tests or expected outputs.

    @staticmethod
    def public_coding_samples(user_role, student_id, instructor_id, assignment_id):
        """Return ONLY instructor-designated public examples for an authorized course member.

        Never disclose hidden tests, hidden-test counts, grading weights, or keys.
        No writes and no code execution occur in this method.
        """
        validate_positive_integer(assignment_id, 'assignment_id')
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if user_role == Roles.STUDENT:
            if not student_has_assignment_offering(student_id, assignment['offering_id']):
                raise PermissionDeniedError('Student is not enrolled.')
        elif user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(instructor_id, assignment['offering_id']):
                raise PermissionDeniedError('Instructor not assigned to offering.')
        else:
            raise PermissionDeniedError('Role not allowed.')
        if assignment['submission_mode'] != 'CODE_ONLY':
            raise ValidationError('Not a coding assignment.')
        row = get_coding_config(assignment_id)
        config = parse_config(row['coding_config'])
        # Build a minimal allowlist. The public response never includes the
        # complete configuration, hidden values or test weights.
        return {'samples': [
            {'input': case['input'], 'expected_output': case['expected_output'],
                 **({'accepted_outputs':case['accepted_outputs']} if case.get('accepted_outputs') else {}),
                 **({k:case[k] for k in ('comparison','absolute_tolerance','relative_tolerance') if k in case})}
            for case in config['tests'] if case['hidden'] is False
        ]}

    @staticmethod
    def run_assignment_code(user_role, student_id, instructor_id, assignment_id,
                            language, code, custom_input, *, debug=False, breakpoints=None):
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if user_role == Roles.STUDENT:
            if not student_has_assignment_offering(student_id, assignment['offering_id']):
                raise PermissionDeniedError('Student is not enrolled.')
        elif user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(instructor_id, assignment['offering_id']):
                raise PermissionDeniedError('Instructor not assigned to offering.')
        else:
            raise PermissionDeniedError('Role not allowed.')
        if assignment['submission_mode'] != 'CODE_ONLY':
            raise ValidationError('This assignment has no coding runner.')
        config = parse_config(get_coding_config(assignment_id)['coding_config'])
        if language not in config['languages']:
            raise ValidationError('Language not enabled for this assignment.')
        try:
            if config.get('assessment_mode') in ('python_function','ruby_function','sqlite_select'):
                from quiz.coding_judge import run_structured_example
                return run_structured_example(config,language,code,custom_input,debug=debug)
            return run_custom_code(language, code, custom_input,
                                   debug=debug, breakpoints=breakpoints)
        except CodingConfigurationError as exc:
            raise ValidationError(str(exc)) from exc
        except JudgeUnavailable as exc:
            raise BusinessRuleError('Judge is temporarily unavailable.') from exc

    @staticmethod
    def offering_insights(instructor_id, offering_id):
        validate_positive_integer(offering_id, 'offering_id')
        if not instructor_owns_offering(instructor_id, offering_id):
            raise PermissionDeniedError('Instructor not assigned to offering.')
        return offering_assignment_analytics(int(offering_id))

    @staticmethod
    def student_submissions(
        assignment_id,
        student_id,
    ):
        validate_positive_integer(assignment_id, 'assignment_id')
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if not student_has_assignment_offering(student_id, assignment['offering_id']):
            raise PermissionDeniedError('Student is not enrolled in this offering.')
        return get_student_submissions(
            assignment_id,
            student_id,
        )
    @staticmethod
    def instructor_submissions(assignment_id, instructor_id):
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError("Assignment not found.")
        if not instructor_owns_offering(instructor_id, assignment['offering_id']):
            raise PermissionDeniedError("Instructor is not assigned to this offering.")
        return [review_projection(row) for row in get_assignment_submissions(assignment_id)]
    @staticmethod
    def give_feedback(instructor_id, assignment_id, submission_id, feedback,
                      practice_marks=None, set_practice_marks=False, expected_revision=None):
        validate_positive_integer(assignment_id, 'assignment_id')
        validate_positive_integer(submission_id, 'submission_id')
        if not isinstance(feedback, str) or len(feedback) > 1000:
            raise ValidationError('Feedback must be text of at most 1000 characters.')
        # Reject unauthorized requests before taking any row lock.
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if not instructor_owns_offering(instructor_id, assignment['offering_id']):
            raise PermissionDeniedError('Instructor is not assigned to this offering.')
        # Serialize with rubric/configuration edits and submission creation.
        # Re-read the assignment and authorization after acquiring the lock.
        with oracle_transaction():
            if not lock_assignment_for_submission(assignment_id):
                raise NotFoundError('Assignment not found.')
            assignment = get_assignment(assignment_id)
            if not assignment:
                raise NotFoundError('Assignment not found.')
            if not instructor_owns_offering(instructor_id, assignment['offering_id']):
                raise PermissionDeniedError('Instructor is not assigned to this offering.')
            normalized_marks = None
            if set_practice_marks and assignment.get('has_rubric') == 'Y':
                raise ValidationError('Use criterion-level rubric grading for this assignment.')
            if set_practice_marks:
                if assignment['component_id'] is not None:
                    raise ValidationError('Only practice assignments accept practice scores.')
                if practice_marks not in ('', None):
                    try:
                        normalized_marks = Decimal(str(practice_marks))
                        maximum = Decimal(str(assignment['practice_max_marks']))
                    except (InvalidOperation, ValueError, TypeError) as exc:
                        raise ValidationError('Practice marks must be a valid number.') from exc
                    if (not normalized_marks.is_finite() or not maximum.is_finite()
                            or normalized_marks < 0 or normalized_marks > maximum
                            or normalized_marks.as_tuple().exponent < -2):
                        raise ValidationError('Practice marks must be between 0 and the practice maximum (two decimals).')
            require_review_revisions(get_assignment_submissions(assignment_id, [int(submission_id)]),
                                     {int(submission_id): expected_revision})
            if record_submission_feedback(
                assignment_id, submission_id, feedback,
                practice_marks=float(normalized_marks) if normalized_marks is not None else None,
                set_marks=set_practice_marks,
            ) != 1:
                raise NotFoundError('Submission not found in this assignment.')
            revisions = resulting_revisions(get_assignment_submissions(assignment_id, [int(submission_id)]), [int(submission_id)])
        return {'message':'Course feedback and practice points saved; official marks unchanged.',
                'review_revision': revisions[str(int(submission_id))]}
