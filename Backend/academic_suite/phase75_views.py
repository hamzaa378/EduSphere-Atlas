from django.http import HttpResponse
from rest_framework.parsers import MultiPartParser,FormParser
from .phase43_views import AdminBase
from .phase45_views import ResearchBase
from .phase75_repository import OracleFinal,enabled,require_enabled
from . import phase75_workflows as w
from academics.registration_views import reply
from core.exceptions import ValidationError
class Capability(ResearchBase):
    def get(self,request):return reply({'enabled':enabled()})
class Snapshots(AdminBase):
    def get(self,request,program_id,semester_id):
        require_enabled();return reply(w.snapshot_history(request.user,program_id,semester_id,OracleFinal()))
    def post(self,request,program_id,semester_id):
        require_enabled();return reply(w.capture(request.user,program_id,semester_id,request.data,OracleFinal()))
class Snapshot(AdminBase):
    def get(self,request,program_id,semester_id,revision):
        require_enabled();return reply(w.read_snapshot(request.user,program_id,semester_id,revision,OracleFinal()))
class AttendanceCase(AdminBase):
    def get(self,request,enrollment_id):
        require_enabled();return reply(w.case_history(request.user,enrollment_id,OracleFinal()))
    def post(self,request,enrollment_id):
        require_enabled();return reply(w.change_case(request.user,enrollment_id,request.data,OracleFinal()))
class Attachment(ResearchBase):
    parser_classes=[MultiPartParser,FormParser]
    def get(self,request,student_id,semester_id,number,version):
        require_enabled();return reply(w.attachment_meta(request.user,student_id,semester_id,number,version,OracleFinal()))
    def post(self,request,student_id,semester_id,number,version):
        require_enabled()
        from academics.registration_eligibility import require_role
        require_role(request.user,'STUDENT')
        if set(request.data)!= {'file','expected_revision','confirm'} or request.data.get('confirm')!='true':raise ValidationError('Exact attachment fields and confirmation required.')
        if any(len(request.data.getlist(k))!=1 for k in request.data):raise ValidationError('Duplicate attachment fields.')
        f=request.FILES.get('file');raw=request.data.get('expected_revision','')
        if not f or not isinstance(raw,str) or not raw.isascii() or not raw.isdecimal() or len(raw)>10 or f.size>w.MAX_PDF:raise ValidationError('Invalid file or revision.')
        body=f.read(w.MAX_PDF+1)
        return reply(w.upload_attachment(request.user,student_id,semester_id,number,version,int(raw),body,OracleFinal()))
class AttachmentDownload(ResearchBase):
    def get(self,request,student_id,semester_id,number,version):
        require_enabled();body=w.download_attachment(request.user,student_id,semester_id,number,version,OracleFinal())
        response=HttpResponse(body,content_type='application/octet-stream')
        response['Content-Disposition']='attachment; filename="research-evidence.pdf"';response['X-Content-Type-Options']='nosniff';response['Cache-Control']='private, no-store';response['Content-Security-Policy']="sandbox; default-src 'none'";return response

class ExtensionRevoke(AdminBase):
    def post(self,request,assignment_id,student_id):
        from .phase75_deadlines import revoke
        from .phase69_repository import OracleExtensions
        require_enabled();return reply(revoke(request.user,assignment_id,student_id,request.data,OracleExtensions()))
