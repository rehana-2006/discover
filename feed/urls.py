from django.urls import path

from . import views

app_name = 'feed'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('trending/', views.trending_view, name='trending'),
    path('latest/', views.latest_view, name='latest'),
    path('following/', views.following_view, name='following'),
    path('saved/', views.saved_videos_view, name='saved'),
    path('category/<slug:slug>/', views.category_view, name='category'),
    path('search/', views.search_view, name='search'),
    path('search/suggestions/', views.search_suggestions_view, name='search_suggestions'),
    path('notifications/', views.notifications_view, name='notifications'),
    path('videos/<int:video_id>/interact/<str:interaction_type>/', views.interact_view, name='interact'),
    path('videos/<int:video_id>/comment/', views.add_comment_view, name='add_comment'),
]
