from django.urls import path
from . import views as v
urlpatterns=[
    path('v1/overview/',v.InstructorOverview.as_view()),
    path('v1/offerings/<int:offering_id>/archive-preview/',v.ArchivePreview.as_view()),
    path('v1/offerings/<int:offering_id>/bulk-schedule/',v.BulkSchedule.as_view()),
    path('v1/offerings/<int:offering_id>/library/',v.TeachingLibrary.as_view()),
    path('v1/offerings/<int:offering_id>/library/snapshot/',v.LibrarySnapshot.as_view()),
    path('v1/offerings/<int:offering_id>/support/',v.CourseSupport.as_view()),
    path('v1/offerings/<int:offering_id>/assistant/',v.AssistantOverview.as_view()),
    path('v1/calendar/',v.Calendar.as_view()),
    path('v1/qti/export/',v.QtiExport.as_view()),
    path('v1/qti/preview/',v.QtiPreview.as_view()),
    path('v1/offerings/<int:offering_id>/cartridge/',v.Cartridge.as_view()),
    path('v1/cartridge/preview/',v.CartridgePreview.as_view()),
    path('v1/capabilities/',v.TeachingCapabilities.as_view()),
    path('v1/sso-readiness/',v.SsoReadiness.as_view()),
]
