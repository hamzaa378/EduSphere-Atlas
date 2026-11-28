"""
EduSphere LMS

Course Material Service Layer

Commit 7

Handles:
- Material creation
- Material listing
"""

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


from .repository import (
    create_material,
    get_materials,
    get_material,
)


from academics.repository import (
    get_offering,
)

from assignments.repository import (
    instructor_owns_offering,
)
from announcements.repository import student_has_offering

class MaterialService:


    @staticmethod
    def create_material(
        user_id,
        instructor_id,
        user_role,
        offering_id,
        title,
        material_type,
        material_url,
    ):


        # -------------------------
        # Validation
        # -------------------------

        validate_required(
            offering_id,
            "offering_id"
        )

        validate_positive_integer(
            offering_id,
            "offering_id"
        )


        validate_required(
            title,
            "material_title"
        )


        validate_required(
            material_type,
            "material_type"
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
        # Offering Verification
        # -------------------------

        offering = get_offering(
            offering_id
        )


        if not offering:

            raise NotFoundError(
                "Offering not found."
            )


        # -------------------------
        # Instructor Ownership
        # -------------------------

        if not instructor_owns_offering(
            instructor_id,
            offering_id,
        ):

            raise PermissionDeniedError(
                "Instructor does not own this offering."
            )


        # -------------------------
        # Create Material
        # -------------------------
        material_url = validate_hosted_url(material_url, 'material_url', required=False)

        create_material(
            offering_id,
            user_id,
            title,
            material_type,
            material_url,
        )


        # -------------------------
        # Audit
        # -------------------------

        log_activity(
            user_id=user_id,

            activity_type=(
                ActivityTypes.MATERIAL_CREATED
            ),

            activity_description=(
                f"Material created: {title}"
            ),
        )


        return {
            "message":
                "Material created successfully"
        }



    @staticmethod
    def _authorize_read(user_role, student_id, instructor_id, offering_id):
        require_role(user_role, [Roles.STUDENT, Roles.INSTRUCTOR, Roles.ADMIN])
        if user_role == Roles.ADMIN:
            return
        if user_role == Roles.INSTRUCTOR:
            if not instructor_id or not instructor_owns_offering(instructor_id, offering_id):
                raise PermissionDeniedError('Instructor is not assigned to this offering.')
            return
        if not student_id or not student_has_offering(student_id, offering_id):
            raise PermissionDeniedError('Student is not enrolled in this offering.')

    @staticmethod
    def list_materials(offering_id, user_role, student_id=None, instructor_id=None):
        validate_positive_integer(offering_id, 'offering_id')
        MaterialService._authorize_read(user_role, student_id, instructor_id, int(offering_id))
        return get_materials(offering_id)

    @staticmethod
    def get_material(material_id, user_role, student_id=None, instructor_id=None):
        validate_positive_integer(material_id, 'material_id')
        material = get_material(material_id)
        if not material:
            raise NotFoundError('Material not found.')
        MaterialService._authorize_read(user_role, student_id, instructor_id, int(material['offering_id']))
        return material
