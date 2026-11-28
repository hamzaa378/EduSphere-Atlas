from django.urls import path
from . import views

urlpatterns=[
 path('mine/',views.MyAppeals.as_view()),
 path('quiz/<int:quiz_id>/',views.StaffQuizAppeals.as_view()),
 path('<int:appeal_id>/',views.AppealDetail.as_view()),
 path('<int:appeal_id>/decision/',views.AppealDecision.as_view()),
 path('<int:appeal_id>/withdraw/',views.AppealWithdraw.as_view()),
]
