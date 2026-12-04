"""Session-scoped supplemental practice jobs. No academic submissions."""
from rest_framework.response import Response
from accounts.permissions import IsStudent, IsInstructor
from core.judge_throttle import PrincipalJudgeThrottle
from quiz.views import NoStoreQuizAPIView
from quiz import lab_queue as queue


class LabQueueView(NoStoreQuizAPIView):
    permission_classes=[IsStudent | IsInstructor]

    def get_throttles(self):
        return [PrincipalJudgeThrottle()] if self.request.method=='POST' else super().get_throttles()

    def get(self,request):
        active=queue.enabled()
        return Response({'success':True,'data':{'enabled':active,'items':queue.listing(request.user.user_id,request.auth.get('sid'),request.user.role) if active else []}})

    def post(self,request):
        data=queue.submit(request.user.user_id,request.auth.get('sid'),request.user.role,request.data)
        return Response({'success':True,'data':data},status=202)


class LabJobView(NoStoreQuizAPIView):
    permission_classes=[IsStudent | IsInstructor]

    def get(self,request,job_id):
        return Response({'success':True,'data':queue.detail(request.user.user_id,request.auth.get('sid'),request.user.role,str(job_id))})

    def delete(self,request,job_id):
        return Response({'success':True,'data':queue.detail(request.user.user_id,request.auth.get('sid'),request.user.role,str(job_id),cancel=True)})
