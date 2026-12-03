import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Subscription
from analytics.models import WatchHistory
from feed.models import Comment, Interaction, Notification
from .forms import VideoEditForm, VideoUploadForm
from .models import Video
from .tasks import enqueue_video_processing


def _get_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _notify_subscribers_of_video(video):
    if video.visibility != Video.VISIBILITY_PUBLIC or video.processing_status != Video.STATUS_READY:
        return
    subscriber_ids = list(
        Subscription.objects.filter(creator=video.creator).values_list('subscriber_id', flat=True)
    )
    notifications = [
        Notification(
            recipient_id=sub_id,
            actor=video.creator,
            notification_type=Notification.TYPE_NEW_VIDEO,
            message=f'{video.creator.username} uploaded "{video.title}"',
            target_url=f'/videos/{video.id}/',
        )
        for sub_id in subscriber_ids
    ]
    if notifications:
        Notification.objects.bulk_create(notifications)


@login_required
def upload_video_view(request):
    if request.method == 'POST':
        form = VideoUploadForm(request.POST, request.FILES)
        if form.is_valid():
            video = form.save(commit=False)
            video.creator = request.user
            video.save()
            try:
                enqueue_video_processing(video.id)
                video.refresh_from_db()
                _notify_subscribers_of_video(video)
                messages.success(request, 'Video uploaded and processed successfully.')
            except Exception as exc:
                messages.warning(
                    request,
                    f'Video uploaded, but processing failed ({exc}). You can retry from My Videos.',
                )
            return redirect('videos:detail', video_id=video.id)
    else:
        form = VideoUploadForm()
    return render(
        request,
        'videos/upload.html',
        {'form': form, 'active_nav': 'upload'},
    )


@login_required
def manage_videos_view(request):
    videos = Video.objects.filter(creator=request.user, is_removed=False).select_related('category')
    return render(
        request,
        'videos/manage.html',
        {'videos': videos, 'active_nav': 'manage'},
    )


@login_required
def edit_video_view(request, video_id):
    video = get_object_or_404(Video, pk=video_id, is_removed=False)
    if video.creator != request.user:
        return HttpResponseForbidden('You do not have permission to edit this video.')

    if request.method == 'POST':
        form = VideoEditForm(request.POST, request.FILES, instance=video)
        if form.is_valid():
            form.save()
            messages.success(request, 'Video details updated.')
            return redirect('videos:manage')
    else:
        form = VideoEditForm(instance=video)
    return render(request, 'videos/edit.html', {'form': form, 'video': video})


@login_required
@require_POST
def delete_video_view(request, video_id):
    video = get_object_or_404(Video, pk=video_id, is_removed=False)
    if video.creator != request.user:
        return HttpResponseForbidden('You do not have permission to delete this video.')
    video.delete()
    messages.success(request, 'Video deleted.')
    return redirect('videos:manage')


@login_required
@require_POST
def retry_processing_view(request, video_id):
    video = get_object_or_404(Video, pk=video_id, is_removed=False)
    if video.creator != request.user:
        return HttpResponseForbidden('You do not have permission to process this video.')
    try:
        enqueue_video_processing(video.id)
        messages.success(request, 'Video processing completed.')
    except Exception as exc:
        messages.error(request, f'Processing failed: {exc}')
    return redirect('videos:manage')


def video_detail_view(request, video_id):
    video = get_object_or_404(
        Video.objects.select_related('creator', 'creator__profile', 'category'),
        pk=video_id,
    )
    if not video.can_be_viewed_by(request.user):
        return HttpResponseForbidden('You do not have access to this video.')

    comments = (
        Comment.objects.filter(video=video, parent__isnull=True, is_removed=False)
        .select_related('author', 'author__profile')
        .prefetch_related('replies__author__profile')
    )

    like_count = Interaction.objects.filter(
        video=video, interaction_type=Interaction.TYPE_LIKE
    ).count()
    dislike_count = Interaction.objects.filter(
        video=video, interaction_type=Interaction.TYPE_DISLIKE
    ).count()

    user_liked = False
    user_disliked = False
    user_saved = False
    is_subscribed = False
    resume_position = 0

    if request.user.is_authenticated:
        user_interactions = set(
            Interaction.objects.filter(
                user=request.user,
                video=video,
                interaction_type__in=[
                    Interaction.TYPE_LIKE,
                    Interaction.TYPE_DISLIKE,
                    Interaction.TYPE_SAVE,
                ],
            ).values_list('interaction_type', flat=True)
        )
        user_liked = Interaction.TYPE_LIKE in user_interactions
        user_disliked = Interaction.TYPE_DISLIKE in user_interactions
        user_saved = Interaction.TYPE_SAVE in user_interactions
        if request.user != video.creator:
            is_subscribed = Subscription.objects.filter(
                subscriber=request.user,
                creator=video.creator,
            ).exists()
        watch_record = WatchHistory.objects.filter(user=request.user, video=video).first()
        if watch_record and not watch_record.completed:
            resume_position = watch_record.last_position_seconds

    subscriber_count = Subscription.objects.filter(creator=video.creator).count()

    related_qs = (
        Video.objects.filter(
            visibility=Video.VISIBILITY_PUBLIC,
            processing_status=Video.STATUS_READY,
            is_removed=False,
        )
        .exclude(pk=video.id)
        .select_related('creator', 'creator__profile', 'category')
    )
    if video.category_id:
        related_videos = list(related_qs.filter(category=video.category)[:8])
        if len(related_videos) < 6:
            existing_ids = [v.id for v in related_videos]
            extra = list(related_qs.exclude(id__in=existing_ids)[: 8 - len(related_videos)])
            related_videos.extend(extra)
    else:
        related_videos = list(related_qs[:8])

    return render(
        request,
        'videos/video_detail.html',
        {
            'video': video,
            'comments': comments,
            'like_count': like_count,
            'dislike_count': dislike_count,
            'user_liked': user_liked,
            'user_disliked': user_disliked,
            'user_saved': user_saved,
            'is_subscribed': is_subscribed,
            'subscriber_count': subscriber_count,
            'resume_position': resume_position,
            'related_videos': related_videos,
        },
    )


@require_POST
def record_watch_progress_view(request, video_id):
    """Persist playback position, watch duration, and count genuine views."""
    video = get_object_or_404(Video, pk=video_id)
    if not video.can_be_viewed_by(request.user):
        return JsonResponse({'error': 'Forbidden'}, status=403)

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except json.JSONDecodeError:
        payload = {}

    position = max(0, int(payload.get('position', 0)))
    delta = max(0, min(60, int(payload.get('delta', 0))))
    completed = bool(payload.get('completed', False))

    if request.user.is_authenticated:
        record, _ = WatchHistory.objects.get_or_create(
            user=request.user,
            video=video,
        )
    else:
        session_key = _get_session_key(request)
        record, _ = WatchHistory.objects.get_or_create(
            user=None,
            session_key=session_key,
            video=video,
        )

    record.last_position_seconds = position
    record.watch_duration_seconds += delta
    if completed:
        record.completed = True

    # View-counting policy: count once per WatchHistory record after >= 5s watched or completion
    counted_now = False
    if not record.view_counted and (record.watch_duration_seconds >= 5 or record.completed):
        record.view_counted = True
        counted_now = True

    record.save()
    if counted_now:
        Video.objects.filter(pk=video.id).update(view_count=F('view_count') + 1)

    return JsonResponse({
        'status': 'ok',
        'watch_duration_seconds': record.watch_duration_seconds,
        'view_counted': record.view_counted,
    })
