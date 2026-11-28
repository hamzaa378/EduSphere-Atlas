from django.conf import settings
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from academics.registration_views import reply
from .registration_batch import PolicyEnrollmentBatch
from .roster_import import roster
from .registration_demand import report
from .registration_demand_repository import demand_rows


class RosterPreviewView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    def post(self,request):
        return reply(roster(request.user,request.data,PolicyEnrollmentBatch(),settings.SECRET_KEY))


class RosterCommitView(RosterPreviewView):
    def post(self,request):
        return reply(roster(request.user,request.data,PolicyEnrollmentBatch(),settings.SECRET_KEY,commit=True))


class RegistrationDemandView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    def get(self,request,semester_id):
        return reply(report(request.user,semester_id,demand_rows))
