from .phase61_clash_views import AdminStudentClashPreview
from .phase56_views import AdminSemesterPortfolioView, AdminReportStudentsView, AdminReportStudentsPagedView
from .lifecycle_views import RolloverPreviewView,RolloverCommitView,PersistentPolicyView,AdminQueueView,AdminQueueAllocationView
from academics.registration_views import AdminEligibilityView
from .registration_views import RosterPreviewView, RosterCommitView, RegistrationDemandView
from .registration_window_views import RegistrationWindowView
from .term_readiness_views import AdminTermReadinessView
from .bulk_enrollment_views import EnrollmentBatchPreviewView, EnrollmentBatchCommitView
from .operations_views import AdminOperationsView
from .semester_planner_views import AdminSemesterPlannerView
from .compliance_views import MasterDataCollectionView, MasterDataDetailView, AdminAuditView, StudentApprovalView
from django.urls import path

from .views import (
    AdminDirectoryView,
    AdminGradingSchemeView,
    AdminInstructorAccountsView,
    AdminOfferingCreateView,
    AdminOfferingInstructorView,
    AdminStudentAccountsView,
)

from .phase65_transfer_views import SectionTransferPreview, SectionTransferCommit

urlpatterns = [
    path("section-transfer/preview/",SectionTransferPreview.as_view()),
    path("section-transfer/commit/",SectionTransferCommit.as_view()),
    path("report-students-paged/",AdminReportStudentsPagedView.as_view(),name="admin-report-students-paged"),
    path("semester/<int:semester_id>/student-clash-preview/",AdminStudentClashPreview.as_view(),name="admin-student-clash-preview"),
    path("report-students/",AdminReportStudentsView.as_view(),name="admin-report-students"),
    path("semester/<int:semester_id>/portfolio/",AdminSemesterPortfolioView.as_view(),name="admin-semester-portfolio"),
    path("offerings/<int:offering_id>/waitlist/allocate/",AdminQueueAllocationView.as_view(),name="admin-waitlist-allocate"),
    path("semester-rollover/preview/",RolloverPreviewView.as_view(),name="admin-rollover-preview"),
    path("semester-rollover/commit/",RolloverCommitView.as_view(),name="admin-rollover-commit"),
    path("semester/<int:semester_id>/registration-policy/",PersistentPolicyView.as_view(),name="admin-persistent-policy"),
    path("offerings/<int:offering_id>/waitlist/",AdminQueueView.as_view(),name="admin-waitlist"),
    path("offerings/<int:offering_id>/students/<int:student_id>/registration-eligibility/", AdminEligibilityView.as_view(), name="admin-registration-eligibility"),
    path("enrollment-roster/preview/", RosterPreviewView.as_view(), name="admin-roster-preview"),
    path("enrollment-roster/commit/", RosterCommitView.as_view(), name="admin-roster-commit"),
    path("semester/<int:semester_id>/registration-demand/", RegistrationDemandView.as_view(), name="admin-registration-demand"),
    path("semester/<int:semester_id>/registration-window/", RegistrationWindowView.as_view(), name="admin-registration-window"),
    path("semester/<int:semester_id>/assessment-readiness/", AdminTermReadinessView.as_view(), name="admin-term-assessment-readiness"),
    path("enrollment-batches/preview/", EnrollmentBatchPreviewView.as_view(), name="admin-enrollment-batch-preview"),
    path("enrollment-batches/commit/", EnrollmentBatchCommitView.as_view(), name="admin-enrollment-batch-commit"),
    path("operations/", AdminOperationsView.as_view(), name="admin-operations"),
    path("semester-planner/", AdminSemesterPlannerView.as_view(), name="admin-semester-planner"),
    path("students/<int:student_id>/approve/", StudentApprovalView.as_view(), name="admin-student-approve"),
    path("master/<str:kind>/", MasterDataCollectionView.as_view(), name="admin-master-create"),
    path("master/<str:kind>/<int:record_id>/", MasterDataDetailView.as_view(), name="admin-master-update"),
    path("audit/", AdminAuditView.as_view(), name="admin-audit"),
    path("directory/", AdminDirectoryView.as_view(), name="admin-directory"),
    path("students/", AdminStudentAccountsView.as_view(), name="admin-students"),
    path("instructors/", AdminInstructorAccountsView.as_view(), name="admin-instructors"),
    path("offerings/", AdminOfferingCreateView.as_view(), name="admin-offering-create"),
    path(
        "offerings/<int:offering_id>/instructors/",
        AdminOfferingInstructorView.as_view(),
        name="admin-offering-instructors",
    ),
    path(
        "offerings/<int:offering_id>/grading-scheme/",
        AdminGradingSchemeView.as_view(),
        name="admin-grading-scheme",
    ),
]
