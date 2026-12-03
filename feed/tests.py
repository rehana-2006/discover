import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from feed.models import Category, Comment, Interaction
from feed.recommendations import (
    decayed_weight,
    get_personalized_feed,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from videos.models import Video

User = get_user_model()
FAKE_MP4 = b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + (b'\x00' * 256)


class FeedAndRecommendationTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_dir)
        self.override.enable()

        self.creator1 = User.objects.create_user(username='c1', password='StrongPass123!')
        self.creator2 = User.objects.create_user(username='c2', password='StrongPass123!')
        self.viewer = User.objects.create_user(username='viewer', password='StrongPass123!')

        self.cat_prog = Category.objects.create(name='Programming')
        self.cat_game = Category.objects.create(name='Gaming')
        self.cat_cook = Category.objects.create(name='Cooking')

        self.v_prog = Video.objects.create(
            creator=self.creator1,
            title='Django Tutorial',
            category=self.cat_prog,
            video_file=SimpleUploadedFile('p.mp4', FAKE_MP4, content_type='video/mp4'),
            visibility=Video.VISIBILITY_PUBLIC,
            processing_status=Video.STATUS_READY,
            view_count=50,
        )
        self.v_game = Video.objects.create(
            creator=self.creator2,
            title='Speedrun Guide',
            category=self.cat_game,
            video_file=SimpleUploadedFile('g.mp4', FAKE_MP4, content_type='video/mp4'),
            visibility=Video.VISIBILITY_PUBLIC,
            processing_status=Video.STATUS_READY,
            view_count=50,
        )
        self.v_private = Video.objects.create(
            creator=self.creator1,
            title='Secret Draft',
            category=self.cat_prog,
            video_file=SimpleUploadedFile('s.mp4', FAKE_MP4, content_type='video/mp4'),
            visibility=Video.VISIBILITY_PRIVATE,
            processing_status=Video.STATUS_READY,
        )

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_dir, ignore_errors=True)

    def test_likes_dislikes_saves_and_comments(self):
        self.client.force_login(self.viewer)

        # Like
        resp = self.client.post(reverse('feed:interact', args=[self.v_prog.id, 'like']))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['like_count'], 1)

        # Dislike clears like
        resp = self.client.post(reverse('feed:interact', args=[self.v_prog.id, 'dislike']))
        self.assertEqual(resp.json()['like_count'], 0)
        self.assertEqual(resp.json()['dislike_count'], 1)

        # Comment & reply
        self.client.post(reverse('feed:add_comment', args=[self.v_prog.id]), {'body': 'Great video!'})
        parent = Comment.objects.get(video=self.v_prog, parent__isnull=True)
        self.client.post(
            reverse('feed:add_comment', args=[self.v_prog.id]),
            {'body': 'Thanks!', 'parent_id': parent.id},
        )
        self.assertEqual(parent.replies.count(), 1)

    def test_search_excludes_private_videos(self):
        resp = self.client.get(reverse('feed:search'), {'q': 'Secret'})
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn(self.v_private, resp.context['videos'])

        resp2 = self.client.get(reverse('feed:search'), {'q': 'Django'})
        self.assertIn(self.v_prog, resp2.context['videos'])

    def test_recommendation_personalization_and_negative_filtering(self):
        # Viewer likes programming video, dislikes gaming video
        v_prog2 = Video.objects.create(
            creator=self.creator2,
            title='Python Tips',
            category=self.cat_prog,
            video_file=SimpleUploadedFile('p2.mp4', FAKE_MP4, content_type='video/mp4'),
            visibility=Video.VISIBILITY_PUBLIC,
            processing_status=Video.STATUS_READY,
            view_count=10,
        )
        Interaction.objects.create(user=self.viewer, video=self.v_prog, interaction_type=Interaction.TYPE_LIKE)
        Interaction.objects.create(user=self.viewer, video=self.v_game, interaction_type=Interaction.TYPE_NOT_INTERESTED)

        feed_videos = get_personalized_feed(self.viewer, limit=10)
        self.assertIn(v_prog2, feed_videos)
        self.assertNotIn(self.v_game, feed_videos)
        self.assertNotIn(self.v_private, feed_videos)

    def test_time_decay_and_offline_metrics(self):
        now = timezone.now()
        recent_w = decayed_weight(10.0, now - timedelta(days=1), now=now)
        old_w = decayed_weight(10.0, now - timedelta(days=30), now=now)
        self.assertGreater(recent_w, old_w)

        self.assertAlmostEqual(precision_at_k([1, 2, 3], {1, 3}, k=3), 2 / 3)
        self.assertAlmostEqual(recall_at_k([1, 2, 3], {1, 3, 4}, k=3), 2 / 3)
        self.assertGreater(ndcg_at_k([1, 2, 3], {1}, k=3), ndcg_at_k([2, 3, 1], {1}, k=3))
