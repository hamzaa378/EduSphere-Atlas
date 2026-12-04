"""Strictly authenticated, read-only Phase 3 API endpoints."""
from accounts.permissions import IsAcademicPrincipal
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsStudent, IsInstructorOrAdmin
from .services import offering_analytics, offering_integrity, schedule, practice_recommendations, offering_learning_trends, offering_topic_mastery, offering_topic_trajectory


class InsightView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsAcademicPrincipal]
    http_method_names = ['get', 'head', 'options']

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store, max-age=0'
        response['Pragma'] = 'no-cache'
        return response


from .phase55_tasks import enrich_student_schedule


class DeadlineScheduleView(InsightView):
    def get(self, request):
        offering = request.query_params.get('offering_id')
        report = schedule(request.user, offering)
        if request.user.role == 'STUDENT' and offering in (None, ''):
            report = enrich_student_schedule(request.user, report)
        return Response(report)


class OfferingAnalyticsView(InsightView):
    permission_classes = [IsInstructorOrAdmin]
    def get(self, request, offering_id):
        return Response(offering_analytics(request.user, offering_id))


class OfferingIntegrityView(InsightView):
    permission_classes = [IsInstructorOrAdmin]
    def get(self, request, offering_id):
        return Response(offering_integrity(request.user, offering_id))


class PracticeRecommendationsView(InsightView):
    permission_classes = [IsStudent]
    def get(self, request):
        return Response(practice_recommendations(request.user, request.query_params.get('offering_id')))


class OfferingLearningTrendsView(InsightView):
    permission_classes = [IsInstructorOrAdmin]
    def get(self, request, offering_id):
        return Response(offering_learning_trends(request.user, offering_id))


class OfferingTopicMasteryView(InsightView):
    def get(self, request, offering_id):
        return Response(offering_topic_mastery(request.user, offering_id))


class OfferingTopicTrajectoryView(InsightView):
    def get(self, request, offering_id):
        return Response(offering_topic_trajectory(request.user, offering_id))


class DeadlineReminderPreferencesView(InsightView):
    permission_classes = [IsStudent]
    http_method_names=['get','patch','head','options']
    def get(self,request):
        from .reminders import preference
        return Response(preference(request.user))
    def patch(self,request):
        from .reminders import set_preference
        return Response(set_preference(request.user,request.data.get('email_opt_in')))


class ResourceLibraryView(InsightView):
    def get(self,request):
        from .phase64_productivity import resource_library
        p=request.query_params
        from .phase67_repository import enabled
        from core.exceptions import ValidationError
        saved=p.get('saved_only','0')
        if saved not in ('0','1'):raise ValidationError('Invalid bookmark filter.')
        return Response(resource_library(request.user,p.get('search',''),p.get('kind','ALL'),p.get('before_id'),bookmarks_enabled=enabled(),saved_only=saved=='1'))


class HistoricalTasksView(InsightView):
    permission_classes = [IsStudent]
    def get(self,request):
        from .phase64_productivity import historical_tasks
        from academic_suite.phase69_repository import enabled
        from academic_suite.phase75_repository import enabled as final_enabled
        p=request.query_params
        return Response(historical_tasks(request.user,p.get('days','90'),p.get('kind','ALL'),p.get('progress','ALL'),p.get('offset','0'),extensions_enabled=enabled(),revocations_enabled=final_enabled()))


class AssessmentReportView(InsightView):
    permission_classes = [IsInstructorOrAdmin]
    def get(self, request, offering_id):
        from .preview5c import assessment_report
        return Response(assessment_report(request.user, offering_id))


class ProgrammingReportView(InsightView):
    permission_classes = [IsInstructorOrAdmin]
    def get(self, request, offering_id):
        from .preview7e import programming_report
        return Response(programming_report(request.user, offering_id))


class PrivatePracticeHistoryView(InsightView):
    permission_classes = [IsStudent]
    def get(self, request, offering_id):
        from .preview7e import private_practice_history
        return Response(private_practice_history(request.user, offering_id))


class PrivateVerdictHistoryView(InsightView):
    permission_classes = [IsInstructorOrAdmin]
    def get(self, request, offering_id):
        from .rc2d_verdicts import report
        from core.exceptions import ValidationError
        summary=request.query_params.get('summary','0')
        if summary not in ('0','1'):raise ValidationError('Invalid summary filter.')
        response=Response(report(request.user,offering_id,request.query_params.get('before'),summary=summary=='1'))
        response['Cache-Control']='private, no-store'
        return response

class StudentActionPlanView(InsightView):
    permission_classes=[IsStudent]
    def get(self,request):
        from .rc3e_student_plan import report
        return Response(report(request.user))
