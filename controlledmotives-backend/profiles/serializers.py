import re

from django.contrib.auth import authenticate, get_user_model
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import (
    AbstractArtwork, AestheticMoment, ArtCategory, ArtGallery, Artist, Artwork,
    AssetProvenance, BlockchainWallet, CHANNEL_CHOICES, CinematographyGallery,
    ConceptualMixedMedia, CustomUser, Deposit, DrawingArtwork, EthereumTransaction,
    FashionArt, Feedback, FiatWallet, FineArt, GalleryArtist, KIND_CHOICES, Like,
    Notification, Painting, PhotographyContent, Post, PostImage, Profile,
    ProvenanceEvent, SubscriptionPlan, ThriftStoreItem, UserSettings,
    UserSubscription, VirtualInteractiveArt, InvitationRequest, Invitation,
)

User = get_user_model()


class EmailOrUsernameTokenObtainPairSerializer(TokenObtainPairSerializer):
    username_field = "username"

    def validate(self, attrs):
        login = attrs.get("username")
        password = attrs.get("password")

        # Allow email OR username
        if login and "@" in login:
            try:
                user = User.objects.get(email__iexact=login)
                username = user.username
            except User.DoesNotExist:
                username = login
        else:
            username = login

        user = authenticate(
            request=self.context.get("request"),
            username=username,
            password=password,
        )

        if not user:
            raise serializers.ValidationError(
                {"detail": "Incorrect username/email or password."}
            )

        refresh = self.get_token(user)

        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
        }


# ── URL helper ─────────────────────────────────────────────────────────────
# Calls file_field.url which delegates to MediaStorage.url()
# In production → presigned Backblaze B2 URL (1-hour expiry)
# In development → local /media/ path resolved by request

def get_file_url(file_field, request=None):
    """
    Returns a usable URL for any FileField / ImageField.
    - If the storage backend is B2, .url() returns a presigned HTTPS URL.
    - If local, we optionally make it absolute using the request.
    """
    if not file_field:
        return None
    try:
        url = file_field.url   # B2 presigned URL in production
        if url.startswith('http'):
            return url          # Already absolute — B2 path
        if request:
            return request.build_absolute_uri(url)
        return url
    except Exception:
        return None


# ── Auth / User ────────────────────────────────────────────────────────────

class CustomUserSerializer(serializers.ModelSerializer):
    wallet_address = serializers.SerializerMethodField()
    balance_eth = serializers.SerializerMethodField()
    profile_image_url = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = [
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'user_type',
            'gallery_name',
            'city',
            'website',
            'is_verified',
            'is_artist',
            'is_collector',
            'profile_image_url',
            'wallet_address',
            'plan',
            'balance_eth',
            'plan_expires_at',
            'google_id',
        ]
        read_only_fields = ['id', 'email', 'is_verified']
        extra_kwargs = {
            'google_id': {'write_only': True},
            'plan_expires_at': {'read_only': True},
        }

    def get_profile_image_url(self, obj):
        request = self.context.get('request')
        try:
            if hasattr(obj, 'artist') and obj.artist.profile_picture:
                return get_file_url(obj.artist.profile_picture, request)
        except Exception:
            pass
        try:
            if hasattr(obj, 'profile') and obj.profile.profile_picture:
                return get_file_url(obj.profile.profile_picture, request)
        except Exception:
            pass
        return None

    def get_wallet_address(self, obj):
        wallet = getattr(obj, "custodial_wallet", None)
        return wallet.address if wallet else None

    def get_balance_eth(self, obj):
        balance = getattr(obj, "wallet_balance", None)
        return float(balance.balance_eth) if balance else 0


class SignupSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})

    class Meta:
        model = CustomUser
        fields = ['username', 'email', 'password']
        extra_kwargs = {'email': {'required': True}}


class ArtistSignupSerializer(serializers.ModelSerializer):
    username = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True)
    email = serializers.EmailField(write_only=True)

    class Meta:
        model = Artist
        fields = ['username', 'password', 'email', 'bio', 'profile_picture', 'blockchain_address', 'category']

    def create(self, validated_data):
        username = validated_data.pop('username')
        password = validated_data.pop('password')
        email = validated_data.pop('email')

        user = CustomUser.objects.create_user(
            username=username,
            password=password,
            email=email,
            is_artist=False,
        )
        artist = Artist.objects.create(user=user, **validated_data)
        return artist


# ── Profile ────────────────────────────────────────────────────────────────

class GalleryArtistSerializer(serializers.ModelSerializer):
    """Serializes an artist on a gallery's roster — public-facing."""
    username = serializers.CharField(source='artist.username')
    user_type = serializers.CharField(source='artist.user_type')
    profile_picture = serializers.SerializerMethodField()
    bio = serializers.SerializerMethodField()
    medium = serializers.SerializerMethodField()
    category = serializers.SerializerMethodField()
    first_name = serializers.CharField(source='artist.first_name')
    last_name = serializers.CharField(source='artist.last_name')

    class Meta:
        model = GalleryArtist
        fields = [
            'id', 'username', 'user_type', 'first_name', 'last_name',
            'profile_picture', 'bio', 'medium', 'category', 'invited_at',
        ]

    def _artist_profile(self, obj):
        try:
            return obj.artist.artist  # OneToOne reverse
        except Exception:
            return None

    def get_profile_picture(self, obj):
        ap = self._artist_profile(obj)
        if ap and ap.profile_picture:
            request = self.context.get('request')
            url = ap.profile_picture.url
            return request.build_absolute_uri(url) if request else url
        return obj.artist.profile_image_url or None

    def get_bio(self, obj):
        ap = self._artist_profile(obj)
        return (ap.bio if ap else None) or ''

    def get_medium(self, obj):
        ap = self._artist_profile(obj)
        return ap.medium if ap else ''

    def get_category(self, obj):
        ap = self._artist_profile(obj)
        return ap.category if ap else ''


class GalleryInviteSerializer(serializers.ModelSerializer):
    """Serializes a pending invite from the artist's perspective."""
    gallery_name = serializers.CharField(source='gallery.gallery_name')
    username = serializers.CharField(source='gallery.username')
    city = serializers.CharField(source='gallery.city')

    class Meta:
        model = GalleryArtist
        fields = ['id', 'gallery_name', 'username', 'city', 'invited_at', 'status']


class ProfileSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)
    profile_picture = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = ['id', 'user', 'bio', 'profile_picture']

    def get_profile_picture(self, obj):
        return get_file_url(obj.profile_picture, self.context.get('request'))


# ── Artist ─────────────────────────────────────────────────────────────────

class ArtistSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)
    profile_picture = serializers.SerializerMethodField()

    class Meta:
        model = Artist
        fields = [
            'id', 'user', 'bio', 'profile_picture', 'category',
            'is_major', 'is_trending', 'medium', 'blockchain_address', 'created_at',
        ]

    def get_profile_picture(self, obj):
        return get_file_url(obj.profile_picture, self.context.get('request'))


# ── Mixin ──────────────────────────────────────────────────────────────────

class ImageURLMixin(serializers.ModelSerializer):
    """Adds a SerializerMethodField 'image' that returns the B2 presigned URL."""
    image = serializers.SerializerMethodField()

    def get_image(self, obj):
        return get_file_url(getattr(obj, 'image', None), self.context.get('request'))


# ── Artwork (main feed model) ──────────────────────────────────────────────

class ArtworkSerializer(serializers.ModelSerializer):
    """
    Main artwork serializer used by the React feed: artwork info, artist
    info, image URL, sale state, edition inventory, blockchain info and
    flower count.
    """

    artist = serializers.SerializerMethodField()
    artist_username = serializers.CharField(source='artist.username', read_only=True)
    image_url = serializers.SerializerMethodField()
    flower_count = serializers.SerializerMethodField()
    remaining_count = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    availability_label = serializers.SerializerMethodField()
    provenance_status = serializers.SerializerMethodField()

    class Meta:
        model = Artwork
        fields = [
            # core
            'id', 'title', 'description', 'image_url',
            # sale
            'price', 'is_for_sale', 'is_sold',
            # edition
            'edition_total', 'edition_sold', 'remaining_count',
            # status
            'availability_status', 'availability_label',
            # category
            'art_type', 'category',
            # platform
            'is_featured', 'is_trending', 'flower_count',
            # artist
            'artist', 'artist_username',
            # blockchain
            'blockchain', 'contract_address', 'mint_date',
            'nft_contract_address', 'nft_token_id', 'is_nft', 'nft_url',
            # dates
            'created_at', 'updated_at', 'provenance_status',
        ]
        read_only_fields = [
            'is_sold',
            'edition_sold',
            'remaining_count',
            'availability_status',
            'availability_label',
            'flower_count',
            'artist',
            'artist_username',
            'image_url',
        ]

    def get_image_url(self, obj):
        return get_file_url(obj.image, self.context.get('request'))

    def get_artist(self, obj):
        return {
            'username': obj.artist.username,
            'first_name': obj.artist.first_name,
            'last_name': obj.artist.last_name,
        }

    def get_provenance_status(self, obj):
        record = getattr(obj, 'provenance', None)
        return record.processing_status if record else 'pending'

    def get_flower_count(self, obj):
        try:
            return obj.flowers.count()
        except Exception:
            return 0

    def get_remaining_count(self, obj):
        if obj.edition_total is None:
            return None
        return max(obj.edition_total - obj.edition_sold, 0)

    def get_availability_status(self, obj):
        # Highest priority: completely sold
        if obj.is_sold:
            return 'sold'

        # Edition has no remaining copies
        if obj.edition_total is not None:
            remaining = obj.edition_total - obj.edition_sold
            if remaining <= 0:
                return 'sold'
            if obj.is_for_sale:
                return 'scarce' if remaining <= 2 else 'available'

        # Standard artwork for sale
        if obj.is_for_sale:
            return 'available'

        # Not actively for sale
        return 'inquiry'

    def get_availability_label(self, obj):
        status = self.get_availability_status(obj)
        if status == 'sold':
            return 'Sold'
        if status == 'scarce':
            remaining = obj.edition_total - obj.edition_sold
            return f'{remaining} remaining'
        if status == 'available':
            return 'Available'
        return 'By inquiry'


# ── ArtGallery ─────────────────────────────────────────────────────────────

class ArtGallerySerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    flower_count = serializers.SerializerMethodField()

    class Meta:
        model = ArtGallery
        fields = [
            'id', 'title', 'description', 'image_url',
            'price', 'is_tokenized', 'flower_count', 'created_at',
        ]

    def get_image_url(self, obj):
        return get_file_url(obj.image, self.context.get('request'))

    def get_flower_count(self, obj):
        # ArtGallery uses users_who_flowered (ManyToMany)
        try:
            return obj.users_who_flowered.count()
        except Exception:
            return 0


# ── FineArt ────────────────────────────────────────────────────────────────

class FineArtSerializer(ImageURLMixin):
    class Meta:
        model = FineArt
        fields = ['id', 'title', 'description', 'image', 'price', 'style', 'is_for_sale', 'created_at']


# ── Painting ───────────────────────────────────────────────────────────────

class PaintingSerializer(ImageURLMixin):
    class Meta:
        model = Painting
        fields = ['id', 'title', 'description', 'image', 'premiere_end_date']


# ── DrawingArtwork ─────────────────────────────────────────────────────────

class DrawingArtworkSerializer(ImageURLMixin):
    class Meta:
        model = DrawingArtwork
        fields = ['id', 'title', 'description', 'image', 'created_at']


# ── AbstractArtwork ────────────────────────────────────────────────────────

class AbstractArtworkSerializer(ImageURLMixin):
    class Meta:
        model = AbstractArtwork
        fields = ['id', 'title', 'description', 'image', 'created_at']


# ── ThriftStoreItem ────────────────────────────────────────────────────────

class ThriftStoreItemSerializer(ImageURLMixin):
    class Meta:
        model = ThriftStoreItem
        fields = ['id', 'name', 'description', 'price', 'image', 'created_at']


# ── ConceptualMixedMedia ───────────────────────────────────────────────────

class ConceptualMixedMediaSerializer(ImageURLMixin):
    class Meta:
        model = ConceptualMixedMedia
        fields = ['id', 'title', 'description', 'image', 'price', 'style', 'is_for_sale', 'created_at']


# ── FashionArt ─────────────────────────────────────────────────────────────

class FashionArtSerializer(ImageURLMixin):
    class Meta:
        model = FashionArt
        fields = ['id', 'title', 'description', 'image', 'price', 'category', 'is_for_sale', 'created_at']


# ── VirtualInteractiveArt ──────────────────────────────────────────────────

class VirtualInteractiveArtSerializer(ImageURLMixin):
    class Meta:
        model = VirtualInteractiveArt
        fields = ['id', 'title', 'description', 'image', 'price', 'style', 'is_for_sale', 'created_at']


# ── AestheticMoment ────────────────────────────────────────────────────────

class AestheticMomentSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)
    video_url = serializers.SerializerMethodField()

    class Meta:
        model = AestheticMoment
        fields = ['id', 'user', 'caption', 'video_url', 'created_at']

    def get_video_url(self, obj):
        return get_file_url(obj.video, self.context.get('request'))


# ── Subscriptions ──────────────────────────────────────────────────────────

class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = ['id', 'name', 'description', 'price', 'duration_days', 'stripe_price_id', 'created_at']


class UserSubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)
    user = CustomUserSerializer(read_only=True)

    class Meta:
        model = UserSubscription
        fields = ['id', 'user', 'plan', 'is_active', 'start_date', 'end_date']


# ── Blockchain ─────────────────────────────────────────────────────────────

class BlockchainWalletSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)

    class Meta:
        model = BlockchainWallet
        fields = ['id', 'user', 'address', 'created_at']

    def validate_address(self, value):
        if not value.startswith('0x') or len(value) != 42:
            raise serializers.ValidationError("Invalid Ethereum wallet address")
        return value


class EthereumTransactionSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)

    class Meta:
        model = EthereumTransaction
        fields = ['id', 'user', 'to_address', 'amount', 'txn_hash', 'status', 'created_at']

    def validate_to_address(self, value):
        if not value.startswith('0x') or len(value) != 42:
            raise serializers.ValidationError("Invalid Ethereum address")
        return value


# ── Post ───────────────────────────────────────────────────────────────────

class PostImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = PostImage
        fields = ['id', 'image', 'order', 'image_url']

    def get_image_url(self, obj):
        return get_file_url(obj.image, self.context.get('request'))


class PostSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)
    image_url = serializers.SerializerMethodField()
    images = PostImageSerializer(many=True, read_only=True, source='post_images')
    like_count = serializers.SerializerMethodField()
    is_for_sale = serializers.BooleanField()
    is_nft = serializers.BooleanField()
    artist = serializers.SerializerMethodField()

    # ── Editions ─────────────────────────────
    remaining_count = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    availability_label = serializers.SerializerMethodField()

    # ── Artwork link ─────────────────────────
    # `post.artwork_id` is a plain FK column Django already maintains, so
    # this reads it with no extra query. None until the post is promoted
    # (see PostViewSet.create() / partial_update()). The frontend's
    # ProcessingStatusBadge keys off this field.
    artwork_id = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = [
            'id', 'user', 'title', 'caption', 'image_url', 'images',
            'like_count', 'created_at', 'art_type', 'blockchain', 'is_nft',
            'is_for_sale', 'blockchain_address', 'transaction_id', 'token_id',
            'price', 'mint_date', 'mint_status', 'voucher_signature',
            'voucher_nonce', 'min_price_eth', 'artist',
            'edition_total', 'edition_sold', 'remaining_count',
            'availability_status', 'availability_label',
            'exhibition_title', 'exhibition_type', 'curator', 'venue', 'city',
            'exhibition_start', 'exhibition_end', 'press_note', 'admission', 'artist_count',
            'is_listed', 'artwork_id',
        ]
        read_only_fields = [
            'edition_sold', 'remaining_count', 'availability_status', 'availability_label',
        ]

    def get_artist(self, obj):
        return {
            'username': obj.user.username,
            'first_name': obj.user.first_name,
            'last_name': obj.user.last_name,
        }

    def get_image_url(self, obj):
        first = obj.post_images.first()
        if first:
            return get_file_url(first.image, self.context.get('request'))
        return get_file_url(obj.image, self.context.get('request'))

    def get_like_count(self, obj):
        try:
            return obj.likes.count()
        except Exception:
            return 0

    def get_artwork_id(self, obj):
        return obj.artwork_id

    # ── Editions — same logic as ArtworkSerializer ──────────────────────

    def get_remaining_count(self, obj):
        if obj.edition_total is None:
            return None
        return max(obj.edition_total - obj.edition_sold, 0)

    def get_availability_status(self, obj):
        # Non-edition piece already minted/sold via NFT flow
        if obj.edition_total is None and obj.mint_status == 'minted':
            return 'sold'

        if obj.edition_total is not None:
            remaining = obj.edition_total - obj.edition_sold
            if remaining <= 0:
                return 'sold'
            if obj.is_for_sale:
                return 'scarce' if remaining <= 2 else 'available'

        if obj.is_for_sale:
            return 'available'
        return 'inquiry'

    def get_availability_label(self, obj):
        status = self.get_availability_status(obj)
        if status == 'sold':
            return 'Sold'
        if status == 'scarce':
            remaining = obj.edition_total - obj.edition_sold
            return f'{remaining} remaining'
        if status == 'available':
            return 'Available'
        return 'By inquiry'


# ── Galleries ──────────────────────────────────────────────────────────────

class CinematographyGallerySerializer(serializers.ModelSerializer):
    class Meta:
        model = CinematographyGallery
        fields = ['id', 'title', 'description', 'blockchain', 'copyright_hash', 'added_at']


class PhotographyContentSerializer(ImageURLMixin):
    class Meta:
        model = PhotographyContent
        fields = ['id', 'title', 'description', 'image', 'category', 'price', 'is_for_sale', 'created_at']


# ── ArtCategory ────────────────────────────────────────────────────────────

class ArtCategorySerializer(serializers.ModelSerializer):
    subcategories = serializers.StringRelatedField(many=True, read_only=True)

    class Meta:
        model = ArtCategory
        fields = ['id', 'name', 'subcategories']


# ── Feedback ───────────────────────────────────────────────────────────────

class FeedbackSerializer(serializers.ModelSerializer):
    user = CustomUserSerializer(read_only=True)

    class Meta:
        model = Feedback
        fields = ['id', 'user', 'comment', 'rating', 'is_helpful', 'created_at']


# ── Notifications ──────────────────────────────────────────────────────────

class NotificationSerializer(serializers.ModelSerializer):
    actor_username = serializers.SerializerMethodField()
    actor_avatar = serializers.SerializerMethodField()
    artwork_title = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            'id', 'notif_type', 'message', 'read', 'created_at',
            'actor_username', 'actor_avatar', 'artwork_title',
        ]

    def get_actor_username(self, obj):
        return obj.actor.username if obj.actor else None

    def get_actor_avatar(self, obj):
        req = self.context.get('request')
        try:
            if obj.actor and hasattr(obj.actor, 'artist') and obj.actor.artist.profile_picture:
                url = obj.actor.artist.profile_picture.url
                return req.build_absolute_uri(url) if req else url
        except Exception:
            pass
        return None

    def get_artwork_title(self, obj):
        return obj.artwork.title if obj.artwork else None


# ── Deposits ───────────────────────────────────────────────────────────────

class DepositSerializer(serializers.ModelSerializer):
    # Deposit.jsx polls on order.prepay_id regardless of method — map our
    # internal `reference` onto that field name so the frontend needs no changes.
    prepay_id = serializers.CharField(source='reference', read_only=True)
    expire_time = serializers.SerializerMethodField()

    class Meta:
        model = Deposit
        fields = [
            'id', 'prepay_id', 'method', 'submethod', 'amount_usd',
            'status', 'credited', 'qr_link', 'qr_content', 'redirect_url',
            'expire_time', 'created_at',
        ]

    def get_expire_time(self, obj):
        # Deposit.jsx does `expireTime - Date.now()`, so this needs to be epoch ms.
        if not obj.expire_time:
            return None
        return int(obj.expire_time.timestamp() * 1000)


# ── Provenance ─────────────────────────────────────────────────────────────

class ProvenanceEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source='actor.username', default=None, read_only=True)

    class Meta:
        model = ProvenanceEvent
        fields = [
            'id', 'event_type', 'actor_username', 'actor_label',
            'source_asset_hash', 'result_asset_hash', 'metadata',
            'integrity_hash', 'created_at',
        ]
        read_only_fields = fields


class AssetProvenanceSerializer(serializers.ModelSerializer):
    original_image_available = serializers.SerializerMethodField()
    enhanced_image_url = serializers.SerializerMethodField()

    class Meta:
        model = AssetProvenance
        fields = [
            'creation_method', 'ai_involvement', 'ai_tools_declared',
            'original_file_hash', 'original_width', 'original_height',
            'original_file_size', 'original_file_type', 'original_uploaded_at',
            'original_image_available',
            'enhancement_method', 'enhancement_model', 'enhancement_model_version',
            'enhancement_scale', 'enhancement_processed_at', 'enhanced_image_url',
            'quality_metadata',
            'provenance_status', 'provenance_metadata', 'provenance_created_at',
            'processing_status', 'processing_error', 'processing_completed_at',
        ]
        read_only_fields = fields

    def get_original_image_available(self, obj):
        return bool(obj.original_image)

    def get_enhanced_image_url(self, obj):
        request = self.context.get('request')
        if not obj.enhanced_image:
            return None
        url = obj.enhanced_image.url
        return request.build_absolute_uri(url) if request else url


class ArtistDeclarationInputSerializer(serializers.Serializer):
    """Validates the artist-facing 'How was this artwork created?' form."""
    creation_method = serializers.ChoiceField(choices=AssetProvenance.CREATION_METHOD_CHOICES)
    ai_involvement = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    ai_tools_declared = serializers.CharField(required=False, allow_blank=True, max_length=255)
    extent = serializers.CharField(required=False, allow_blank=True, max_length=100)


# ── Settings ───────────────────────────────────────────────────────────────

class UserSettingsSerializer(serializers.ModelSerializer):
    """
    Combines UserSettings preference fields with the identity fields that
    actually live on CustomUser (email, username, user_type). username/
    email are writable here for convenience — set_account_type already
    exists separately for the account_type -> user_type flow.
    """
    email = serializers.EmailField(source='user.email', required=False)
    email_verified = serializers.SerializerMethodField()
    username = serializers.CharField(source='user.username', required=False)
    user_type = serializers.CharField(source='user.user_type', read_only=True)
    google_connected = serializers.SerializerMethodField()
    two_factor_enabled = serializers.SerializerMethodField()
    session_count = serializers.SerializerMethodField()
    plan = serializers.SerializerMethodField()

    class Meta:
        model = UserSettings
        fields = [
            'email', 'email_verified', 'username', 'user_type', 'language',
            'show_collection', 'show_provenance',
            'notify_channel', 'notify_follows', 'notify_likes', 'notify_comments',
            'notify_sales', 'notify_gallery', 'notify_wallet', 'notify_newsletter',
            'is_private', 'discoverable', 'indexable', 'story_read_receipts', 'dm_policy',
            'currency', 'currency_auto',
            'google_connected', 'two_factor_enabled', 'session_count', 'plan',
        ]

    def get_email_verified(self, obj):
        # Swap for the real flag if allauth's EmailAddress model is in use.
        return getattr(obj.user, 'email_verified', True)

    def get_google_connected(self, obj):
        try:
            from allauth.socialaccount.models import SocialAccount
            return SocialAccount.objects.filter(user=obj.user, provider='google').exists()
        except Exception:
            return False

    def get_two_factor_enabled(self, obj):
        # No 2FA implementation exists yet — placeholder.
        return False

    def get_session_count(self, obj):
        try:
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
            blacklisted = BlacklistedToken.objects.filter(
                token__user=obj.user
            ).values_list('token_id', flat=True)
            return OutstandingToken.objects.filter(
                user=obj.user,
                expires_at__gt=timezone.now(),
            ).exclude(id__in=blacklisted).count() or 1
        except Exception:
            return 1

    def get_plan(self, obj):
        try:
            return obj.user.subscription.plan.name  # adjust to your actual relation
        except Exception:
            return None

    def update(self, instance, validated_data):
        user_data = validated_data.pop('user', {})
        if user_data:
            new_username = user_data.get('username')
            if new_username and new_username != instance.user.username:
                if User.objects.exclude(pk=instance.user.pk).filter(username=new_username).exists():
                    raise serializers.ValidationError({'username': ['Already taken.']})
                instance.user.username = new_username
            new_email = user_data.get('email')
            if new_email and new_email != instance.user.email:
                instance.user.email = new_email
                # If you're using allauth's EmailAddress verification flow,
                # kick off re-verification here instead of trusting the new
                # address immediately.
            instance.user.save(update_fields=['username', 'email'])
        return super().update(instance, validated_data)


class MusicPreferenceSerializer(serializers.Serializer):
    genre_counts = serializers.DictField(source='music_genre_counts', read_only=True)
    recent = serializers.ListField(source='music_recent', read_only=True)


# ── Share tracking ─────────────────────────────────────────────────────────

_SHARE_REF_RE = re.compile(r"^[A-Za-z0-9_.@+-]{1,150}$")
_SHARE_TOKEN_RE = re.compile(r"^[\w.-]{0,64}$")


def _check(pattern, value, message):
    if value and not pattern.match(value):
        raise serializers.ValidationError(message)
    return value


class ShareTrackSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[k for k, _ in KIND_CHOICES])
    object_id = serializers.CharField(max_length=64)
    channel = serializers.ChoiceField(choices=[c for c, _ in CHANNEL_CHOICES])
    ref = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    visitor_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")

    def validate_ref(self, v):
        return _check(_SHARE_REF_RE, v, "Invalid ref.")

    def validate_visitor_id(self, v):
        return _check(_SHARE_TOKEN_RE, v, "Invalid visitor id.")


class ReferralVisitSerializer(serializers.Serializer):
    ref = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    channel = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    campaign = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    path = serializers.CharField(max_length=255)
    visitor_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")

    def validate_ref(self, v):
        return _check(_SHARE_REF_RE, v, "Invalid ref.")

    def validate_channel(self, v):
        return _check(_SHARE_TOKEN_RE, v, "Invalid channel.")

    def validate_campaign(self, v):
        return _check(_SHARE_TOKEN_RE, v, "Invalid campaign.")

    def validate_visitor_id(self, v):
        return _check(_SHARE_TOKEN_RE, v, "Invalid visitor id.")

    def validate_path(self, v):
        if not v.startswith("/"):
            raise serializers.ValidationError("Path must start with '/'.")
        return v

# ── Invitation requests (public form + admin review) ───────────────────────

class InvitationRequestCreateSerializer(serializers.ModelSerializer):
    """What the public form may send. Nothing about review state is accepted."""
    range = serializers.CharField(source='budget_range', required=False, allow_blank=True, max_length=60)

    class Meta:
        model = InvitationRequest
        fields = ['name', 'email', 'interest', 'artwork_types', 'range']

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError('Please tell us your name.')
        return value

    def validate_interest(self, value):
        value = value.strip()
        if len(value) < 10:
            raise serializers.ValidationError('A sentence or two will do.')
        return value

    def validate_artwork_types(self, value):
        if (not isinstance(value, list) or len(value) > 10
                or not all(isinstance(v, str) and 0 < len(v) <= 40 for v in value)):
            raise serializers.ValidationError('Invalid selection.')
        return value


class InvitationRequestAdminSerializer(serializers.ModelSerializer):
    """Admin view: everything, with only status and notes editable."""
    range = serializers.CharField(source='budget_range', read_only=True)
    reviewed_by = serializers.SerializerMethodField()

    class Meta:
        model = InvitationRequest
        fields = [
            'id', 'name', 'email', 'interest', 'artwork_types', 'range',
            'status', 'admin_notes', 'reviewed_at', 'reviewed_by', 'created_at',
        ]
        read_only_fields = [
            'id', 'name', 'email', 'interest', 'artwork_types', 'range',
            'reviewed_at', 'reviewed_by', 'created_at',
        ]

    def get_reviewed_by(self, obj):
        return obj.reviewed_by.get_username() if obj.reviewed_by else None