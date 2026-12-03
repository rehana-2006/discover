from django.contrib import admin
from .models import Impression, WatchHistory


@admin.register(WatchHistory)
class WatchHistoryAdmin(admin.ModelAdmin):
    list_display = ('user', 'video', 'last_position_seconds', 'watch_duration_seconds', 'completed', 'view_counted', 'updated_at')
    list_filter = ('completed', 'view_counted')


@admin.register(Impression)
class ImpressionAdmin(admin.ModelAdmin):
    list_display = ('user', 'video', 'surface', 'position', 'clicked', 'created_at')
    list_filter = ('surface', 'clicked')
