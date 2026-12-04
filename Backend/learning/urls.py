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

from . import rc3a_views
urlpatterns += [
    path('offerings/<int:offering_id>/resources/',rc3a_views.ResourceLibraryView.as_view()),
    path('offerings/<int:offering_id>/resources/<int:resource_id>/change/',rc3a_views.ResourceChangeView.as_view()),
    path('offerings/<int:offering_id>/resources/<int:resource_id>/history/',rc3a_views.ResourceHistoryView.as_view()),
    path('offerings/<int:offering_id>/resources/<int:resource_id>/download/',rc3a_views.ResourceDownloadView.as_view()),
]
urlpatterns += [
    path('offerings/<int:offering_id>/export-template/',rc3a_views.TemplateExportView.as_view()),
    path('offerings/<int:offering_id>/learner-preview/',rc3a_views.LearnerPreviewView.as_view()),
]
