from django.conf import settings
from django.db import models


class WatchHistory(models.Model):
    """Playback progress, watch duration, and view-counting state."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='watch_history',
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    video = models.ForeignKey(
        'videos.Video',
        on_delete=models.CASCADE,
        related_name='watch_records',
    )
    last_position_seconds = models.PositiveIntegerField(default=0)
    watch_duration_seconds = models.PositiveIntegerField(default=0)
    completed = models.BooleanField(default=False)
    view_counted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'Watch histories'
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['user', '-updated_at']),
            models.Index(fields=['video', '-updated_at']),
        ]

    def __str__(self):
        viewer = self.user.username if self.user else f'session:{self.session_key[:8]}'
        return f'{viewer} watched {self.video_id} ({self.watch_duration_seconds}s)'


class Impression(models.Model):
    """Tracks recommendation/feed impressions and clicks for offline evaluation."""

    SURFACE_HOME = 'home'
    SURFACE_SEARCH = 'search'
    SURFACE_CATEGORY = 'category'
    SURFACE_RELATED = 'related'
    SURFACE_TRENDING = 'trending'

    SURFACES = [
        (SURFACE_HOME, 'Home Feed'),
        (SURFACE_SEARCH, 'Search'),
        (SURFACE_CATEGORY, 'Category'),
        (SURFACE_RELATED, 'Related'),
        (SURFACE_TRENDING, 'Trending'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='impressions',
    )
    video = models.ForeignKey(
        'videos.Video',
        on_delete=models.CASCADE,
        related_name='impressions',
    )
    surface = models.CharField(max_length=20, choices=SURFACES, default=SURFACE_HOME)
    position = models.PositiveIntegerField(default=0)
    clicked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['user', 'surface', '-created_at']),
            models.Index(fields=['video', '-created_at']),
        ]

    def __str__(self):
        return f'Impression({self.video_id}, {self.surface}, pos={self.position})'
