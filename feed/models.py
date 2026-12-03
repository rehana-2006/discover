from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.text import slugify


class Category(models.Model):
    """Content category for videos and user interests."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    description = models.TextField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Interaction(models.Model):
    """User interactions with videos (likes, dislikes, saves, shares, skips, not interested)."""

    TYPE_LIKE = 'like'
    TYPE_DISLIKE = 'dislike'
    TYPE_SAVE = 'save'
    TYPE_SHARE = 'share'
    TYPE_SKIP = 'skip'
    TYPE_NOT_INTERESTED = 'not_interested'

    INTERACTION_TYPES = [
        (TYPE_LIKE, 'Like'),
        (TYPE_DISLIKE, 'Dislike'),
        (TYPE_SAVE, 'Save'),
        (TYPE_SHARE, 'Share'),
        (TYPE_SKIP, 'Skip'),
        (TYPE_NOT_INTERESTED, 'Not interested'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='interactions',
    )
    video = models.ForeignKey(
        'videos.Video',
        on_delete=models.CASCADE,
        related_name='interactions',
    )
    interaction_type = models.CharField(max_length=20, choices=INTERACTION_TYPES)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'video', 'interaction_type'],
                condition=Q(
                    interaction_type__in=['like', 'dislike', 'save', 'not_interested']
                ),
                name='unique_stateful_interaction',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'interaction_type', '-created_at']),
            models.Index(fields=['video', 'interaction_type']),
        ]

    def __str__(self):
        return f'{self.user} {self.interaction_type} {self.video_id}'


class Comment(models.Model):
    """Comments and nested replies on videos."""

    video = models.ForeignKey(
        'videos.Video',
        on_delete=models.CASCADE,
        related_name='comments',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='replies',
    )
    body = models.TextField(max_length=2000)
    is_removed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['video', 'parent', '-created_at']),
        ]

    def __str__(self):
        return f'Comment by {self.author} on {self.video_id}'


class SearchHistory(models.Model):
    """Search queries for suggestions, history, and recommendation signals."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='search_history',
    )
    query = models.CharField(max_length=200)
    results_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Search histories'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
        ]

    def __str__(self):
        return f'{self.query} ({self.results_count})'


class Notification(models.Model):
    """User notifications for subscriptions, comments, and replies."""

    TYPE_NEW_VIDEO = 'new_video'
    TYPE_COMMENT = 'comment'
    TYPE_REPLY = 'reply'
    TYPE_SUBSCRIPTION = 'subscription'
    TYPE_SYSTEM = 'system'

    NOTIFICATION_TYPES = [
        (TYPE_NEW_VIDEO, 'New video'),
        (TYPE_COMMENT, 'Comment'),
        (TYPE_REPLY, 'Reply'),
        (TYPE_SUBSCRIPTION, 'Subscription'),
        (TYPE_SYSTEM, 'System'),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_notifications',
    )
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES)
    message = models.CharField(max_length=255)
    target_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
        ]

    def __str__(self):
        return f'To {self.recipient}: {self.message}'


class ContentReport(models.Model):
    """User-submitted reports for video or comment moderation."""

    REASON_SPAM = 'spam'
    REASON_HARASSMENT = 'harassment'
    REASON_COPYRIGHT = 'copyright'
    REASON_INAPPROPRIATE = 'inappropriate'
    REASON_OTHER = 'other'

    REASONS = [
        (REASON_SPAM, 'Spam or misleading'),
        (REASON_HARASSMENT, 'Harassment or hate'),
        (REASON_COPYRIGHT, 'Copyright infringement'),
        (REASON_INAPPROPRIATE, 'Inappropriate content'),
        (REASON_OTHER, 'Other'),
    ]

    STATUS_PENDING = 'pending'
    STATUS_REVIEWED = 'reviewed'
    STATUS_RESOLVED = 'resolved'
    STATUS_DISMISSED = 'dismissed'

    STATUSES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_REVIEWED, 'Reviewed'),
        (STATUS_RESOLVED, 'Resolved'),
        (STATUS_DISMISSED, 'Dismissed'),
    ]

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reports',
    )
    video = models.ForeignKey(
        'videos.Video',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='reports',
    )
    comment = models.ForeignKey(
        Comment,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='reports',
    )
    reason = models.CharField(max_length=20, choices=REASONS)
    details = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Report #{self.id} ({self.reason}) - {self.status}'
