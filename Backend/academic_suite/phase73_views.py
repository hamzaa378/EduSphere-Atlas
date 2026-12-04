from .phase43_views import AdminBase
from .phase73_repository import OracleGrades,enabled,require_enabled
from .phase73_grades import lock_info,change_lock,publication_preview,approve
from academics.registration_views import reply

class Capability(AdminBase):
    def get(self,request):return reply({'enabled':enabled()})
class SemesterLock(AdminBase):
    def get(self,request,semester_id):
        require_enabled();response=reply(lock_info(request.user,semester_id,OracleGrades()));response['Cache-Control']='private, no-store';return response
    def post(self,request,semester_id):
        require_enabled();return reply(change_lock(request.user,semester_id,request.data,OracleGrades()))
class Publication(AdminBase):
    def get(self,request,enrollment_id):
        require_enabled();response=reply(publication_preview(request.user,enrollment_id,OracleGrades()));response['Cache-Control']='private, no-store';return response
    def post(self,request,enrollment_id):
        require_enabled();return reply(approve(request.user,enrollment_id,request.data,OracleGrades()))

from .phase45_views import ResearchBase
from .phase73_cert_repository import OracleCertification
from . import phase73_certification as cert
class CertificationCapability(ResearchBase):
    def get(self,request):return reply({'enabled':enabled()})
class Cohort(AdminBase):
    def get(self,request,program_id):
        require_enabled();return reply(cert.cohort_state(request.user,program_id,request.query_params.get('batch'),OracleCertification()))
    def post(self,request,program_id):
        require_enabled();return reply(cert.bind_cohort(request.user,program_id,request.query_params.get('batch'),request.data,OracleCertification()))
class Certificate(AdminBase):
    def get(self,request,student_id):
        require_enabled();response=reply(cert.cert_state(request.user,student_id,OracleCertification()));response['Cache-Control']='private, no-store';return response
    def post(self,request,student_id):
        require_enabled();return reply(cert.issue(request.user,student_id,request.data,OracleCertification()))
class CertificatePreview(AdminBase):
    def get(self,request,student_id):
        require_enabled();response=reply(cert.preview(request.user,student_id,OracleCertification()));response['Cache-Control']='private, no-store';return response
class CertificateRevoke(AdminBase):
    def post(self,request,student_id):
        require_enabled();return reply(cert.revoke(request.user,student_id,request.data,OracleCertification()))
class MyCertificate(ResearchBase):
    def get(self,request):
        require_enabled();response=reply(cert.cert_state(request.user,None,OracleCertification()));response['Cache-Control']='private, no-store';return response

from .phase73_group_repository import OracleGroups
from . import phase73_groups as groups
class OfficialGroups(ResearchBase):
    def get(self,request,offering_id):
        require_enabled();return reply(groups.group_list(request.user,offering_id,OracleGroups()))
    def post(self,request,offering_id):
        require_enabled();return reply(groups.create_group(request.user,offering_id,request.data,OracleGroups()))
class OfficialGroup(ResearchBase):
    def get(self,request,team_id):
        require_enabled();response=reply(groups.group_detail(request.user,team_id,OracleGroups()));response['Cache-Control']='private, no-store';return response
class OfficialGroupProposal(ResearchBase):
    def post(self,request,team_id):
        require_enabled();return reply(groups.propose(request.user,team_id,request.data,OracleGroups()))
class OfficialGroupConsent(ResearchBase):
    def post(self,request,team_id):
        require_enabled();return reply(groups.consent(request.user,team_id,request.data,OracleGroups()))

from accounts.permissions import IsStudent,IsInstructor
class GroupContributions(ResearchBase):
    permission_classes=[IsStudent | IsInstructor]
    def get_permissions(self):
        if getattr(getattr(self,'request',None),'method',None)=='POST':return [IsStudent()]
        return super().get_permissions()
    def get(self,request,team_id):
        from .rc3b_group_contributions import listing
        response=reply(listing(request.user,team_id));response['Cache-Control']='private, no-store';return response
    def post(self,request,team_id):
        from .rc3b_group_contributions import append
        return reply(append(request.user,team_id,request.data))
