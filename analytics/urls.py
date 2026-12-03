from django.urls import path

from . import views

app_name = 'analytics'

urlpatterns = [
    path('dashboard/', views.creator_dashboard_view, name='creator_dashboard'),
    path('history/', views.watch_history_view, name='watch_history'),
    path('history/clear/', views.clear_watch_history_view, name='clear_history'),
]
