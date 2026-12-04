"""Private Phase 31 academic API. Permissions are rechecked in services/SQL."""
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsStudent, IsInstructor, IsAdmin
from core.responses import success_response
from . import services

class PrivateAcademicView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent | IsInstructor | IsAdmin]
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs)
        response['Cache-Control']='private, no-store, max-age=0'
        response['Pragma']='no-cache'
        return response

class AssessmentDraftList(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):
        return success_response(data=services.list_drafts(request.user,offering_id))
    def post(self,request,offering_id):
        return success_response(data=services.save_draft(request.user,offering_id,request.data),status_code=201)

class AssessmentDraftDetail(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request,draft_id):
        return success_response(data=services.draft_detail(request.user,draft_id))
    def put(self,request,draft_id):
        return success_response(data=services.update_draft(request.user,draft_id,request.data))

class CourseGradebook(PrivateAcademicView):
    permission_classes=[IsInstructor | IsAdmin]
    def get(self,request,offering_id):
        return success_response(data=services.gradebook(request.user,offering_id,
            request.query_params.get('missing','exclude'),request.query_params.get('enrollment_id')))

class CourseTemplateReuse(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def post(self,request,target_id):
        return success_response(data=services.course_reuse(request.user,
            request.data.get('source_offering_id'),target_id,request.data.get('dry_run',True),
            request.data.get('include_learning',False),
            request.data.get('include_assessment_drafts',False)))

class GradeAmendmentRequest(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def post(self,request,mark_id):
        return success_response(data=services.request_amendment(request.user,mark_id,
            request.data.get('proposed_marks'),request.data.get('reason')),status_code=201)

class GradeAmendmentQueue(PrivateAcademicView):
    permission_classes=[IsAdmin]
    def get(self,request):
        return success_response(data=services.amendment_queue(request.user,
            request.query_params.get('status','PENDING')))

class GradeAmendmentDecision(PrivateAcademicView):
    permission_classes=[IsAdmin]
    def post(self,request,request_id):
        return success_response(data=services.decide_amendment(request.user,request_id,
            request.data.get('decision'),request.data.get('note')))

class InstructorTeachingBlueprint(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):
        from .teaching_blueprint import teaching_blueprint
        return success_response(data=teaching_blueprint(request.user,offering_id))

class InstructorGradingWorkload(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request):
        from .grading_workload import grading_workload
        return success_response(data=grading_workload(
            request.user,request.query_params.get('offering_id')))

class RecoveryOptions(PrivateAcademicView):
    permission_classes=[IsStudent]
    def get(self,request):
        return success_response(data=services.recovery_options(request.user))

class QuizRecoveryReceipt(PrivateAcademicView):
    permission_classes=[IsStudent]
    def get(self,request,attempt_id):
        return success_response(data=services.recovery_receipt(request.user,attempt_id))

class AssignmentRecoveryReceipt(PrivateAcademicView):
    permission_classes=[IsStudent]
    def get(self,request,assignment_id):
        return success_response(data=services.assignment_receipt(request.user,assignment_id))


class CourseReconciliation(PrivateAcademicView):
    permission_classes=[IsInstructor | IsAdmin]
    def get(self,request,offering_id):
        from .reconciliation import reconcile
        return success_response(data=reconcile(request.user,offering_id,request.query_params.get("after")))

class GradeComparison(PrivateAcademicView):
    permission_classes=[IsInstructor | IsAdmin]
    def post(self,request,offering_id):
        from .rc3d_grade_compare import compare
        from exams.repository import instructor_owns_offering
        return success_response(data=compare(request.user,offering_id,request.data,instructor_owns_offering))
