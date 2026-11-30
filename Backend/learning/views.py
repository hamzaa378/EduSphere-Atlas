"""Authenticated endpoints for additive Phase 18 learning experience."""
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsStudent, IsInstructor, IsAdmin
from core.responses import success_response
from . import services as svc
from . import blueprints


class PrivateLearningView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store, max-age=0'
        return response


class CoursePathView(PrivateLearningView):
    def get(self, request, offering_id):
        return success_response(data=svc.path(request.user, offering_id))


class DeliveryReadinessView(PrivateLearningView):
    permission_classes = [IsInstructor | IsAdmin]
    def get(self, request, offering_id):
        return success_response(data=svc.delivery_readiness(request.user, offering_id))


class LearningPathCopyView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def post(self, request, offering_id):
        return success_response(data=svc.copy_learning_path(request.user,offering_id,request.data))


class LearningBlueprintImportView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def post(self, request, offering_id):
        return success_response(data=blueprints.import_blueprint(request.user,offering_id,request.data))


class ModulesView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def post(self, request, offering_id):
        return success_response(data=svc.create_module(request.user,offering_id,request.data),status_code=201)


class ModuleCloneView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def post(self, request, module_id):
        return success_response(data=svc.clone_module(request.user,module_id),status_code=201)


class LessonOrderView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def put(self, request, module_id):
        return success_response(data=svc.reorder_lessons(request.user,module_id,
                                                       request.data.get('lesson_ids')))


class BulkLessonCreateView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def post(self, request, module_id):
        return success_response(data=svc.bulk_create_lessons(request.user,module_id,request.data))


class ModuleDetailView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def patch(self, request, module_id):
        return success_response(data=svc.update_module(request.user,module_id,request.data))


class LessonCreateView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def post(self, request, module_id):
        return success_response(data=svc.create_lesson(request.user,module_id,request.data),status_code=201)


class LessonDetailView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def patch(self, request, lesson_id):
        return success_response(data=svc.update_lesson(request.user,lesson_id,request.data))


class LessonCompletionView(PrivateLearningView):
    permission_classes = [IsStudent]
    def put(self, request, lesson_id):
        return success_response(data=svc.set_completed(request.user,lesson_id,request.data.get('completed')))


class StudyGoalView(PrivateLearningView):
    permission_classes = [IsStudent]
    def get(self, request, offering_id):
        return success_response(data=svc.goal(request.user,offering_id))
    def put(self, request, offering_id):
        return success_response(data=svc.set_goal(request.user,offering_id,request.data.get('weekly_minutes')))


class NotificationInboxView(PrivateLearningView):
    def get(self, request):
        raw_only=request.query_params.get('unread_only','0')
        if raw_only not in ('0','1'):
            raise svc.ValidationError('unread_only must be 0 or 1.')
        before=request.query_params.get('before_id')
        return success_response(data=svc.notifications(request.user,unread_only=raw_only=='1',
          before_id=before if before not in (None,'') else None,
          limit=request.query_params.get('limit','30'),
          search=request.query_params.get('search',''),kind=request.query_params.get('kind','ALL')))


class NotificationReadView(PrivateLearningView):
    def patch(self, request, notification_id):
        return success_response(data=svc.read_notification(request.user,notification_id))


class NotificationReadAllView(PrivateLearningView):
    def post(self, request):
        return success_response(data=svc.read_all_notifications(request.user))


class CopyLessonView(PrivateLearningView):
    permission_classes = [IsInstructor]
    def post(self, request, lesson_id):
        return success_response(data=svc.copy_lesson(request.user, lesson_id,
                                                     request.data.get('target_module_id')), status_code=201)


class LearningDashboardView(PrivateLearningView):
    permission_classes = [IsStudent]
    def get(self, request):
        return success_response(data=svc.dashboard(request.user))


class LearningProgressReportView(PrivateLearningView):
    permission_classes = [IsInstructor | IsAdmin]
    def get(self, request, offering_id):
        return success_response(data=svc.progress_report(request.user,offering_id))

class NotificationPreferenceView(PrivateLearningView):
    def get(self,request):
        from .delivery import get_preference
        return success_response(data=get_preference(request.user))
    def put(self,request):
        from .delivery import save_preference
        return success_response(data=save_preference(request.user,
          request.data.get('email_enabled')))
