import io

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from accounts.models import Profile, Subscription

User = get_user_model()


def _make_png_bytes():
    buf = io.BytesIO()
    Image.new('RGB', (16, 16), color=(50, 120, 200)).save(buf, format='PNG')
    return buf.getvalue()


class AccountsTests(TestCase):
    def test_registration_creates_profile_and_logs_in(self):
        resp = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'alice',
                'email': 'alice@example.com',
                'display_name': 'Alice Dev',
                'password1': 'StrongPass123!',
                'password2': 'StrongPass123!',
            },
        )
        self.assertRedirects(resp, reverse('accounts:interests'))
        user = User.objects.get(username='alice')
        self.assertTrue(Profile.objects.filter(user=user, display_name='Alice Dev').exists())

    def test_profile_edit_and_avatar_validation(self):
        user = User.objects.create_user(username='bob', email='bob@example.com', password='StrongPass123!')
        self.client.force_login(user)

        bad_avatar = SimpleUploadedFile('evil.png', b'not-an-image', content_type='image/png')
        resp = self.client.post(
            reverse('accounts:edit_profile'),
            {'display_name': 'Bob', 'bio': 'Hello', 'avatar': bad_avatar},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context['form'].errors.get('avatar'))

        good_avatar = SimpleUploadedFile('avatar.png', _make_png_bytes(), content_type='image/png')
        resp = self.client.post(
            reverse('accounts:edit_profile'),
            {'display_name': 'Bob Updated', 'bio': 'Creator bio', 'avatar': good_avatar},
        )
        self.assertRedirects(resp, reverse('accounts:profile', args=['bob']))
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.display_name, 'Bob Updated')

    def test_subscribe_and_prevent_self_subscribe(self):
        alice = User.objects.create_user(username='alice', password='StrongPass123!')
        bob = User.objects.create_user(username='bob', password='StrongPass123!')
        self.client.force_login(alice)

        # Self-subscribe blocked
        resp = self.client.post(reverse('accounts:toggle_subscribe', args=['alice']))
        self.assertEqual(Subscription.objects.count(), 0)

        # Subscribe to bob
        resp = self.client.post(reverse('accounts:toggle_subscribe', args=['bob']))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Subscription.objects.filter(subscriber=alice, creator=bob).exists())

        # Unsubscribe
        self.client.post(reverse('accounts:toggle_subscribe', args=['bob']))
        self.assertFalse(Subscription.objects.filter(subscriber=alice, creator=bob).exists())
