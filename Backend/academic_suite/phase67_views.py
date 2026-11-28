from .phase45_views import ResearchBase
from .phase67_repository import OracleEvidence,require_enabled,enabled
from .phase67_evidence import versions,submit,review
from academics.registration_views import reply
class EvidenceCapability(ResearchBase):
    def get(self,request):return reply({'enabled':enabled()})
class Evidence(ResearchBase):
    def get(self,request,student_id,semester_id,number):
        require_enabled();return reply(versions(request.user,student_id,semester_id,number,OracleEvidence()))
    def post(self,request,student_id,semester_id,number):
        require_enabled();return reply(submit(request.user,student_id,semester_id,number,request.data,OracleEvidence()))
class EvidenceReview(ResearchBase):
    def post(self,request,student_id,semester_id,number):
        require_enabled();return reply(review(request.user,student_id,semester_id,number,request.data,OracleEvidence()))

class EvidencePortfolio(ResearchBase):
    def get(self,request,student_id,semester_id):
        from .phase67_evidence import portfolio
        from django.http import JsonResponse
        require_enabled()
        result=portfolio(request.user,student_id,semester_id,OracleEvidence())
        response=JsonResponse(result,json_dumps_params={'ensure_ascii':False})
        response['Cache-Control']='private, no-store, max-age=0'
        response['Content-Disposition']='attachment; filename="research-evidence.json"'
        return response
