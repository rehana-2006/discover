from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

from feed.models import Category
from .models import Profile

User = get_user_model()

ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}


def validate_image_upload(uploaded_file):
    """Verify uploaded image size and actual image header via Pillow."""
    if not uploaded_file:
        return uploaded_file
    max_size = getattr(settings, 'MAX_IMAGE_UPLOAD_SIZE', 5 * 1024 * 1024)
    if uploaded_file.size > max_size:
        raise ValidationError(
            f'Image file size must be under {max_size // (1024 * 1024)} MB.'
        )
    try:
        img = Image.open(uploaded_file)
        img.verify()
        if img.format not in ALLOWED_IMAGE_FORMATS:
            raise ValidationError(
                'Unsupported image format. Allowed formats: JPEG, PNG, WEBP, GIF.'
            )
    except (UnidentifiedImageError, OSError):
        raise ValidationError('The uploaded file is not a valid image.')
    finally:
        uploaded_file.seek(0)
    return uploaded_file


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)
    display_name = forms.CharField(max_length=80, required=False)

    class Meta:
        model = User
        fields = ('username', 'email', 'display_name')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
            display_name = self.cleaned_data.get('display_name', '').strip()
            profile, _ = Profile.objects.get_or_create(user=user)
            if display_name:
                profile.display_name = display_name
                profile.save(update_fields=['display_name'])
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ('display_name', 'bio', 'avatar', 'website')
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
        }

    def clean_avatar(self):
        return validate_image_upload(self.cleaned_data.get('avatar'))


class InterestSelectionForm(forms.Form):
    categories = forms.ModelMultipleChoiceField(
        queryset=Category.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )


class AccountSettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError('This email is already in use by another account.')
        return email
