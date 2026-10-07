from rest_framework import serializers
from .models import Story, StoryView


class StorySerializer(serializers.ModelSerializer):
    username     = serializers.CharField(source='user.username', read_only=True)
    media_url    = serializers.SerializerMethodField()
    views_count  = serializers.SerializerMethodField()
    viewed_by_me = serializers.SerializerMethodField()

    class Meta:
        model  = Story
        fields = [
            'id', 'username', 'media_url', 'media_type', 'caption',
            'caption_x', 'caption_y',
            'music_title', 'music_artist', 'music_url', 'music_art',
            'music_start_time', 'music_duration', 'story_duration',
            'music_lyrics_url',
            'created_at', 'expires_at', 'views_count', 'viewed_by_me',
        ]

    def get_media_url(self, obj):
        request = self.context.get('request')
        if not obj.media:
            return None
        url = obj.media.url
        if url.startswith('http'):
            return url
        return request.build_absolute_uri(url) if request else url

    def get_views_count(self, obj):
        return obj.views.count()

    def get_viewed_by_me(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        return obj.views.filter(viewer=request.user).exists()


class StoryViewerSerializer(serializers.ModelSerializer):
    username        = serializers.CharField(source='viewer.username', read_only=True)
    profile_picture = serializers.SerializerMethodField()
    is_verified     = serializers.BooleanField(source='viewer.is_verified', read_only=True)

    class Meta:
        model  = StoryView
        # ASSUMPTION — field is named `viewed_at`. If your StoryView model
        # calls it `created_at` (or something else), rename here.
        fields = ['id', 'username', 'profile_picture', 'is_verified', 'viewed_at']

    def get_profile_picture(self, obj):
        request = self.context.get('request')
        user = obj.viewer
        try:
            if hasattr(user, 'artist') and user.artist.profile_picture:
                url = user.artist.profile_picture.url
                return request.build_absolute_uri(url) if request else url
        except Exception:
            pass
        return getattr(user, 'profile_image_url', None)


class StoryUploadSerializer(serializers.ModelSerializer):
    music_title      = serializers.CharField(max_length=200, required=False, allow_blank=True)
    music_artist     = serializers.CharField(max_length=200, required=False, allow_blank=True)
    # CharField, not URLField — iTunes/Genius URLs can trip strict URL validation.
    music_url        = serializers.CharField(max_length=500, required=False, allow_blank=True)
    music_art        = serializers.CharField(max_length=500, required=False, allow_blank=True)
    music_lyrics_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    music_start_time = serializers.FloatField(required=False, default=0)
    music_duration   = serializers.IntegerField(required=False, default=15)
    story_duration   = serializers.FloatField(required=False, default=9)

    # Caption position as fractions of the story (0–1), centre of the caption.
    # Declared explicitly so the range is enforced on input.
    caption_x = serializers.FloatField(required=False, allow_null=True, min_value=0, max_value=1)
    caption_y = serializers.FloatField(required=False, allow_null=True, min_value=0, max_value=1)

    class Meta:
        model  = Story
        fields = [
            'media', 'media_type', 'caption', 'caption_x', 'caption_y',
            'music_title', 'music_artist', 'music_url', 'music_art',
            'music_lyrics_url',
            'music_start_time', 'music_duration', 'story_duration',
        ]

    def validate(self, attrs):
        # Position only makes sense as a pair.
        if (attrs.get('caption_x') is None) != (attrs.get('caption_y') is None):
            raise serializers.ValidationError(
                "caption_x and caption_y must be sent together."
            )
        return attrs