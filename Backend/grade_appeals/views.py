"""Private, role-scoped grade appeal API."""
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin, IsInstructor, IsStudent
from core.responses import success_response
from . import services

class NoStoreAPIView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent | IsInstructor | IsAdmin]
    def finalize_response(self, request, response, *args, **kwargs):
        response=super().finalize_response(request,response,*args,**kwargs)
        response['Cache-Control']='private, no-store, max-age=0'
        return response

class MyAppeals(NoStoreAPIView):
    permission_classes=[IsStudent]
    def get(self,request):
        return success_response(data=services.list_my(request.user))
    def post(self,request):
        return success_response(data=services.create(request.user,
            request.data.get('attempt_id'),request.data.get('reason')),status_code=201)

class StaffQuizAppeals(NoStoreAPIView):
    permission_classes=[IsInstructor | IsAdmin]
    def get(self,request,quiz_id):
        return success_response(data=services.list_staff(request.user,quiz_id))

class AppealDetail(NoStoreAPIView):
    def get(self,request,appeal_id):
        return success_response(data=services.history(request.user,appeal_id))

class AppealDecision(NoStoreAPIView):
    permission_classes=[IsInstructor | IsAdmin]
    def patch(self,request,appeal_id):
        return success_response(data=services.review(request.user,appeal_id,
           request.data.get('status'),request.data.get('note')))

class AppealWithdraw(NoStoreAPIView):
    permission_classes=[IsStudent]
    def post(self,request,appeal_id):
        return success_response(data=services.withdraw(request.user,appeal_id))
