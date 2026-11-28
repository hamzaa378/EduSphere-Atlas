from .phase43_views import AdminBase
from .phase45_views import ResearchBase
from academics.registration_views import reply
from . import phase47_services as p, phase47_repository as r

class MyAcademicRecord(ResearchBase):
    def get(self,request):return reply(p.academic_record(request.user,r.OracleStudentServices()))
class AdminAcademicRecord(AdminBase):
    def get(self,request,student_id):return reply(p.academic_record(request.user,r.OracleStudentServices(),student_id))
class MyHold(ResearchBase):
    def get(self,request,semester_id):
        r.require_enabled();return reply(p.hold_status(request.user,semester_id,r.OracleStudentServices()))
class AdminHold(AdminBase):
    def get(self,request,student_id,semester_id):
        r.require_enabled();return reply(p.hold_status(request.user,semester_id,r.OracleStudentServices(),student_id))
    def put(self,request,student_id,semester_id):
        r.require_enabled();return reply(p.change_hold(request.user,student_id,semester_id,request.data,r.OracleStudentServices()))

class MyProgressPreview(ResearchBase):
    def post(self,request):
        from .phase60_progress import policy_preview
        return reply(policy_preview(p.academic_record(request.user,r.OracleStudentServices()),request.data))
class AdminProgressPreview(AdminBase):
    def post(self,request,student_id):
        from .phase60_progress import policy_preview
        return reply(policy_preview(p.academic_record(request.user,r.OracleStudentServices(),student_id),request.data))
