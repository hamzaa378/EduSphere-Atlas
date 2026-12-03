"""
EduSphere LMS

Assignment URL Configuration

Commit 6
"""


from django.urls import path
from .views import AssignmentRubricView, AssignmentRubricGradeView, AssignmentBulkFeedbackView, AssignmentReviewCSVView, AssignmentImportCSVView


from .views import (
    AssignmentCreateView,
    AssignmentListView,
    AssignmentSubmissionView,
    InstructorSubmissionListView,
    StudentSubmissionListView,
    AssignmentSubmissionFeedbackView,
    AssignmentSubmissionContentView, AssignmentCodingConfigView,
    AssignmentCustomRunView, AssignmentPublicSamplesView, AssignmentReferencePreflightView, AssignmentInsightsView, AssignmentLanguagesView,
)



from .views import AssignmentVersionComparisonView

from .views import AssignmentReusePreviewView
urlpatterns = [
    path("<int:assignment_id>/reuse-preview/", AssignmentReusePreviewView.as_view()),
    path('<int:assignment_id>/compare/<int:first>/<int:second>/', AssignmentVersionComparisonView.as_view(), name='assignment-compare'),
    path('<int:assignment_id>/rubric/', AssignmentRubricView.as_view(), name='assignment-rubric'),
    path('<int:assignment_id>/submissions/<int:submission_id>/rubric-grade/', AssignmentRubricGradeView.as_view(), name='assignment-rubric-grade'),
    path('<int:assignment_id>/feedback/bulk/', AssignmentBulkFeedbackView.as_view(), name='assignment-bulk-feedback'),
    path('<int:assignment_id>/review.csv', AssignmentReviewCSVView.as_view(), name='assignment-review-csv'),
    path('<int:assignment_id>/feedback/import/', AssignmentImportCSVView.as_view(), name='assignment-import-csv'),
    path('offering/<int:offering_id>/insights/', AssignmentInsightsView.as_view(), name='assignment-insights'),
    path('<int:assignment_id>/coding-config/', AssignmentCodingConfigView.as_view(), name='assignment-coding-config'),
    path('<int:assignment_id>/public-samples/', AssignmentPublicSamplesView.as_view(), name='assignment-public-samples'),
    path('<int:assignment_id>/run/', AssignmentCustomRunView.as_view(), name='assignment-run'),
    path('<int:assignment_id>/judge/preflight/', AssignmentReferencePreflightView.as_view(), name='assignment-reference-preflight'),
    path('<int:assignment_id>/languages/', AssignmentLanguagesView.as_view(), name='assignment-languages'),
    path('<int:assignment_id>/submissions/<int:submission_id>/content/', AssignmentSubmissionContentView.as_view(), name='assignment-content'),
    path('<int:assignment_id>/submissions/<int:submission_id>/feedback/',
         AssignmentSubmissionFeedbackView.as_view(), name='assignment-feedback'),

    path(
        "create/",
        AssignmentCreateView.as_view(),
        name="assignment-create",
    ),


    path(
        "",
        AssignmentListView.as_view(),
        name="assignment-list",
    ),


    path(
        "<int:assignment_id>/submit/",
        AssignmentSubmissionView.as_view(),
        name="assignment-submit",
    ),


    path(
        "<int:assignment_id>/submissions/",
        StudentSubmissionListView.as_view(),
        name="assignment-submissions",
    ),
    path(
        "<int:assignment_id>/review/",
        InstructorSubmissionListView.as_view(),
        name="assignment-review",
    ),

]