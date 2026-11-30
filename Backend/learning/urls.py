from django.urls import path
from . import views

urlpatterns = [
    path('student/dashboard/',views.LearningDashboardView.as_view()),
    path('notifications/',views.NotificationInboxView.as_view()),
    path('notifications/preferences/',views.NotificationPreferenceView.as_view()),
    path('notifications/read-all/',views.NotificationReadAllView.as_view()),
    path('notifications/<int:notification_id>/read/',views.NotificationReadView.as_view()),
    path('offerings/<int:offering_id>/delivery-readiness/',views.DeliveryReadinessView.as_view()),
    path('offerings/<int:offering_id>/path/',views.CoursePathView.as_view()),
    path('offerings/<int:offering_id>/progress-report/',views.LearningProgressReportView.as_view()),
    path('offerings/<int:offering_id>/modules/',views.ModulesView.as_view()),
    path('offerings/<int:offering_id>/copy-learning-path/',views.LearningPathCopyView.as_view()),
    path('offerings/<int:offering_id>/import-blueprint/',views.LearningBlueprintImportView.as_view()),
    path('modules/<int:module_id>/',views.ModuleDetailView.as_view()),
    path('modules/<int:module_id>/clone/',views.ModuleCloneView.as_view()),
    path('modules/<int:module_id>/lesson-order/',views.LessonOrderView.as_view()),
    path('modules/<int:module_id>/lessons/',views.LessonCreateView.as_view()),
    path('modules/<int:module_id>/lessons/bulk/',views.BulkLessonCreateView.as_view()),
    path('lessons/<int:lesson_id>/',views.LessonDetailView.as_view()),
    path('lessons/<int:lesson_id>/copy/',views.CopyLessonView.as_view()),
    path('lessons/<int:lesson_id>/completion/',views.LessonCompletionView.as_view()),
    path('offerings/<int:offering_id>/goal/',views.StudyGoalView.as_view()),
]
