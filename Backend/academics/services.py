"""
EduSphere LMS

Academic Service Layer

Enrollment, grading and frontend-readiness offering services.
"""

from accounts.authorization import require_role
from core.constants import Roles, ActivityTypes
from core.exceptions import (
    OfferingNotFoundError,
    DuplicateEnrollmentError,
    CapacityExceededError,
    BusinessRuleError,
    ValidationError,
    PermissionDeniedError,
    NotFoundError,
)
from core.validators import validate_required, validate_positive_integer
from core.audit import log_activity
from database.connection import oracle_transaction
from database.query import fetch_one
from database.schema import object_name as _t
from decimal import Decimal, InvalidOperation

from .repository import (
    enroll_student,
    drop_enrollment,
    get_offering,
    record_mark,
    publish_grade,
    instructor_owns_offering,
    student_has_offering,
    get_grading_scheme,
    get_assessment_components,
    offering_roster,
    get_enrollment_context,
    get_component_context,
    submission_belongs_to_mark,
)


class EnrollmentService:

    @staticmethod
    def enroll_student(user_id, student_id, offering_id, user_role):
        validate_required(offering_id, "offering_id")
        validate_positive_integer(offering_id, "offering_id")

        require_role(user_role, [Roles.STUDENT])

        if student_id is None:
            raise PermissionDeniedError("Student account required.")
        # Enrollment and audit are one transaction; a failed audit cannot leave a roster entry.
        with oracle_transaction():
            offering = get_offering(offering_id)
            if not offering:
                raise OfferingNotFoundError("Offering not found.")

            try:
                from .registration_repository import enforce_configured
                enforce_configured(int(student_id), int(offering_id))
                result = enroll_student(int(student_id), int(offering_id))
            except Exception as e:
                message = str(e)
                lower = message.lower()

                if "ora-20891" in lower:
                    raise BusinessRuleError("Semester registration window is closed.") from e
                if "already enrolled" in lower:
                    raise DuplicateEnrollmentError(message) from e
                if "capacity" in lower:
                    raise CapacityExceededError(message) from e
                if "not open" in lower:
                    raise BusinessRuleError(message) from e
                raise

            log_activity(
                user_id=user_id,
                activity_type=ActivityTypes.ENROLLMENT_CREATED,
                activity_description=(
                    f"Student {int(student_id)} enrolled in offering {int(offering_id)}"
                ),
            )
            return result


    @staticmethod
    def drop_student(user_id, student_id, offering_id, user_role):
        """Withdraw only the authenticated student's active, unused enrollment."""
        require_role(user_role, [Roles.STUDENT])
        validate_required(offering_id, "offering_id")
        validate_positive_integer(offering_id, "offering_id")
        if student_id is None:
            raise PermissionDeniedError("Student account required.")

        # The status change and its audit entry must commit or roll back together.
        with oracle_transaction():
            result = drop_enrollment(int(student_id), int(offering_id))
            log_activity(
                user_id=user_id,
                activity_type=ActivityTypes.ENROLLMENT_DROPPED,
                activity_description=(
                    f"Student {int(student_id)} dropped offering {int(offering_id)} "
                    f"(enrollment {result['enrollment_id']})"
                ),
            )
        return result


class OfferingService:
    """Read-only offering data required by the frontend."""

    @staticmethod
    def grading(user_role, student_id, instructor_id, offering_id):
        validate_required(offering_id, "offering_id")
        validate_positive_integer(offering_id, "offering_id")
        offering_id = int(offering_id)

        require_role(
            user_role,
            [Roles.STUDENT, Roles.INSTRUCTOR, Roles.ADMIN],
        )

        offering = get_offering(offering_id)
        if not offering:
            raise OfferingNotFoundError("Offering not found.")

        if user_role == Roles.STUDENT:
            if not student_has_offering(student_id, offering_id):
                raise PermissionDeniedError(
                    "Student is not enrolled in this offering."
                )
        elif user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(instructor_id, offering_id):
                raise PermissionDeniedError(
                    "Instructor is not assigned to this offering."
                )

        scheme = get_grading_scheme(offering_id)
        components = get_assessment_components(offering_id) if scheme else []

        return {
            "offering": offering,
            "grading_scheme": scheme,
            "component_count": len(components),
            "components": components,
        }

    @staticmethod
    def instructor_roster(user_role, instructor_id, offering_id):
        validate_required(offering_id, "offering_id")
        validate_positive_integer(offering_id, "offering_id")
        offering_id = int(offering_id)

        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])

        offering = get_offering(offering_id)
        if not offering:
            raise OfferingNotFoundError("Offering not found.")

        if user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(instructor_id, offering_id):
                raise PermissionDeniedError(
                    "Instructor is not assigned to this offering."
                )

        rows = offering_roster(offering_id)
        return {
            "offering": offering,
            "roster_count": len(rows),
            "students": rows,
        }


class GradeService:

    @staticmethod
    def record_mark(
        user_id,
        user_role,
        component_id,
        enrollment_id,
        marks_obtained,
        graded_submission_id=None,
        instructor_id=None,
    ):
        validate_required(component_id, "component_id")
        validate_required(enrollment_id, "enrollment_id")
        validate_required(marks_obtained, "marks_obtained")
        validate_positive_integer(component_id, "component_id")
        validate_positive_integer(enrollment_id, "enrollment_id")

        if isinstance(marks_obtained, bool):
            raise ValidationError("marks_obtained must be a valid number.")
        try:
            marks_number = Decimal(str(marks_obtained))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValidationError("marks_obtained must be numeric.") from exc
        if (not marks_number.is_finite() or marks_number < 0
                or marks_number.as_tuple().exponent < -2):
            raise ValidationError("marks_obtained must be a finite, nonnegative number with at most two decimals.")

        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])

        component_id = int(component_id)
        enrollment_id = int(enrollment_id)

        component = get_component_context(component_id)
        if not component:
            raise NotFoundError("Assessment component not found.")
        # Check the course assignment before looking up an enrollment or a
        # student's submission. An unrelated instructor must not be able to
        # probe another student's grading records through validation errors.
        if user_role == Roles.INSTRUCTOR and not instructor_owns_offering(
            instructor_id, component["offering_id"]
        ):
            raise PermissionDeniedError("Instructor is not assigned to this offering.")

        enrollment = get_enrollment_context(enrollment_id)
        if not enrollment:
            raise NotFoundError("Enrollment not found.")

        if int(component["offering_id"]) != int(enrollment["offering_id"]):
            raise ValidationError(
                "Assessment component and enrollment belong to different offerings."
            )
        try:
            maximum = Decimal(str(component['max_marks']))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValidationError('Assessment maximum is not configured correctly.') from exc
        if not maximum.is_finite() or maximum <= 0 or marks_number > maximum:
            raise ValidationError('Mark exceeds the assessment maximum or is invalid.')
        if graded_submission_id not in (None, ''):
            validate_positive_integer(graded_submission_id, 'graded_submission_id')
            if str(component.get('component_type', '')).upper() != 'ASSIGNMENT':
                raise ValidationError('Only assignment components can reference a submission.')
            if not submission_belongs_to_mark(
                int(graded_submission_id), int(component_id), int(enrollment['student_id'])
            ):
                raise ValidationError('Submission must belong to the same student and assignment component.')

        if enrollment['enrollment_status'] not in ('ENROLLED','COMPLETED'):
            raise BusinessRuleError('Enrollment is not eligible for official marks.')
        # A quiz component's STUDENT_MARK is derived from its highest graded
        # attempt; independent manual writes here would corrupt that policy.
        # Instructors should use the quiz grading/review endpoint instead.
        if str(component.get("component_type", "")).upper() == "QUIZ":
            raise BusinessRuleError(
                "Quiz marks are synchronized from quiz attempts. Review the quiz grading instead."
            )

        # Phase 31: normal mark entry is insert-only. Existing marks require
        # an independently approved EDU31_GRADE_AMENDMENT. The graded quiz
        # pipeline remains separate and is not routed through this endpoint.
        with oracle_transaction():
            # Serialize first-entry writers on the enrollment row.
            if not fetch_one(f"SELECT ENROLLMENT_ID FROM {_t('ENROLLMENT')} "
                      "WHERE ENROLLMENT_ID=? FOR UPDATE", (enrollment_id,)):
                raise NotFoundError("Enrollment not found.")
            locked_component=get_component_context(component_id)
            locked_enrollment=get_enrollment_context(enrollment_id)
            if locked_component!=component or locked_enrollment!=enrollment:
                raise BusinessRuleError("Assessment or enrollment changed. Reload.")
            if user_role==Roles.INSTRUCTOR and not instructor_owns_offering(instructor_id,component["offering_id"]):
                raise PermissionDeniedError("Instructor is not assigned to this offering.")
            if graded_submission_id not in (None,'') and not submission_belongs_to_mark(int(graded_submission_id),component_id,int(enrollment['student_id'])):
                raise ValidationError("Submission is no longer eligible for this mark.")
            existing = fetch_one(f"SELECT MARK_ID FROM {_t('STUDENT_MARK')} "
                                 "WHERE COMPONENT_ID=? AND ENROLLMENT_ID=?",
                                 (component_id, enrollment_id))
            if existing:
                raise BusinessRuleError(
                    "This component already has a recorded mark. Request an approved grade correction."
                )
            result = record_mark(
                component_id,
                enrollment_id,
                marks_number,
                int(user_id),
                graded_submission_id,
            )

            if get_component_context(component_id)!=component or get_enrollment_context(enrollment_id)!=enrollment:
                raise BusinessRuleError("Assessment or enrollment changed during mark recording.")
            log_activity(
                user_id=user_id,
                activity_type=ActivityTypes.MARK_RECORDED,
                activity_description=(
                    f"Mark recorded for component {component_id} and enrollment {enrollment_id}; marks={marks_number}; submission={graded_submission_id}"
                ),
            )
        return result

    @staticmethod
    def publish_grade(
        user_id,
        user_role,
        enrollment_id,
        instructor_id=None,
    ):
        validate_required(enrollment_id, "enrollment_id")
        validate_positive_integer(enrollment_id, "enrollment_id")
        require_role(user_role, [Roles.INSTRUCTOR, Roles.ADMIN])

        enrollment_id = int(enrollment_id)
        enrollment = get_enrollment_context(enrollment_id)
        if not enrollment:
            raise NotFoundError("Enrollment not found.")

        if user_role == Roles.INSTRUCTOR:
            if not instructor_owns_offering(
                instructor_id,
                enrollment["offering_id"],
            ):
                raise PermissionDeniedError(
                    "Instructor is not assigned to this offering."
                )

        # Stage34 uses registrar approval; this legacy endpoint must not
        # become a bypass when a deployment flag is accidentally disabled.
        raise BusinessRuleError("Use administrator approval in University Center. Existing grades use the correction workflow.")
