from django.conf import settings
from django.db import models
from django.utils import timezone


class Video(models.Model):
    """Published or draft video content and metadata."""

    VISIBILITY_PUBLIC = 'public'
    VISIBILITY_UNLISTED = 'unlisted'
    VISIBILITY_PRIVATE = 'private'

    VISIBILITY_CHOICES = [
        (VISIBILITY_PUBLIC, 'Public'),
        (VISIBILITY_UNLISTED, 'Unlisted'),
        (VISIBILITY_PRIVATE, 'Private'),
    ]

    STATUS_PENDING = 'pending'
    STATUS_PROCESSING = 'processing'
    STATUS_READY = 'ready'
    STATUS_FAILED = 'failed'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_READY, 'Ready'),
        (STATUS_FAILED, 'Failed'),
    ]

    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='videos',
    )
    title = models.CharField(max_length=150)
    description = models.TextField(max_length=5000, blank=True)
    category = models.ForeignKey(
        'feed.Category',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='videos',
    )
    video_file = models.FileField(upload_to='videos/originals/')
    thumbnail = models.ImageField(upload_to='thumbnails/', blank=True, null=True)
    duration = models.PositiveIntegerField(default=0, help_text='Duration in seconds')
    visibility = models.CharField(
        max_length=16,
        choices=VISIBILITY_CHOICES,
        default=VISIBILITY_PUBLIC,
    )
    processing_status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    processing_error = models.TextField(blank=True)
    is_removed = models.BooleanField(default=False)
    view_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-published_at', '-created_at']
        indexes = [
            models.Index(fields=['visibility', 'processing_status', 'is_removed', '-published_at']),
            models.Index(fields=['creator', '-created_at']),
            models.Index(fields=['category', '-published_at']),
        ]

    def save(self, *args, **kwargs):
        if self.visibility in (self.VISIBILITY_PUBLIC, self.VISIBILITY_UNLISTED) and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def can_be_viewed_by(self, user):
        """Check whether a given user is authorized to view this video."""
        if self.is_removed:
            return bool(user and user.is_authenticated and user.is_staff)
        if self.visibility in (self.VISIBILITY_PUBLIC, self.VISIBILITY_UNLISTED):
            return True
        if user and user.is_authenticated:
            return user == self.creator or user.is_staff
        return False

    @property
    def duration_formatted(self):
        minutes, seconds = divmod(self.duration or 0, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f'{hours}:{minutes:02d}:{seconds:02d}'
        return f'{minutes}:{seconds:02d}'

    def __str__(self):
        return self.title


class VideoFile(models.Model):
    """Original and processed video assets/renditions."""

    RENDITION_ORIGINAL = 'original'
    RENDITION_720P = '720p'
    RENDITION_480P = '480p'
    RENDITION_HLS = 'hls_master'

    RENDITION_CHOICES = [
        (RENDITION_ORIGINAL, 'Original'),
        (RENDITION_720P, '720p MP4'),
        (RENDITION_480P, '480p MP4'),
        (RENDITION_HLS, 'HLS Master Playlist'),
    ]

    video = models.ForeignKey(
        Video,
        on_delete=models.CASCADE,
        related_name='files',
    )
    rendition = models.CharField(
        max_length=20,
        choices=RENDITION_CHOICES,
        default=RENDITION_ORIGINAL,
    )
    file = models.FileField(upload_to='videos/renditions/')
    mime_type = models.CharField(max_length=100, default='video/mp4')
    file_size = models.PositiveBigIntegerField(default=0)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['video', 'rendition'],
                name='unique_video_rendition',
            ),
        ]

    def __str__(self):
        return f'{self.video.title} ({self.rendition})'
