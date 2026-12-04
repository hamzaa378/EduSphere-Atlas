from rest_framework.views import APIView
from accounts.permissions import IsAcademicPrincipal
from accounts.authentication import LMSJWTAuthentication
from academics.registration_views import reply
from academics.registration_eligibility import ident,require_role
from exams.repository import instructor_owns_offering
from .phase43_views import AdminBase,StaffBase
from .phase43_repository import attainment_rows
from .phase57_research import research_inventory
from . import phase45_policy as p,phase45_repository as r

class ProgramPlan(AdminBase):
    def get(self,request,program_id):
        r.require_enabled();return reply(p.plan(request.user,'program',program_id,r.OracleAcademic(),instructor_owns_offering))
    def put(self,request,program_id):
        r.require_enabled();p.exact(request.data,'expected_revision confirm plan');return reply(p.plan(request.user,'program',program_id,r.OracleAcademic(),instructor_owns_offering,request.data))
class OfferingPlan(StaffBase):
    def get(self,request,offering_id):
        r.require_enabled();return reply(p.plan(request.user,'offering',offering_id,r.OracleAcademic(),instructor_owns_offering))
    def put(self,request,offering_id):
        r.require_enabled();p.exact(request.data,'expected_revision confirm plan program_revision');return reply(p.plan(request.user,'offering',offering_id,r.OracleAcademic(),instructor_owns_offering,request.data))
class SavedAttainment(StaffBase):
    def get(self,request,offering_id):
        r.require_enabled();return reply(p.saved_attainment(request.user,offering_id,r.OracleAcademic(),instructor_owns_offering,attainment_rows))
class ResearchBase(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAcademicPrincipal]
class ResearchProjects(ResearchBase):
    def get(self,request,semester_id):
        r.require_enabled();return reply(research_inventory(r.OracleAcademic().projects(request.user,ident(semester_id)),ident(semester_id)))
class ResearchInventory(ResearchBase):
    def get(self,request):
        r.require_enabled();return reply(research_inventory(r.OracleAcademic().projects(request.user,None),None))
class ResearchCreate(AdminBase):
    def post(self,request):
        r.require_enabled();return reply(p.create_project(request.user,request.data,r.OracleAcademic()))
class ResearchDetail(ResearchBase):
    def get(self,request,student_id,semester_id):
        r.require_enabled();return reply(p.project_detail(request.user,student_id,semester_id,r.OracleAcademic()))
class ResearchReview(StaffBase):
    def post(self,request,student_id,semester_id,number):
        r.require_enabled();return reply(p.milestone_change(request.user,student_id,semester_id,number,request.data,r.OracleAcademic()))
class ResearchComplete(AdminBase):
    def post(self,request,student_id,semester_id):
        r.require_enabled();return reply(p.close_project(request.user,student_id,semester_id,request.data,r.OracleAcademic()))
class IntegrityReview(AdminBase):
    def get(self,request,semester_id):
        require_role(request.user,'ADMIN');findings=r.integrity_counts(ident(semester_id))
        return reply({'semester_id':semester_id,'findings':findings,'review_required':any(findings.values()),'read_only':True})

class ProgramOutcomeReport(AdminBase):
    def post(self,request,program_id,semester_id):
        from .phase63_outcomes import program_report
        from .phase63_repository import program_rows
        r.require_enabled();return reply(program_report(request.user,program_id,semester_id,request.data,program_rows))

class ResearchReassign(AdminBase):
    def post(self,request,student_id,semester_id):
        from .phase63_supervisor import reassign
        r.require_enabled();return reply(reassign(request.user,student_id,semester_id,request.data,r.OracleAcademic()))

class PublishedCourseQuality(StaffBase):
    def get(self,request,offering_id):
        from .rc3d_quality import report
        r.require_enabled()
        response=reply(report(request.user,offering_id,r.OracleAcademic(),instructor_owns_offering))
        response['Cache-Control']='no-store, private'
        return response
