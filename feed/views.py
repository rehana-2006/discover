from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Subscription
from videos.models import Video
from .forms import CommentForm
from .models import Category, Comment, Interaction, Notification, SearchHistory
from .recommendations import get_personalized_feed


def _public_ready_videos():
    return Video.objects.filter(
        visibility=Video.VISIBILITY_PUBLIC,
        processing_status=Video.STATUS_READY,
        is_removed=False,
    ).select_related('creator', 'creator__profile', 'category')


def home_view(request):
    categories = Category.objects.all()
    selected_slug = request.GET.get('category', '').strip() or None
    videos = get_personalized_feed(request.user, limit=24, category_slug=selected_slug)
    return render(
        request,
        'feed/home.html',
        {
            'videos': videos,
            'categories': categories,
            'selected_slug': selected_slug,
            'active_nav': 'home',
        },
    )


def trending_view(request):
    videos = _public_ready_videos().order_by('-view_count', '-published_at')[:30]
    return render(
        request,
        'feed/feed_list.html',
        {
            'title': 'Trending',
            'videos': videos,
            'active_nav': 'trending',
        },
    )


def latest_view(request):
    videos = _public_ready_videos().order_by('-published_at', '-created_at')[:30]
    return render(
        request,
        'feed/feed_list.html',
        {
            'title': 'Latest Videos',
            'videos': videos,
            'active_nav': 'latest',
        },
    )


@login_required
def following_view(request):
    creator_ids = Subscription.objects.filter(subscriber=request.user).values_list(
        'creator_id', flat=True
    )
    videos = _public_ready_videos().filter(creator_id__in=creator_ids).order_by('-published_at')[:30]
    return render(
        request,
        'feed/feed_list.html',
        {
            'title': 'Following',
            'videos': videos,
            'active_nav': 'following',
        },
    )


def category_view(request, slug):
    category = get_object_or_404(Category, slug=slug)
    videos = _public_ready_videos().filter(category=category).order_by('-published_at')[:30]
    return render(
        request,
        'feed/feed_list.html',
        {
            'title': category.name,
            'subtitle': category.description,
            'videos': videos,
        },
    )


@login_required
def saved_videos_view(request):
    saved_ids = Interaction.objects.filter(
        user=request.user,
        interaction_type=Interaction.TYPE_SAVE,
    ).values_list('video_id', flat=True)
    videos = _public_ready_videos().filter(id__in=saved_ids).order_by('-published_at')
    return render(
        request,
        'feed/feed_list.html',
        {
            'title': 'Saved Videos',
            'videos': videos,
            'active_nav': 'saved',
        },
    )


def search_view(request):
    query = request.GET.get('q', '').strip()
    videos = []
    if query:
        videos = list(
            _public_ready_videos()
            .filter(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(creator__username__icontains=query)
                | Q(category__name__icontains=query)
            )
            .distinct()[:40]
        )
        SearchHistory.objects.create(
            user=request.user if request.user.is_authenticated else None,
            query=query[:200],
            results_count=len(videos),
        )
    return render(
        request,
        'feed/search.html',
        {
            'query': query,
            'videos': videos,
        },
    )


def search_suggestions_view(request):
    query = request.GET.get('q', '').strip()
    if len(query) < 2:
        return JsonResponse({'suggestions': []})
    titles = list(
        _public_ready_videos()
        .filter(title__icontains=query)
        .values_list('title', flat=True)[:6]
    )
    return JsonResponse({'suggestions': titles})


@login_required
@require_POST
def interact_view(request, video_id, interaction_type):
    valid_types = {choice[0] for choice in Interaction.INTERACTION_TYPES}
    if interaction_type not in valid_types:
        return JsonResponse({'error': 'Invalid interaction type.'}, status=400)

    video = get_object_or_404(Video, pk=video_id)
    if not video.can_be_viewed_by(request.user):
        return JsonResponse({'error': 'Forbidden'}, status=403)

    stateful = {
        Interaction.TYPE_LIKE,
        Interaction.TYPE_DISLIKE,
        Interaction.TYPE_SAVE,
        Interaction.TYPE_NOT_INTERESTED,
    }

    active = True
    if interaction_type in stateful:
        existing = Interaction.objects.filter(
            user=request.user,
            video=video,
            interaction_type=interaction_type,
        )
        if existing.exists():
            existing.delete()
            active = False
        else:
            # Like and Dislike are mutually exclusive
            if interaction_type == Interaction.TYPE_LIKE:
                Interaction.objects.filter(
                    user=request.user, video=video, interaction_type=Interaction.TYPE_DISLIKE
                ).delete()
            elif interaction_type == Interaction.TYPE_DISLIKE:
                Interaction.objects.filter(
                    user=request.user, video=video, interaction_type=Interaction.TYPE_LIKE
                ).delete()
            try:
                Interaction.objects.create(
                    user=request.user,
                    video=video,
                    interaction_type=interaction_type,
                )
            except IntegrityError:
                pass
    else:
        Interaction.objects.create(
            user=request.user,
            video=video,
            interaction_type=interaction_type,
        )

    like_count = Interaction.objects.filter(
        video=video, interaction_type=Interaction.TYPE_LIKE
    ).count()
    dislike_count = Interaction.objects.filter(
        video=video, interaction_type=Interaction.TYPE_DISLIKE
    ).count()

    return JsonResponse({
        'status': 'ok',
        'interaction_type': interaction_type,
        'active': active,
        'like_count': like_count,
        'dislike_count': dislike_count,
    })


@login_required
@require_POST
def add_comment_view(request, video_id):
    video = get_object_or_404(Video, pk=video_id)
    if not video.can_be_viewed_by(request.user):
        return redirect('feed:home')

    form = CommentForm(request.POST)
    if form.is_valid():
        parent_id = request.POST.get('parent_id')
        parent = None
        if parent_id:
            parent = Comment.objects.filter(pk=parent_id, video=video, is_removed=False).first()
        comment = form.save(commit=False)
        comment.video = video
        comment.author = request.user
        comment.parent = parent
        comment.save()

        if parent and parent.author != request.user:
            Notification.objects.create(
                recipient=parent.author,
                actor=request.user,
                notification_type=Notification.TYPE_REPLY,
                message=f'{request.user.username} replied to your comment on "{video.title}".',
                target_url=f'/videos/{video.id}/',
            )
        elif video.creator != request.user:
            Notification.objects.create(
                recipient=video.creator,
                actor=request.user,
                notification_type=Notification.TYPE_COMMENT,
                message=f'{request.user.username} commented on "{video.title}".',
                target_url=f'/videos/{video.id}/',
            )
        messages.success(request, 'Comment posted.')
    else:
        messages.error(request, 'Could not post comment.')

    return redirect('videos:detail', video_id=video.id)


@login_required
def notifications_view(request):
    notifications = Notification.objects.filter(recipient=request.user)[:50]
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return render(
        request,
        'feed/notifications.html',
        {
            'notifications': notifications,
            'active_nav': 'notifications',
        },
    )
