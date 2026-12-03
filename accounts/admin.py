from django.contrib import admin
from .models import Profile, Subscription, UserInterest


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'display_name', 'is_creator', 'created_at')
    search_fields = ('user__username', 'display_name')


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('subscriber', 'creator', 'created_at')
    search_fields = ('subscriber__username', 'creator__username')


@admin.register(UserInterest)
class UserInterestAdmin(admin.ModelAdmin):
    list_display = ('user', 'category', 'explicit_selected', 'score', 'updated_at')
    list_filter = ('explicit_selected', 'category')
