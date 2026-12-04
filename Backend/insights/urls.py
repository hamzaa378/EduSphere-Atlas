from django.urls import path
from .views import DeadlineScheduleView, OfferingAnalyticsView, OfferingIntegrityView, PracticeRecommendationsView, OfferingLearningTrendsView, OfferingTopicMasteryView, OfferingTopicTrajectoryView, DeadlineReminderPreferencesView

from .views import ResourceLibraryView, HistoricalTasksView, AssessmentReportView, ProgrammingReportView, PrivatePracticeHistoryView

from .phase67_views import Bookmark,BookmarkCapability
from .views import PrivateVerdictHistoryView
urlpatterns = [
    path("offerings/<int:offering_id>/private-verdict-history/", PrivateVerdictHistoryView.as_view()),
    path("offerings/<int:offering_id>/private-practice-history/", PrivatePracticeHistoryView.as_view(), name="insights-private-practice-history"),
    path("offerings/<int:offering_id>/programming-report/", ProgrammingReportView.as_view(), name="insights-programming-report"),
    path("offerings/<int:offering_id>/assessment-report/", AssessmentReportView.as_view(), name="insights-assessment-report"),
    path("bookmark-capability/",BookmarkCapability.as_view()),
    path("resources/<int:material_id>/bookmark/",Bookmark.as_view()),
    path("resources/", ResourceLibraryView.as_view(), name="insights-resource-library"),
    path("historical-tasks/", HistoricalTasksView.as_view(), name="insights-historical-tasks"),
    path('offerings/<int:offering_id>/topic-trajectory/', OfferingTopicTrajectoryView.as_view(), name='insights-topic-trajectory'),
    path('offerings/<int:offering_id>/topics/', OfferingTopicMasteryView.as_view(), name='insights-topics'),
    path('schedule/', DeadlineScheduleView.as_view(), name='insights-schedule'),
    path('reminders/preferences/', DeadlineReminderPreferencesView.as_view(), name='insights-reminder-preferences'),
    path('practice/recommendations/', PracticeRecommendationsView.as_view(), name='insights-practice-recommendations'),
    path('offerings/<int:offering_id>/', OfferingAnalyticsView.as_view(), name='insights-offering'),
    path('offerings/<int:offering_id>/trends/', OfferingLearningTrendsView.as_view(), name='insights-learning-trends'),
    path('offerings/<int:offering_id>/integrity/', OfferingIntegrityView.as_view(), name='insights-integrity'),
]

from .views import StudentActionPlanView
urlpatterns += [path('student/action-plan/',StudentActionPlanView.as_view())]
