from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Profile(models.Model):
    """User profile and creator channel metadata."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    display_name = models.CharField(max_length=80, blank=True)
    bio = models.TextField(max_length=500, blank=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    website = models.URLField(blank=True)
    is_creator = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.display_name or self.user.username

    @property
    def name(self):
        return self.display_name or self.user.username


class Subscription(models.Model):
    """Creator-following relationship between two users."""

    subscriber = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='subscriptions',
    )
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='subscribers',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['subscriber', 'creator'],
                name='unique_subscription',
            ),
            models.CheckConstraint(
                check=~Q(subscriber=F('creator')),
                name='prevent_self_subscription',
            ),
        ]
        indexes = [
            models.Index(fields=['creator', '-created_at']),
            models.Index(fields=['subscriber', '-created_at']),
        ]

    def __str__(self):
        return f'{self.subscriber} -> {self.creator}'


class UserInterest(models.Model):
    """Explicit and learned category preferences for a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='interests',
    )
    category = models.ForeignKey(
        'feed.Category',
        on_delete=models.CASCADE,
        related_name='interested_users',
    )
    explicit_selected = models.BooleanField(default=False)
    score = models.FloatField(default=0.0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'category'],
                name='unique_user_category_interest',
            ),
        ]
        indexes = [
            models.Index(fields=['user', '-score']),
        ]

    def __str__(self):
        return f'{self.user} - {self.category} ({self.score:.2f})'
