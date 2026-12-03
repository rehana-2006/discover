from django import forms

from accounts.forms import validate_image_upload
from .models import Video
from .processing import validate_video_file_header


class VideoUploadForm(forms.ModelForm):
    class Meta:
        model = Video
        fields = ('title', 'description', 'category', 'video_file', 'thumbnail', 'visibility')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
        }

    def clean_video_file(self):
        return validate_video_file_header(self.cleaned_data.get('video_file'))

    def clean_thumbnail(self):
        return validate_image_upload(self.cleaned_data.get('thumbnail'))


class VideoEditForm(forms.ModelForm):
    class Meta:
        model = Video
        fields = ('title', 'description', 'category', 'thumbnail', 'visibility')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
        }

    def clean_thumbnail(self):
        return validate_image_upload(self.cleaned_data.get('thumbnail'))
