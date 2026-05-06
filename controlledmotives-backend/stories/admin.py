from django.contrib import admin
from .models import Story, StoryView

@admin.register(Story)
class StoryAdmin(admin.ModelAdmin):
    list_display = ['user', 'media_type', 'created_at', 'expires_at', 'is_active']
    list_filter = ['media_type', 'is_active']
    search_fields = ['user__username', 'caption']

@admin.register(StoryView)
class StoryViewAdmin(admin.ModelAdmin):
    list_display = ['story', 'viewer', 'viewed_at']