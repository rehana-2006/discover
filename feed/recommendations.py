import math
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import Subscription, UserInterest
from analytics.models import WatchHistory
from feed.models import Interaction
from videos.models import Video

SIGNAL_WEIGHTS = {
    Interaction.TYPE_LIKE: 5.0,
    Interaction.TYPE_SAVE: 7.0,
    Interaction.TYPE_SHARE: 6.0,
    Interaction.TYPE_SKIP: -4.0,
    Interaction.TYPE_DISLIKE: -6.0,
    Interaction.TYPE_NOT_INTERESTED: -10.0,
}

COMPLETED_WATCH_WEIGHT = 5.0
EXPLICIT_INTEREST_WEIGHT = 10.0
SUBSCRIPTION_CREATOR_WEIGHT = 8.0
DEFAULT_DECAY_RATE = 0.05


def decayed_weight(weight, timestamp, now=None, decay_rate=DEFAULT_DECAY_RATE):
    """Apply exponential time decay so older activity has less influence."""
    now = now or timezone.now()
    age_seconds = max(0.0, (now - timestamp).total_seconds())
    age_days = age_seconds / 86400.0
    return weight * math.exp(-decay_rate * age_days)


def _normalize_scores(raw_map):
    if not raw_map:
        return {}
    max_abs = max(abs(v) for v in raw_map.values()) or 1.0
    return {k: v / max_abs for k, v in raw_map.items()}


def build_user_interest_profile(user, now=None):
    """Compute normalized category and creator interest maps for a user."""
    if not user or not user.is_authenticated:
        return {'categories': {}, 'creators': {}, 'excluded_video_ids': set()}

    now = now or timezone.now()
    cat_scores = defaultdict(float)
    creator_scores = defaultdict(float)
    excluded_video_ids = set()

    for interest in UserInterest.objects.filter(user=user):
        if interest.explicit_selected:
            cat_scores[interest.category_id] += EXPLICIT_INTEREST_WEIGHT

    for sub in Subscription.objects.filter(subscriber=user):
        creator_scores[sub.creator_id] += SUBSCRIPTION_CREATOR_WEIGHT

    interactions = (
        Interaction.objects.filter(user=user)
        .select_related('video')
        .order_by('-created_at')[:300]
    )
    for inter in interactions:
        w = SIGNAL_WEIGHTS.get(inter.interaction_type, 0.0)
        dw = decayed_weight(w, inter.created_at, now=now)
        if inter.video.category_id:
            cat_scores[inter.video.category_id] += dw
        creator_scores[inter.video.creator_id] += dw * 0.6
        if inter.interaction_type in (Interaction.TYPE_DISLIKE, Interaction.TYPE_NOT_INTERESTED):
            excluded_video_ids.add(inter.video_id)

    watches = (
        WatchHistory.objects.filter(user=user)
        .select_related('video')
        .order_by('-updated_at')[:200]
    )
    for wh in watches:
        if wh.completed:
            dw = decayed_weight(COMPLETED_WATCH_WEIGHT, wh.updated_at, now=now)
            if wh.video.category_id:
                cat_scores[wh.video.category_id] += dw
            creator_scores[wh.video.creator_id] += dw * 0.5
            excluded_video_ids.add(wh.video_id)

    return {
        'categories': _normalize_scores(cat_scores),
        'creators': _normalize_scores(creator_scores),
        'excluded_video_ids': excluded_video_ids,
    }


def _compute_collaborative_boosts(user, candidate_ids):
    """Find overlapping users who liked/saved the same videos and boost their other likes."""
    if not user or not user.is_authenticated or not candidate_ids:
        return {}

    user_positive_videos = list(
        Interaction.objects.filter(
            user=user,
            interaction_type__in=[Interaction.TYPE_LIKE, Interaction.TYPE_SAVE],
        ).values_list('video_id', flat=True)[:50]
    )
    if not user_positive_videos:
        return {}

    similar_users = (
        Interaction.objects.filter(
            video_id__in=user_positive_videos,
            interaction_type__in=[Interaction.TYPE_LIKE, Interaction.TYPE_SAVE],
        )
        .exclude(user=user)
        .values('user_id')
        .annotate(overlap=Count('video_id'))
        .order_by('-overlap')[:25]
    )
    similar_user_ids = [row['user_id'] for row in similar_users]
    if not similar_user_ids:
        return {}

    peer_hits = (
        Interaction.objects.filter(
            user_id__in=similar_user_ids,
            video_id__in=candidate_ids,
            interaction_type__in=[Interaction.TYPE_LIKE, Interaction.TYPE_SAVE],
        )
        .values('video_id')
        .annotate(cnt=Count('user_id', distinct=True))
    )
    max_hits = max((row['cnt'] for row in peer_hits), default=1) or 1
    return {row['video_id']: row['cnt'] / max_hits for row in peer_hits}


def generate_candidates(user, profile, limit=120):
    """Gather a bounded set of eligible public, ready videos."""
    base_qs = Video.objects.filter(
        visibility=Video.VISIBILITY_PUBLIC,
        processing_status=Video.STATUS_READY,
        is_removed=False,
    ).select_related('creator', 'creator__profile', 'category')

    if user and user.is_authenticated:
        base_qs = base_qs.exclude(creator=user)
        if profile['excluded_video_ids']:
            base_qs = base_qs.exclude(id__in=profile['excluded_video_ids'])

    candidates_by_id = {}

    top_cat_ids = [
        cid for cid, score in sorted(
            profile['categories'].items(), key=lambda x: x[1], reverse=True
        )[:5]
        if score > 0
    ]
    if top_cat_ids:
        for v in base_qs.filter(category_id__in=top_cat_ids)[:40]:
            candidates_by_id[v.id] = v

    top_creator_ids = [
        uid for uid, score in sorted(
            profile['creators'].items(), key=lambda x: x[1], reverse=True
        )[:5]
        if score > 0
    ]
    if top_creator_ids:
        for v in base_qs.filter(creator_id__in=top_creator_ids)[:30]:
            candidates_by_id[v.id] = v

    for v in base_qs.order_by('-view_count', '-published_at')[:30]:
        candidates_by_id.setdefault(v.id, v)

    for v in base_qs.order_by('-published_at')[:30]:
        candidates_by_id.setdefault(v.id, v)

    return list(candidates_by_id.values())[:limit]


def diversify_feed(scored_items, limit=24):
    """Re-rank scored (score, video) pairs to avoid consecutive same-category/creator runs."""
    pool = list(scored_items)
    result = []
    last_cat = None
    last_creator = None

    while pool and len(result) < limit:
        chosen_idx = 0
        for idx, (_, video) in enumerate(pool[:10]):
            same_cat = video.category_id is not None and video.category_id == last_cat
            same_creator = video.creator_id == last_creator
            if not same_cat and not same_creator:
                chosen_idx = idx
                break
        _, chosen_video = pool.pop(chosen_idx)
        result.append(chosen_video)
        last_cat = chosen_video.category_id
        last_creator = chosen_video.creator_id

    return result


def get_personalized_feed(user, limit=24, category_slug=None):
    """Run the full 8-stage recommendation pipeline and return ranked Video objects."""
    now = timezone.now()
    profile = build_user_interest_profile(user, now=now)
    candidates = generate_candidates(user, profile)

    if category_slug:
        candidates = [c for c in candidates if c.category and c.category.slug == category_slug]

    if not candidates:
        return []

    candidate_ids = [v.id for v in candidates]
    collab_boosts = _compute_collaborative_boosts(user, candidate_ids)

    like_counts = dict(
        Interaction.objects.filter(
            video_id__in=candidate_ids,
            interaction_type=Interaction.TYPE_LIKE,
        )
        .values('video_id')
        .annotate(c=Count('id'))
        .values_list('video_id', 'c')
    )
    max_views = max((v.view_count for v in candidates), default=1) or 1

    scored = []
    for video in candidates:
        cat_score = profile['categories'].get(video.category_id, 0.0)
        creator_score = profile['creators'].get(video.creator_id, 0.0)

        ref_time = video.published_at or video.created_at
        age_days = max(0.0, (now - ref_time).total_seconds() / 86400.0)
        freshness = math.exp(-0.08 * age_days)

        likes = like_counts.get(video.id, 0)
        engagement_quality = min(1.0, likes / max(1, video.view_count + 5))
        popularity = math.log1p(video.view_count) / math.log1p(max_views) if max_views > 0 else 0.0
        exploration = 1.0 if (cat_score == 0.0 and creator_score == 0.0) else 0.2
        collab = collab_boosts.get(video.id, 0.0)

        total_score = (
            0.30 * cat_score
            + 0.20 * creator_score
            + 0.15 * freshness
            + 0.15 * engagement_quality
            + 0.10 * popularity
            + 0.10 * exploration
            + 0.15 * collab
        )
        scored.append((total_score, video))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return diversify_feed(scored, limit=limit)


# Offline evaluation metrics (Stage 8.9)
def precision_at_k(recommended_ids, relevant_ids, k=10):
    if k <= 0:
        return 0.0
    top_k = recommended_ids[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for vid in top_k if vid in relevant_ids)
    return hits / len(top_k)


def recall_at_k(recommended_ids, relevant_ids, k=10):
    if not relevant_ids or k <= 0:
        return 0.0
    top_k = recommended_ids[:k]
    hits = sum(1 for vid in top_k if vid in relevant_ids)
    return hits / len(relevant_ids)


def ndcg_at_k(recommended_ids, relevant_ids, k=10):
    if not relevant_ids or k <= 0:
        return 0.0
    top_k = recommended_ids[:k]
    dcg = sum(
        (1.0 / math.log2(idx + 2))
        for idx, vid in enumerate(top_k)
        if vid in relevant_ids
    )
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(idx + 2) for idx in range(ideal_hits))
    return dcg / idcg if idcg > 0 else 0.0
