from django import forms

from .models import Comment, ContentReport


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ('body',)


class ContentReportForm(forms.ModelForm):
    class Meta:
        model = ContentReport
        fields = ('reason', 'details')
