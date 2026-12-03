import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from feed.models import Category
from videos.models import Video

User = get_user_model()

FAKE_MP4_BYTES = b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom' + (b'\x00' * 1024)


class VideoTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_dir)
        self.override.enable()
        self.creator = User.objects.create_user(username='creator', password='StrongPass123!')
        self.viewer = User.objects.create_user(username='viewer', password='StrongPass123!')
        self.category = Category.objects.create(name='Programming')

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_dir, ignore_errors=True)

    def test_upload_validation_rejects_fake_extension(self):
        self.client.force_login(self.creator)
        bad_file = SimpleUploadedFile('clip.mp4', b'plain text masquerading as mp4', content_type='video/mp4')
        resp = self.client.post(
            reverse('videos:upload'),
            {
                'title': 'Bad Video',
                'description': 'Invalid',
                'category': self.category.id,
                'video_file': bad_file,
                'visibility': Video.VISIBILITY_PUBLIC,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(
            resp.context['form'],
            'video_file',
            'File content does not match a supported video format.',
        )

    def test_upload_and_byte_range_streaming_and_permissions(self):
        self.client.force_login(self.creator)
        mp4 = SimpleUploadedFile('sample.mp4', FAKE_MP4_BYTES, content_type='video/mp4')
        resp = self.client.post(
            reverse('videos:upload'),
            {
                'title': 'Private Clip',
                'description': 'Test',
                'category': self.category.id,
                'video_file': mp4,
                'visibility': Video.VISIBILITY_PRIVATE,
            },
        )
        video = Video.objects.get(title='Private Clip')
        self.assertRedirects(resp, reverse('videos:detail', args=[video.id]))

        # Non-owner cannot view or stream private video
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(reverse('videos:detail', args=[video.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse('videos:stream', args=[video.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse('videos:edit', args=[video.id])).status_code, 403)
        self.assertEqual(self.client.post(reverse('videos:delete', args=[video.id])).status_code, 403)

        # Owner can stream with HTTP 206 Partial Content
        self.client.force_login(self.creator)
        range_resp = self.client.get(
            reverse('videos:stream', args=[video.id]),
            HTTP_RANGE='bytes=0-15',
        )
        self.assertEqual(range_resp.status_code, 206)
        self.assertEqual(range_resp['Accept-Ranges'], 'bytes')
        self.assertEqual(range_resp['Content-Length'], '16')
        self.assertEqual(range_resp['Content-Range'], f'bytes 0-15/{len(FAKE_MP4_BYTES)}')
        body = b''.join(range_resp.streaming_content)
        self.assertEqual(body, FAKE_MP4_BYTES[:16])

        # Invalid range returns 416
        bad_range = self.client.get(
            reverse('videos:stream', args=[video.id]),
            HTTP_RANGE='bytes=999999-1000000',
        )
        self.assertEqual(bad_range.status_code, 416)
