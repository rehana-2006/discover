from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from feed.models import Category, Notification
from videos.models import Video
from .forms import (
    AccountSettingsForm,
    InterestSelectionForm,
    ProfileForm,
    RegistrationForm,
)
from .models import Profile, Subscription, UserInterest

User = get_user_model()


def register_view(request):
    if request.user.is_authenticated:
        return redirect('feed:home')
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Welcome to DiscoverPlatform! Pick a few interests to personalize your feed.')
            return redirect('accounts:interests')
    else:
        form = RegistrationForm()
    return render(request, 'accounts/register.html', {'form': form})


def profile_view(request, username):
    creator = get_object_or_404(User, username=username)
    profile, _ = Profile.objects.get_or_create(
        user=creator,
        defaults={'display_name': creator.username},
    )
    is_owner = request.user.is_authenticated and request.user == creator
    videos_qs = Video.objects.filter(creator=creator, is_removed=False).select_related('category')
    if not is_owner:
        videos_qs = videos_qs.filter(
            visibility=Video.VISIBILITY_PUBLIC,
            processing_status=Video.STATUS_READY,
        )
    subscriber_count = Subscription.objects.filter(creator=creator).count()
    is_subscribed = (
        request.user.is_authenticated
        and not is_owner
        and Subscription.objects.filter(subscriber=request.user, creator=creator).exists()
    )
    return render(
        request,
        'accounts/profile.html',
        {
            'creator': creator,
            'profile': profile,
            'videos': videos_qs,
            'subscriber_count': subscriber_count,
            'is_subscribed': is_subscribed,
            'is_owner': is_owner,
        },
    )


@login_required
def edit_profile_view(request):
    profile, _ = Profile.objects.get_or_create(
        user=request.user,
        defaults={'display_name': request.user.username},
    )
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('accounts:profile', username=request.user.username)
    else:
        form = ProfileForm(instance=profile)
    return render(request, 'accounts/edit_profile.html', {'form': form, 'profile': profile})


@login_required
def select_interests_view(request):
    existing_ids = list(
        UserInterest.objects.filter(
            user=request.user,
            explicit_selected=True,
        ).values_list('category_id', flat=True)
    )
    if request.method == 'POST':
        form = InterestSelectionForm(request.POST)
        if form.is_valid():
            selected = set(form.cleaned_data['categories'].values_list('id', flat=True))
            for cat in Category.objects.all():
                if cat.id in selected:
                    interest, created = UserInterest.objects.get_or_create(
                        user=request.user,
                        category=cat,
                        defaults={'explicit_selected': True, 'score': 10.0},
                    )
                    if not created:
                        interest.explicit_selected = True
                        interest.score = max(interest.score, 10.0)
                        interest.save(update_fields=['explicit_selected', 'score', 'updated_at'])
                else:
                    UserInterest.objects.filter(
                        user=request.user,
                        category=cat,
                        explicit_selected=True,
                    ).update(explicit_selected=False)
            messages.success(request, 'Your interests have been saved.')
            return redirect('feed:home')
    else:
        form = InterestSelectionForm(initial={'categories': existing_ids})
    return render(request, 'accounts/interests.html', {'form': form})


@login_required
def account_settings_view(request):
    if request.method == 'POST':
        form = AccountSettingsForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Account settings updated.')
            return redirect('accounts:settings')
    else:
        form = AccountSettingsForm(instance=request.user)
    return render(request, 'accounts/settings.html', {'form': form})


@login_required
@require_POST
def toggle_subscribe_view(request, username):
    creator = get_object_or_404(User, username=username)
    if creator == request.user:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'error': 'You cannot subscribe to yourself.'}, status=400)
        messages.error(request, 'You cannot subscribe to yourself.')
        return redirect('accounts:profile', username=username)

    existing = Subscription.objects.filter(subscriber=request.user, creator=creator)
    if existing.exists():
        existing.delete()
        subscribed = False
    else:
        try:
            Subscription.objects.create(subscriber=request.user, creator=creator)
            subscribed = True
            Notification.objects.create(
                recipient=creator,
                actor=request.user,
                notification_type=Notification.TYPE_SUBSCRIPTION,
                message=f'{request.user.username} subscribed to your channel.',
                target_url=f'/accounts/channel/{request.user.username}/',
            )
        except IntegrityError:
            subscribed = True

    subscriber_count = Subscription.objects.filter(creator=creator).count()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'subscribed': subscribed,
            'subscriber_count': subscriber_count,
        })
    return redirect('accounts:profile', username=username)
