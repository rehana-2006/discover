from datetime import timedelta

from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from accounts.models import Subscription
from feed.models import Comment, Interaction
from videos.models import Video
from .models import WatchHistory


def format_duration_hms(seconds):
    total = int(seconds or 0)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f'{hours}h {minutes}m'
    if minutes:
        return f'{minutes}m {secs}s'
    return f'{secs}s'


def get_creator_analytics(user):
    """Aggregate consistent creator performance metrics from Video, WatchHistory, Interaction, Comment, and Subscription."""
    videos_qs = Video.objects.filter(creator=user, is_removed=False)
    total_videos = videos_qs.count()
    total_views = videos_qs.aggregate(total=Sum('view_count'))['total'] or 0

    watch_agg = WatchHistory.objects.filter(video__creator=user, video__is_removed=False).aggregate(
        total_watch=Sum('watch_duration_seconds'),
        avg_watch=Avg('watch_duration_seconds'),
    )
    total_watch_seconds = watch_agg['total_watch'] or 0
    avg_watch_seconds = int(watch_agg['avg_watch'] or 0)

    total_likes = Interaction.objects.filter(
        video__creator=user,
        video__is_removed=False,
        interaction_type=Interaction.TYPE_LIKE,
    ).count()

    total_comments = Comment.objects.filter(
        video__creator=user,
        video__is_removed=False,
        is_removed=False,
    ).count()

    total_subscribers = Subscription.objects.filter(creator=user).count()
    since_30d = timezone.now() - timedelta(days=30)
    new_subscribers_30d = Subscription.objects.filter(
        creator=user,
        created_at__gte=since_30d,
    ).count()

    top_videos = (
        videos_qs.annotate(
            likes_count=Count(
                'interactions',
                filter=Q(interactions__interaction_type=Interaction.TYPE_LIKE),
                distinct=True,
            ),
            comments_count=Count(
                'comments',
                filter=Q(comments__is_removed=False),
                distinct=True,
            ),
        )
        .order_by('-view_count', '-published_at')[:10]
    )

    return {
        'total_videos': total_videos,
        'total_views': total_views,
        'total_watch_seconds': total_watch_seconds,
        'total_watch_formatted': format_duration_hms(total_watch_seconds),
        'avg_watch_seconds': avg_watch_seconds,
        'avg_watch_formatted': format_duration_hms(avg_watch_seconds),
        'total_likes': total_likes,
        'total_comments': total_comments,
        'total_subscribers': total_subscribers,
        'new_subscribers_30d': new_subscribers_30d,
        'top_videos': top_videos,
    }
