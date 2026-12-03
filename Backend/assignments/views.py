"""
EduSphere LMS

Assignment API Views

Commit 6
"""


from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from django.http import HttpResponse
from accounts.authentication import LMSJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from urllib.parse import quote


from accounts.permissions import (
    IsStudent,
    IsInstructor,
    IsInstructorOrAdmin,
)


from .services import AssignmentService
from core.exceptions import ValidationError
from collections.abc import Mapping
from core.judge_throttle import PrincipalJudgeThrottle, PrincipalPreflightThrottle



class AssignmentCreateView(APIView):

    permission_classes = [
        IsInstructor
    ]


    def post(
        self,
        request
    ):

        result = AssignmentService.create_assignment(

            user_id=request.user.user_id,

            instructor_id=request.user.instructor_id,

            user_role=request.user.role,

            component_id=request.data.get(
                "component_id"
            ),

            title=request.data.get(
                "assignment_title"
            ),

            description=request.data.get(
                "assignment_description"
            ),

            due_date=request.data.get(
                "due_date"
            ),

            allow_resubmission=request.data.get(
                "allow_resubmission", "N"
            ),
            offering_id=request.data.get("offering_id"),
            practice_max_marks=request.data.get("practice_max_marks"),
            submission_mode=request.data.get("submission_mode", "ANY"),
            coding_config=request.data.get("coding_config"),
            web_project_mode=request.data.get("web_project_mode", "N"),
        )


        return Response(
            result,
            status=status.HTTP_201_CREATED
        )



class AssignmentListView(APIView):

    permission_classes = [
        IsStudent |
        IsInstructor |
        IsInstructorOrAdmin
    ]


    def get(
        self,
        request
    ):

        component_id = request.query_params.get(
            "component_id"
        )


        result = AssignmentService.list_assignments(
            component_id,
            request.user.role,
            student_id=request.user.student_id,
            instructor_id=request.user.instructor_id,
            offering_id=request.query_params.get("offering_id"),
        )


        return Response(
            result
        )



class AssignmentSubmissionView(APIView):

    permission_classes = [IsStudent]
    parser_classes = [JSONParser, MultiPartParser, FormParser]


    def post(
        self,
        request,
        assignment_id
    ):

        if not isinstance(request.data, Mapping):
            raise ValidationError('Expected an object request body.')
        if hasattr(request.data,'getlist') and any(len(request.data.getlist(k))!=1 for k in request.data):
            raise ValidationError('Duplicate submission fields.')
        if set(request.FILES)-{'file'}:
            raise ValidationError('Only one submission attachment is permitted.')
        result = AssignmentService.submit_assignment(

            user_id=request.user.user_id,

            student_id=request.user.student_id,

            user_role=request.user.role,

            assignment_id=assignment_id,

            submission_kind=request.data.get("submission_kind"),
            submission_text=request.data.get("submission_text"),
            source_language=request.data.get("source_language"),
            uploaded_file=request.FILES.get("file"),
            idempotency_key=request.data.get("idempotency_key"),

        )


        return Response(
            result,
            status=status.HTTP_201_CREATED
        )



class StudentSubmissionListView(APIView):

    permission_classes = [
        IsStudent
    ]


    def get(
        self,
        request,
        assignment_id
    ):

        result = AssignmentService.student_submissions(

            assignment_id,

            request.user.student_id

        )


        return Response(
            result
        )

class InstructorSubmissionListView(APIView):

    permission_classes = [
        IsInstructor
    ]

    def get(
        self,
        request,
        assignment_id
    ):

        result = AssignmentService.instructor_submissions(
            assignment_id, request.user.instructor_id
        )

        response = Response(result)
        response['Cache-Control'] = 'private, no-store'
        return response

class AssignmentSubmissionFeedbackView(APIView):
    permission_classes = [IsInstructor]

    def patch(self, request, assignment_id, submission_id):
        if not isinstance(request.data, Mapping):
            raise ValidationError('Expected an object request body.')
        result = AssignmentService.give_feedback(
            instructor_id=request.user.instructor_id,
            assignment_id=assignment_id,
            submission_id=submission_id,
            feedback=request.data.get('feedback'),
            practice_marks=request.data.get('practice_marks'),
            set_practice_marks='practice_marks' in request.data,
            expected_revision=request.data.get('expected_revision'),
        )
        return Response(result)


class AssignmentSubmissionContentView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor]

    def get(self, request, assignment_id, submission_id):
        item = AssignmentService.submission_content(
            user_role=request.user.role, student_id=request.user.student_id,
            instructor_id=request.user.instructor_id,
            assignment_id=assignment_id, submission_id=submission_id)
        if item['submission_kind'] == 'FILE':
            raw = item['submission_file']
            data = raw if isinstance(raw, bytes) else bytes(raw)
            response = HttpResponse(data, content_type='application/octet-stream')
            name = str(item['submission_file_name'] or 'submission.bin')
            response['Content-Disposition'] = f"attachment; filename*=UTF-8''{quote(name, safe='')}"
            response['X-Content-Type-Options'] = 'nosniff'
            response['Content-Security-Policy'] = "sandbox; default-src 'none'"
        else:
            response = Response({
                'submission_id': item['submission_id'],
                'submission_kind': item['submission_kind'],
                'submission_text': item['submission_text'],
                'source_language': item['source_language'],
            })
        response['Cache-Control'] = 'private, no-store'
        return response


class AssignmentCodingConfigView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def get(self, request, assignment_id):
        response = Response(AssignmentService.coding_configuration(
            request.user.instructor_id, assignment_id))
        response['Cache-Control'] = 'private, no-store'
        return response

    def put(self, request, assignment_id):
        AssignmentService.coding_configuration(request.user.instructor_id,
            assignment_id, request.data, update=True)
        return Response({'message': 'Coding tests saved.'})


class AssignmentReferencePreflightView(APIView):
    throttle_classes = [PrincipalPreflightThrottle]
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]
    parser_classes = [JSONParser]

    def post(self, request, assignment_id):
        result = AssignmentService.preflight_reference_solution(
            instructor_id=request.user.instructor_id,
            assignment_id=assignment_id,
            language=request.data.get('language'),
            code=request.data.get('code'),
        )
        response = Response(result)
        response['Cache-Control'] = 'private, no-store'
        return response


class AssignmentPublicSamplesView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor]

    def get(self, request, assignment_id):
        result = AssignmentService.public_coding_samples(
            user_role=request.user.role,
            student_id=request.user.student_id,
            instructor_id=request.user.instructor_id,
            assignment_id=assignment_id)
        response = Response(result)
        response['Cache-Control'] = 'private, no-store'
        return response


class AssignmentCustomRunView(APIView):
    throttle_classes = [PrincipalJudgeThrottle]
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor]

    def post(self, request, assignment_id):
        result = AssignmentService.run_assignment_code(
            user_role=request.user.role, student_id=request.user.student_id,
            instructor_id=request.user.instructor_id, assignment_id=assignment_id,
            language=request.data.get('language'), code=request.data.get('code'),
            custom_input=request.data.get('input', ''),
            debug=request.data.get('debug') is True,
            breakpoints=request.data.get('breakpoints'))
        response = Response(result)
        response['Cache-Control'] = 'private, no-store'
        return response


class AssignmentInsightsView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def get(self, request, offering_id):
        return Response(AssignmentService.offering_insights(
            request.user.instructor_id, offering_id))


class AssignmentLanguagesView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor]

    def get(self, request, assignment_id):
        response = Response(AssignmentService.enabled_languages(
            request.user.role, request.user.student_id,
            request.user.instructor_id, assignment_id))
        response['Cache-Control'] = 'private, no-store'
        return response


# Phase 2 instructor workflows. Never expose submission collections to students.
from .workflows import AssignmentWorkflow

class AssignmentRubricView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor]

    def get(self, request, assignment_id):
        result = AssignmentWorkflow.rubric(
            assignment_id, request.user.role, request.user.student_id,
            request.user.instructor_id)
        response = Response(result)
        response['Cache-Control'] = 'private, no-store'
        return response

    def put(self, request, assignment_id):
        if request.user.role != 'INSTRUCTOR':
            from core.exceptions import PermissionDeniedError
            raise PermissionDeniedError('Instructor required.')
        return Response(AssignmentWorkflow.save_rubric(
            assignment_id, request.user.instructor_id, request.data))


class AssignmentRubricGradeView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def patch(self, request, assignment_id, submission_id):
        if not isinstance(request.data, Mapping):
            raise ValidationError('Expected an object request body.')
        return Response(AssignmentWorkflow.grade(
            assignment_id, submission_id, request.user.instructor_id,
            request.data.get('scores'), request.data.get('feedback', ''),
            request.data.get('expected_revision')))


class AssignmentBulkFeedbackView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def post(self, request, assignment_id):
        if not isinstance(request.data, Mapping):
            raise ValidationError('Expected an object request body.')
        return Response(AssignmentWorkflow.bulk_feedback(
            assignment_id, request.user.instructor_id, request.data.get('rows')))


class AssignmentReviewCSVView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def get(self, request, assignment_id):
        csv_body = AssignmentWorkflow.review_csv(assignment_id, request.user.instructor_id)
        response = HttpResponse(csv_body, content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="assignment-{int(assignment_id)}-review.csv"'
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class AssignmentImportCSVView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def post(self, request, assignment_id):
        if not isinstance(request.data, Mapping):
            raise ValidationError('Expected an object request body.')
        return Response(AssignmentWorkflow.import_csv(
            assignment_id, request.user.instructor_id, request.data.get('csv_text')))


class AssignmentVersionComparisonView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor]

    def get(self, request, assignment_id, first, second):
        from . import repository
        from .phase52_compare import compare_versions
        result = compare_versions(repository, request.user.role, request.user.student_id,
                                  request.user.instructor_id, assignment_id, first, second)
        response = Response(result)
        response['Cache-Control'] = 'private, no-store'
        return response


class AssignmentReusePreviewView(APIView):
    permission_classes=[IsInstructor]
    def get(self,request,assignment_id):
        from .rc2d_reuse import preview,rubric_preview
        target=request.query_params.get('rubric_target_id')
        result=rubric_preview(request.user,assignment_id,target) if target is not None else preview(request.user,assignment_id,request.query_params.get('target_offering_id'))
        response=Response(result)
        response['Cache-Control']='private, no-store'
        return response
