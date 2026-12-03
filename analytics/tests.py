import json
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Subscription
from analytics.models import WatchHistory
from analytics.services import get_creator_analytics
from feed.models import Comment, Interaction
from videos.models import Video

User = get_user_model()
FAKE_MP4 = b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + (b'\x00' * 256)


class AnalyticsTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_dir)
        self.override.enable()
        self.creator = User.objects.create_user(username='creator', password='StrongPass123!')
        self.viewer = User.objects.create_user(username='viewer', password='StrongPass123!')
        self.video = Video.objects.create(
            creator=self.creator,
            title='Analytics Video',
            video_file=SimpleUploadedFile('a.mp4', FAKE_MP4, content_type='video/mp4'),
            visibility=Video.VISIBILITY_PUBLIC,
            processing_status=Video.STATUS_READY,
        )

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_dir, ignore_errors=True)

    def test_view_counting_policy_and_creator_dashboard(self):
        self.client.force_login(self.viewer)

        # Short ping (< 5s) does not count a view
        self.client.post(
            reverse('videos:progress', args=[self.video.id]),
            data=json.dumps({'position': 2, 'delta': 2, 'completed': False}),
            content_type='application/json',
        )
        self.video.refresh_from_db()
        self.assertEqual(self.video.view_count, 0)

        # Cumulative >= 5s counts exactly 1 view
        self.client.post(
            reverse('videos:progress', args=[self.video.id]),
            data=json.dumps({'position': 7, 'delta': 5, 'completed': False}),
            content_type='application/json',
        )
        self.video.refresh_from_db()
        self.assertEqual(self.video.view_count, 1)

        # Subsequent progress on same record does not double-count
        self.client.post(
            reverse('videos:progress', args=[self.video.id]),
            data=json.dumps({'position': 20, 'delta': 10, 'completed': True}),
            content_type='application/json',
        )
        self.video.refresh_from_db()
        self.assertEqual(self.video.view_count, 1)

        Interaction.objects.create(user=self.viewer, video=self.video, interaction_type=Interaction.TYPE_LIKE)
        Comment.objects.create(video=self.video, author=self.viewer, body='Nice!')
        Subscription.objects.create(subscriber=self.viewer, creator=self.creator)

        metrics = get_creator_analytics(self.creator)
        self.assertEqual(metrics['total_views'], 1)
        self.assertEqual(metrics['total_watch_seconds'], 17)
        self.assertEqual(metrics['total_likes'], 1)
        self.assertEqual(metrics['total_comments'], 1)
        self.assertEqual(metrics['total_subscribers'], 1)
