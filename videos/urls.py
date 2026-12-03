from django.urls import path

from . import streaming, views

app_name = 'videos'

urlpatterns = [
    path('upload/', views.upload_video_view, name='upload'),
    path('manage/', views.manage_videos_view, name='manage'),
    path('<int:video_id>/', views.video_detail_view, name='detail'),
    path('<int:video_id>/edit/', views.edit_video_view, name='edit'),
    path('<int:video_id>/delete/', views.delete_video_view, name='delete'),
    path('<int:video_id>/retry/', views.retry_processing_view, name='retry'),
    path('<int:video_id>/play/', streaming.stream_video, name='stream'),
    path('<int:video_id>/progress/', views.record_watch_progress_view, name='progress'),
]
