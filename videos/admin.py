from django.contrib import admin
from .models import Video, VideoFile


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ('title', 'creator', 'category', 'visibility', 'processing_status', 'view_count', 'published_at')
    list_filter = ('visibility', 'processing_status', 'is_removed', 'category')
    search_fields = ('title', 'description', 'creator__username')


@admin.register(VideoFile)
class VideoFileAdmin(admin.ModelAdmin):
    list_display = ('video', 'rendition', 'mime_type', 'file_size', 'width', 'height')
    list_filter = ('rendition',)
