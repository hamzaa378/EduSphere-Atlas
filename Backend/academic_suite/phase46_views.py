from .phase43_views import AdminBase
from academics.registration_views import reply
from .phase46_integrity import report,record_review
from .phase46_repository import OracleDuplicateReview

class DuplicateReview(AdminBase):
    def get(self,request,semester_id):
        return reply(report(request.user,semester_id,OracleDuplicateReview()))
    def post(self,request,semester_id):
        return reply(record_review(request.user,semester_id,request.data,OracleDuplicateReview()))
