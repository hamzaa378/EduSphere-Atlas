from django.http import HttpResponse
from rest_framework.views import APIView
from accounts.permissions import IsAcademicPrincipal
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin,IsInstructor
from academics.registration_views import reply
from academics.registration_eligibility import ident,require_role
from core.exceptions import NotFoundError,ValidationError
from exams.repository import get_exam,instructor_owns_offering
from . import phase43_policy as p,phase43_repository as r

class AdminBase(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
class StaffBase(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin | IsInstructor]
class ExamConflicts(AdminBase):
    def get(self,request,semester_id):
        require_role(request.user,'ADMIN');term=ident(semester_id)
        findings=p.exam_findings(r.exam_pairs(term))
        return reply({'semester_id':term,'findings':findings,'read_only':True,'scope':'SAME_SEMESTER_SCHEDULED_EXAMS'})
class RegistrarExport(AdminBase):
    def get(self,request,semester_id):
        require_role(request.user,'ADMIN');term=ident(semester_id);offering=request.query_params.get('offering_id')
        if offering is not None:
            if not offering.isascii() or not offering.isdecimal() or len(offering)>10:raise ValidationError('Invalid offering.')
            offering=ident(int(offering))
        response=HttpResponse(p.registrar_csv(r.published_grades(term,offering)),content_type='text/csv; charset=utf-8')
        response['Content-Disposition']=f'attachment; filename="published-grades-term-{term}.csv"';response['Cache-Control']='no-store, private'
        return response
class ClosureReadiness(AdminBase):
    def get(self,request,semester_id):
        require_role(request.user,'ADMIN');term=ident(semester_id)
        return reply({'semester_id':term,**p.closure_report(r.closure_rows(term))})
class AccommodationPreview(StaffBase):
    def post(self,request,exam_id):
        if not isinstance(request.data,dict) or set(request.data)!={'extra_minutes'}:raise ValidationError('Provide extra_minutes only.')
        row=get_exam(ident(exam_id))
        if not row:raise NotFoundError('Exam not found.')
        p.staff(request.user,int(row['offering_id']),instructor_owns_offering)
        return reply(p.accommodation_preview(row,request.data['extra_minutes']))
class LatePenaltyPreview(StaffBase):
    def post(self,request,assignment_id,submission_id):
        row=r.submission_context(ident(assignment_id),ident(submission_id))
        if not row:raise NotFoundError('Submission not found.')
        p.staff(request.user,int(row['offering_id']),instructor_owns_offering)
        return reply(p.late_preview(row,request.data))
class DeadlineExtension(StaffBase):
    def get(self,request,assignment_id):
        row=r.OracleDeadline().row(ident(assignment_id))
        if not row:raise NotFoundError('Assignment not found.')
        p.staff(request.user,int(row['offering_id']),instructor_owns_offering)
        return reply({k:row[k] for k in ('assignment_id','due_local','term_end','offering_status','now_local')})
    def post(self,request,assignment_id):
        return reply(p.extend_deadline(request.user,assignment_id,request.data,r.OracleDeadline(),instructor_owns_offering))

class LegacyWaitlistReview(AdminBase):
    def get(self,request,semester_id):
        require_role(request.user,'ADMIN');term=ident(semester_id)
        return reply({'semester_id':term,**p.legacy_waitlist_report(r.legacy_waitlist_rows(term))})

class GradeModeration(StaffBase):
    def get(self,request,offering_id):
        oid=ident(offering_id);p.staff(request.user,oid,instructor_owns_offering)
        return reply({'offering_id':oid,**p.moderation_report(r.moderation_rows(oid))})

class AttainmentPreview(StaffBase):
    def post(self,request,offering_id):
        from .attainment import attainment
        return reply(attainment(request.user,offering_id,request.data,instructor_owns_offering,r.attainment_rows))

class UniversityCapabilities(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAcademicPrincipal]
    def get(self,request):
        from academics.registration_extension_repository import enabled
        from .phase45_repository import enabled as academic_enabled
        from .phase47_repository import enabled as holds_enabled
        return reply({'registration_holds_enabled':holds_enabled(),'academic_extension_enabled':academic_enabled(),'registration_extension_enabled':enabled(),'note':'Runtime flag only; not proof of schema verification.'})

class AssessmentGovernance(StaffBase):
    def get(self,request,offering_id):
        from .phase62_governance import governance
        from .phase62_repository import linkage_rows
        return reply(governance(request.user,offering_id,instructor_owns_offering,linkage_rows))
