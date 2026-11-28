from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from academics.registration_views import reply
from academic_suite.phase45_policy import exact
from .phase65_triage import triage
from .phase65_triage_repository import rows

class SemesterAttendanceTriage(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    def post(self,request,semester_id):
        exact(request.data,'threshold_percent')
        return reply(triage(request.user,semester_id,request.data['threshold_percent'],rows))
