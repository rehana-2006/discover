from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .models import WatchHistory
from .services import get_creator_analytics


@login_required
def creator_dashboard_view(request):
    metrics = get_creator_analytics(request.user)
    return render(
        request,
        'analytics/creator_dashboard.html',
        {
            'metrics': metrics,
            'active_nav': 'analytics',
        },
    )


@login_required
def watch_history_view(request):
    history = (
        WatchHistory.objects.filter(user=request.user, video__is_removed=False)
        .select_related('video', 'video__creator', 'video__creator__profile', 'video__category')
        .order_by('-updated_at')[:50]
    )
    return render(
        request,
        'analytics/watch_history.html',
        {
            'history': history,
            'active_nav': 'history',
        },
    )


@login_required
@require_POST
def clear_watch_history_view(request):
    WatchHistory.objects.filter(user=request.user).delete()
    messages.success(request, 'Watch history cleared.')
    return redirect('analytics:watch_history')
