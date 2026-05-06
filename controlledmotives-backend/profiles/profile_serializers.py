from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from .models import Artist, Profile

User = get_user_model()


class ProfileMeSerializer(serializers.ModelSerializer):
    bio = serializers.SerializerMethodField()
    profile_picture = serializers.SerializerMethodField()
    artist_types = serializers.SerializerMethodField()
    medium = serializers.SerializerMethodField()
    blockchain_address = serializers.SerializerMethodField()
    blockchain_network = serializers.SerializerMethodField()
    instagram = serializers.SerializerMethodField()
    website = serializers.SerializerMethodField()
    twitter = serializers.SerializerMethodField()
    is_artist = serializers.BooleanField(read_only=True)
    followers_count = serializers.SerializerMethodField()  # 👈 add
    following_count = serializers.SerializerMethodField()  # 👈 add

    class Meta:
        model = User
        fields = [
            'id', 'first_name', 'last_name', 'username', 'email',
            'is_artist',
            'bio', 'profile_picture',
            'artist_types', 'medium',
            'blockchain_address', 'blockchain_network',
            'instagram', 'website', 'twitter',
            'followers_count', 'following_count',  # 👈 add
        ]

    def _artist(self, obj):
        return getattr(obj, 'artist', None)

    def _profile(self, obj):
        return getattr(obj, 'profile', None)

    def get_bio(self, obj):
        a = self._artist(obj)
        p = self._profile(obj)
        if a and a.bio:
            return a.bio
        return p.bio if p else ''

    def get_profile_picture(self, obj):
        a = self._artist(obj)
        if a and a.profile_picture:
            request = self.context.get('request')
            return request.build_absolute_uri(a.profile_picture.url) if request else a.profile_picture.url
        p = self._profile(obj)
        if p and p.profile_picture:
            request = self.context.get('request')
            return request.build_absolute_uri(p.profile_picture.url) if request else p.profile_picture.url
        return None

    def get_artist_types(self, obj):
        a = self._artist(obj)
        if not a:
            return []
        raw = getattr(a, 'artist_types', None)
        if raw is None:
            return []
        if isinstance(raw, list):
            return raw
        return [t.strip() for t in raw.split(',') if t.strip()]

    def get_medium(self, obj):
        a = self._artist(obj)
        return a.medium if a else 'painting'

    def get_blockchain_address(self, obj):
        a = self._artist(obj)
        return a.blockchain_address if a else ''

    def get_blockchain_network(self, obj):
        a = self._artist(obj)
        return getattr(a, 'blockchain_network', 'Ethereum') if a else 'Ethereum'

    def get_instagram(self, obj):
        a = self._artist(obj)
        return getattr(a, 'instagram', '') if a else ''

    def get_website(self, obj):
        a = self._artist(obj)
        return getattr(a, 'website', '') if a else ''

    def get_twitter(self, obj):
        a = self._artist(obj)
        return getattr(a, 'twitter', '') if a else ''

    def get_followers_count(self, obj):      # 👈 add
        return obj.followers.count()

    def get_following_count(self, obj):      # 👈 add
        return obj.following.count()

class ProfileUpdateSerializer(serializers.Serializer):
    """
    Write serializer — accepts the full form payload, updates
    CustomUser + Artist + Profile in one shot.
    """
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    username = serializers.CharField(max_length=150)
    bio = serializers.CharField(allow_blank=True, required=False)
    medium = serializers.ChoiceField(
        choices=['painting', 'photography', 'drawing', 'mixed'],
        required=False)
    artist_types = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list)
    blockchain_address = serializers.CharField(allow_blank=True, required=False)
    blockchain_network = serializers.CharField(allow_blank=True, required=False)
    instagram = serializers.CharField(allow_blank=True, required=False)
    website = serializers.CharField(allow_blank=True, required=False)
    twitter = serializers.CharField(allow_blank=True, required=False)
    profile_picture = serializers.ImageField(required=False)

    def validate_username(self, value):
        user = self.context['request'].user
        if User.objects.exclude(pk=user.pk).filter(username=value).exists():
            raise serializers.ValidationError('That username is already taken.')
        return value

    def validate_blockchain_address(self, value):
        import re
        if value and not re.match(r'^0x[a-fA-F0-9]{40}$', value):
            raise serializers.ValidationError('Must be a valid Ethereum-style address (0x…).')
        return value

    def validate_website(self, value):
        if value and not value.startswith(('http://', 'https://')):
            raise serializers.ValidationError('Must start with http:// or https://')
        return value

    def save(self):
        user = self.context['request'].user
        data = self.validated_data

        # ── Update CustomUser ──────────────────────────────────
        user.first_name = data.get('first_name', user.first_name)
        user.last_name = data.get('last_name', user.last_name)
        user.username = data.get('username', user.username)
        user.save(update_fields=['first_name', 'last_name', 'username'])

        # ── Update or create Artist ────────────────────────────
        artist, _ = Artist.objects.get_or_create(user=user)

        artist.bio = data.get('bio', artist.bio or '')
        artist.medium = data.get('medium', artist.medium)
        artist.blockchain_address = data.get('blockchain_address', artist.blockchain_address or '')

        # Store artist_types — as JSON if field supports it, else comma-sep
        artist_types = data.get('artist_types', [])
        if hasattr(artist, 'artist_types'):
            artist.artist_types = artist_types

        # Social fields (add to Artist model if missing — see notes)
        for field in ('instagram', 'website', 'twitter', 'blockchain_network'):
            if field in data and hasattr(artist, field):
                setattr(artist, field, data[field])

        if 'profile_picture' in data:
            artist.profile_picture = data['profile_picture']

        artist.save()

        # ── Update Profile if it exists ────────────────────────
        profile = getattr(user, 'profile', None)
        if profile:
            if 'bio' in data:
                profile.bio = data['bio']
            if 'profile_picture' in data:
                profile.profile_picture = data['profile_picture']
            profile.save()

        return user


class ChangeEmailSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        user = self.context['request'].user
        if User.objects.exclude(pk=user.pk).filter(email=value).exists():
            raise serializers.ValidationError('That email is already in use.')
        return value

    def save(self):
        user = self.context['request'].user
        user.email = self.validated_data['email']
        user.save(update_fields=['email'])
        return user


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, validators=[validate_password])

    def validate_old_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError('Current password is incorrect.')
        return value

    def save(self):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user