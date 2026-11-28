from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsStudent, IsAdmin
from .registration_eligibility import preview
from .registration_repository import OracleEligibility, configured_policy


def queue_aware(result):
    from .registration_extension_repository import queue_blocks_direct
    if queue_blocks_direct(result["offering_id"]):
        result["blockers"].append("WAITLIST_PRIORITY");result["eligible_preview"]=False
    return result

def reply(data):
    response=Response({'success':True,'data':data})
    response['Cache-Control']='no-store, private'
    return response


class StudentEligibilityView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent]
    def get(self,request,offering_id):
        return reply(queue_aware(preview(request.user,offering_id,OracleEligibility(),lambda t:configured_policy(t,request.user.student_id))))


class AdminEligibilityView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    def get(self,request,offering_id,student_id):
        return reply(queue_aware(preview(request.user,offering_id,OracleEligibility(),lambda t:configured_policy(t,student_id),admin_student_id=student_id)))
