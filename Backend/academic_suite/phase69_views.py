from .phase43_views import AdminBase
from .phase45_views import ResearchBase
from .phase68_extensions import state,grant
from .phase69_policy import admin_policy,report
from .phase69_repository import OracleExtensions,OraclePolicies,enabled,require_enabled
from .phase47_repository import OracleStudentServices
from .phase47_services import academic_record
from academics.registration_views import reply

class Capability(ResearchBase):
    def get(self,request):return reply({'enabled':enabled()})
class Extension(AdminBase):
    def get(self,request,assignment_id,student_id):
        require_enabled();return reply(state(request.user,assignment_id,student_id,OracleExtensions())[0])
    def post(self,request,assignment_id,student_id):
        require_enabled();return reply(grant(request.user,assignment_id,student_id,request.data,OracleExtensions()))
class Policy(AdminBase):
    def get(self,request,program_id):
        require_enabled();return reply(admin_policy(request.user,program_id,OraclePolicies()))
    def put(self,request,program_id):
        require_enabled();return reply(admin_policy(request.user,program_id,OraclePolicies(),request.data))
def load_record(user,sid):return academic_record(user,OracleStudentServices(),sid)
class MyProgress(ResearchBase):
    def get(self,request):
        require_enabled();return reply(report(request.user,None,OraclePolicies(),load_record))
class StudentProgress(AdminBase):
    def get(self,request,student_id):
        require_enabled();return reply(report(request.user,student_id,OraclePolicies(),load_record))

class ExtensionHistory(AdminBase):
    def get(self,request,assignment_id,student_id):
        from .phase71_history import extension_history
        require_enabled();response=reply(extension_history(request.user,assignment_id,student_id,OracleExtensions()))
        response['Cache-Control']='private, no-store';return response
class PolicyHistory(AdminBase):
    def get(self,request,program_id):
        from .phase71_history import policy_history
        from academics.registration_eligibility import ident
        from core.exceptions import ValidationError
        raw=request.query_params.get('before_revision')
        if raw is not None and (not raw.isascii() or not raw.isdigit() or len(raw)>10):raise ValidationError('Invalid revision cursor.')
        before=ident(int(raw)) if raw is not None else None
        require_enabled();response=reply(policy_history(request.user,program_id,OraclePolicies(),before))
        response['Cache-Control']='private, no-store';return response
