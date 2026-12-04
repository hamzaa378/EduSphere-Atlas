from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsStudent,IsInstructor
from . import rc3e_peer as peer,rc3e_subscriptions as follows

class PrivateView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent | IsInstructor]
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs);response['Cache-Control']='private, no-store, max-age=0';return response

class PracticeReviewsView(PrivateView):
    def get(self,request,offering_id):return Response(peer.listing(request.user,offering_id,request.query_params.get('before')))
    def post(self,request,offering_id):return Response(peer.offer(request.user,offering_id,request.data),status=201)
    def get_permissions(self):return [IsStudent()] if getattr(getattr(self,'request',None),'method',None)=='POST' else super().get_permissions()

class PracticeReviewView(PrivateView):
    def get(self,request,offering_id,review_id):return Response(peer.detail(request.user,offering_id,review_id))
    def post(self,request,offering_id,review_id):return Response(peer.action(request.user,offering_id,review_id,request.data))

class TopicFollowsView(PrivateView):
    def get(self,request,offering_id):return Response(follows.list_follows(request.user,offering_id))

class TopicFollowView(PrivateView):
    def put(self,request,offering_id,post_id):return Response(follows.change(request.user,offering_id,post_id,request.data))
