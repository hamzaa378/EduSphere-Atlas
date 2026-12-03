"""Authenticated Phase 15 course-community endpoints."""
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsStudent, IsInstructor, IsAdmin
from core.responses import success_response
from . import services as svc


class CommunityView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def get(self, request, offering_id):
        return success_response(data={
            **svc.post_overview(request.user, offering_id),
            'study_items': svc.item_list(request.user, offering_id),
            'teams': svc.list_teams(request.user, offering_id),
        })


class TopicPageView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def get(self, request, offering_id):
        return success_response(data=svc.topic_page(request.user, offering_id, request.query_params.get('before')))


class TopicSearchView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def get(self, request, offering_id):
        from core.exceptions import ValidationError
        q = request.query_params
        unanswered = q.get('unanswered','0')
        if unanswered not in ('0','1'):
            raise ValidationError('Invalid unanswered filter.')
        return success_response(data=svc.search_topics(request.user, offering_id,
            query=q.get('q',''), kind=q.get('kind','ALL'), status=q.get('status','ALL'),
            order=q.get('order','newest'), unanswered=unanswered=='1', cursor=q.get('cursor')))


class ThreadPageView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def get(self, request, offering_id, post_id):
        return success_response(data=svc.thread_page(request.user, offering_id, post_id, request.query_params.get('after')))


class PostsView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def post(self, request, offering_id):
        return success_response(data=svc.create_post(request.user, offering_id, request.data),status_code=201)


class PostStatusView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def patch(self, request, post_id):
        return success_response(data=svc.set_topic_status(request.user, post_id, request.data.get('status')))


class StudyItemsView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def post(self, request, offering_id):
        return success_response(data=svc.create_item(request.user, offering_id, request.data),status_code=201)


class StudyItemDetailView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def put(self, request, item_id):
        return success_response(data=svc.update_item(request.user, item_id, request.data))

    def delete(self, request, item_id):
        return success_response(data=svc.delete_item(request.user, item_id))


class TeamsView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def post(self, request, offering_id):
        return success_response(data=svc.create_team(request.user, offering_id, request.data),status_code=201)


class TeamDetailView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def get(self, request, team_id):
        return success_response(data=svc.team_detail(request.user, team_id))


class TeamMemberView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def post(self, request, team_id):
        return success_response(data=svc.add_member(request.user, team_id, request.data.get('student_id')),status_code=201)

    def delete(self, request, team_id, student_id):
        return success_response(data=svc.remove_member(request.user, team_id, student_id))


class TeamRevisionView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def post(self, request, team_id):
        return success_response(data=svc.add_revision(request.user, team_id, request.data.get('project_text')),status_code=201)


class TeamReviewView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def patch(self, request, team_id, revision_id):
        return success_response(data=svc.review_revision(request.user, team_id, revision_id, request.data.get('feedback'), request.data.get('practice_marks')))


class TeamArchiveView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def post(self, request, team_id):
        return success_response(data=svc.archive_team(request.user, team_id))


class TopicReadView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent | IsInstructor | IsAdmin]
    def post(self,request,offering_id,post_id):
        from .rc2d_topics import acknowledge
        return success_response(data=acknowledge(request.user,offering_id,post_id))

class AssignedReviewListView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent | IsInstructor]
    def get(self,request,offering_id):
        from .assigned_reviews import page
        return success_response(data=page(request.user,offering_id,request.query_params.get('before')))

class AssignedReviewCreateView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsInstructor]
    def post(self,request,offering_id):
        from .assigned_reviews import assign
        return success_response(data=assign(request.user,offering_id,request.data),status_code=201)

class AssignedReviewActionView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent | IsInstructor]
    def post(self,request,offering_id,review_id):
        from .assigned_reviews import decide
        return success_response(data=decide(request.user,offering_id,review_id,request.data))
