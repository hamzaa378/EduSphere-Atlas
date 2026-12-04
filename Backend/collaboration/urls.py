from django.urls import path
from . import views
urlpatterns = [
    path("offerings/<int:offering_id>/assigned-reviews/", views.AssignedReviewListView.as_view()),
    path("offerings/<int:offering_id>/assigned-reviews/create/", views.AssignedReviewCreateView.as_view()),
    path("offerings/<int:offering_id>/assigned-reviews/<int:review_id>/action/", views.AssignedReviewActionView.as_view()),
    path("offerings/<int:offering_id>/topics/<int:post_id>/read/", views.TopicReadView.as_view()),
    path('offerings/<int:offering_id>/', views.CommunityView.as_view()),
    path('offerings/<int:offering_id>/topic-search/', views.TopicSearchView.as_view()),
    path('offerings/<int:offering_id>/topics/', views.TopicPageView.as_view()),
    path('offerings/<int:offering_id>/topics/<int:post_id>/replies/', views.ThreadPageView.as_view()),
    path('offerings/<int:offering_id>/posts/', views.PostsView.as_view()),
    path('posts/<int:post_id>/status/', views.PostStatusView.as_view()),
    path('offerings/<int:offering_id>/study-items/', views.StudyItemsView.as_view()),
    path('study-items/<int:item_id>/', views.StudyItemDetailView.as_view()),
    path('offerings/<int:offering_id>/teams/', views.TeamsView.as_view()),
    path('teams/<int:team_id>/', views.TeamDetailView.as_view()),
    path('teams/<int:team_id>/members/', views.TeamMemberView.as_view()),
    path('teams/<int:team_id>/members/<int:student_id>/', views.TeamMemberView.as_view()),
    path('teams/<int:team_id>/revisions/', views.TeamRevisionView.as_view()),
    path('teams/<int:team_id>/revisions/<int:revision_id>/review/', views.TeamReviewView.as_view()),
    path('teams/<int:team_id>/archive/', views.TeamArchiveView.as_view()),
]

from . import rc3e_views
urlpatterns += [
    path('offerings/<int:offering_id>/practice-reviews/',rc3e_views.PracticeReviewsView.as_view()),
    path('offerings/<int:offering_id>/practice-reviews/<int:review_id>/',rc3e_views.PracticeReviewView.as_view()),
    path('offerings/<int:offering_id>/topic-follows/',rc3e_views.TopicFollowsView.as_view()),
    path('offerings/<int:offering_id>/topic-follows/<int:post_id>/',rc3e_views.TopicFollowView.as_view()),
]
