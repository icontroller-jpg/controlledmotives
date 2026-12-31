import datetime
import json
import logging
import uuid

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger(__name__)

# Kept for anything that imports it; evaluated once at import time, so do
# not use it as a "now" — use timezone.now().
my_date = timezone.make_aware(datetime.datetime.now())


# ─────────────────────────────────────────────────────────────────────────
# Shared behaviour
# ─────────────────────────────────────────────────────────────────────────

class NFTSaveMixin:
    """
    The same save()/fetch_nft_metadata() block was copy-pasted into seven
    models below. It's a plain mixin (no fields), so it adds nothing to
    migrations — it only removes the duplication.

    FIXED: `logger` was used by every copy but never defined (NameError on
    any failed OpenSea call). FIXED: metadata was re-fetched from OpenSea
    on *every* save of an NFT; now only when it's missing.
    """

    def save(self, *args, **kwargs):
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(datetime.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
            if not self.nft_metadata:
                self.nft_metadata = self.fetch_nft_metadata()

        super().save(*args, **kwargs)

    def fetch_nft_metadata(self):
        if self.nft_contract_address and self.nft_token_id:
            api_url = f"https://api.opensea.io/api/v1/asset/{self.nft_contract_address}/{self.nft_token_id}/"
            try:
                response = requests.get(api_url, timeout=10)
                if response.status_code == 200:
                    return response.json()
            except requests.RequestException as e:
                logger.error(f"Error fetching NFT metadata: {e}")
        return None


# ─────────────────────────────────────────────────────────────────────────
# Users
# ─────────────────────────────────────────────────────────────────────────

class CustomUser(AbstractUser):
    email             = models.EmailField(unique=True)
    google_id         = models.CharField(max_length=255, null=True, blank=True)
    profile_image_url = models.URLField(null=True, blank=True)
    is_artist         = models.BooleanField(default=False)
    wallet_address    = models.CharField(max_length=42, blank=True, null=True)
    is_collector      = models.BooleanField(default=False, blank=True, null=True)
    previous_username = models.CharField(max_length=150, blank=True)
    has_chosen_type   = models.BooleanField(default=False)

    # ── User type ─────────────────────────────────────────────────
    TYPE_COLLECTOR = 'collector'
    TYPE_ARTIST    = 'artist'
    TYPE_GALLERY   = 'gallery'

    USER_TYPE_CHOICES = [
        (TYPE_COLLECTOR, 'Collector'),
        (TYPE_ARTIST,    'Artist'),
        (TYPE_GALLERY,   'Gallery'),
    ]

    user_type = models.CharField(
        max_length=20,
        choices=USER_TYPE_CHOICES,
        default=TYPE_ARTIST,   # keeps existing users unaffected
    )

    website = models.URLField(blank=True, default="")
    gallery_name = models.CharField(max_length=255, blank=True, null=True)
    city = models.CharField(max_length=255, blank=True, null=True)
    is_verified = models.BooleanField(default=False)  # manually verified by admin

    # ── Plan ──────────────────────────────────────────────────────
    PLAN_FREE    = 'free'
    PLAN_STARTER = 'starter'
    PLAN_PRO     = 'pro'

    PLAN_CHOICES = [
        (PLAN_FREE,    'Free'),
        (PLAN_STARTER, 'Starter'),
        (PLAN_PRO,     'Pro'),
    ]

    plan               = models.CharField(max_length=20, choices=PLAN_CHOICES, default=PLAN_FREE)
    plan_expires_at    = models.DateTimeField(blank=True, null=True)
    stripe_customer_id = models.CharField(max_length=100, blank=True, null=True)

    def save(self, *args, **kwargs):
        if self.pk:
            old = CustomUser.objects.filter(pk=self.pk).values('username').first()
            if old and old['username'] != self.username:
                self.previous_username = old['username']
        # removed is_artist sync — set manually by admin only
        super().save(*args, **kwargs)

    @property
    def is_gallery(self):
        return self.user_type == self.TYPE_GALLERY

    def __str__(self):
        return self.username


# ─────────────────────────────────────────────────────────────────────────
# Misc store / plans / feedback
# ─────────────────────────────────────────────────────────────────────────

class ThriftStoreItem(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    image = models.ImageField(upload_to='thrift_store_items/')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = models.Manager()

    def __str__(self):
        return self.name


class EmailAddress(models.Model):
    email = models.EmailField(unique=True)


class ExhibitionPlan(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    duration_days = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Feedback(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feedback")
    rating = models.PositiveSmallIntegerField(choices=[(i, i) for i in range(1, 6)])
    comment = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_helpful = models.PositiveIntegerField(default=0)
    is_visible = models.BooleanField(default=True)
    source = models.CharField(max_length=50, choices=[('website', 'Website'), ('mobile', 'Mobile')], default='website')
    admin_notes = models.TextField(blank=True, null=True)
    is_flagged = models.BooleanField(default=False)
    helpful = models.BooleanField(default=False)

    objects = models.Manager()

    def __str__(self):
        return f"Feedback from {self.user} - Rating: {self.rating}"

    def mark_as_helpful(self):
        self.is_helpful += 1
        self.save()

    def flag_as_inappropriate(self):
        self.is_flagged = True
        self.save()

    def unflag_feedback(self):
        self.is_flagged = False
        self.save()


class GalleryArtist(models.Model):
    """
    Tracks which artists belong to which gallery roster.
    Created when a gallery sends an invite; status changes when artist responds.
    """
    STATUS_PENDING = 'pending'
    STATUS_ACCEPTED = 'accepted'
    STATUS_DECLINED = 'declined'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_ACCEPTED, 'Accepted'),
        (STATUS_DECLINED, 'Declined'),
    ]

    gallery = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='gallery_roster',
        limit_choices_to={'user_type': 'gallery'},
    )
    artist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='gallery_memberships',
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING)
    invited_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('gallery', 'artist')
        ordering = ['-invited_at']

    def __str__(self):
        return f"{self.gallery.username} → {self.artist.username} [{self.status}]"


# ─────────────────────────────────────────────────────────────────────────
# Moments / galleries / legacy art models
# ─────────────────────────────────────────────────────────────────────────

class Moment(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='aesthetic_moments/')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()

    def __str__(self):
        return self.title


class ArtGallery(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='art_galleries/')
    created_at = models.DateTimeField(auto_now_add=True)
    users_who_flowered = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='flowered', blank=True)

    # NFT & Blockchain fields
    is_tokenized = models.BooleanField(default=False)
    blockchain_txn_hash = models.CharField(max_length=255, blank=True, null=True, unique=True)
    blockchain_address = models.CharField(max_length=255, blank=True, null=True)
    blockchain_network = models.CharField(
        max_length=50,
        choices=[
            ('Ethereum', 'Ethereum'),
            ('Polygon', 'Polygon'),
            ('Solana', 'Solana'),
            ('Tezos', 'Tezos'),
        ],
        default='Ethereum'
    )

    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    txn_hash = models.CharField(max_length=255, blank=True, null=True, unique=True)

    objects = models.Manager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class StaticFile(models.Model):
    file_name = models.CharField(max_length=255)
    file_path = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)

    objects = models.Manager()

    def __str__(self):
        return self.file_name


class AbstractArtwork(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='abstract_artworks/')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()

    def __str__(self):
        return self.title


class DrawingArtwork(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='drawing_artworks/')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()

    def __str__(self):
        return self.title


class Artist(models.Model):
    ARTIST_TYPE_CHOICES = [
        ('Painting', 'Painting'),
        ('Digital Art', 'Digital Art'),
        ('Sculpture', 'Sculpture'),
        ('Photography', 'Photography'),
        ('Graphic Design', 'Graphic Design'),
        ('Illustration', 'Illustration'),
        ('Street Art', 'Street Art'),
        ('Fine Art', 'Fine Art'),
        ('3D Art', '3D Art'),
        ('Mixed Media', 'Mixed Media'),
        ('Printmaking', 'Printmaking'),
        ('Concept Art', 'Concept Art'),
        ('Animation', 'Animation'),
        ('Textile Art', 'Textile Art'),
        ('Calligraphy', 'Calligraphy'),
    ]

    CATEGORY_CHOICES = [
        ('major', 'Major'),
        ('upcoming', 'Upcoming'),
        ('trending', 'Trending')
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        unique=True
    )

    bio = models.TextField(blank=True, null=True)
    profile_picture = models.ImageField(upload_to='artist_profiles/')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    is_major = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)

    blockchain_address = models.CharField(
        max_length=42,
        blank=True,
        help_text="Artist's blockchain wallet address"
    )

    medium = models.CharField(
        max_length=50,
        choices=[
            ('painting', 'Painting'),
            ('photography', 'Photography'),
            ('drawing', 'Drawing'),
            ('mixed', 'Mixed Media'),
        ],
        default='painting',
        help_text="Artist's primary medium for icon display"
    )

    objects = models.Manager()

    def save(self, *args, **kwargs):
        if self.user:
            self.user.is_artist = True
            self.user.save(update_fields=['is_artist'])
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Artist Profile: {self.user}"

    class Meta:
        ordering = ['user']


class Flower(models.Model):
    count = models.IntegerField(default=0)

    objects = models.Manager()


class FineArt(NFTSaveMixin, models.Model):
    STYLE_CHOICES = [
        ('realism', 'Realism'),
        ('abstract', 'Abstract'),
        ('impressionism', 'Impressionism'),
        ('surrealism', 'Surrealism'),
        ('expressionism', 'Expressionism'),
        ('minimalism', 'Minimalism'),
        ('other', 'Other'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='finearts')
    title = models.CharField(max_length=255)
    description = models.TextField()
    image = models.ImageField(upload_to='finearts/')
    artist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='finearts_created')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    style = models.CharField(max_length=50, choices=STYLE_CHOICES, default='other')
    is_for_sale = models.BooleanField(default=False)
    flowers = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # NFT Fields
    is_nft = models.BooleanField(default=False)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    blockchain = models.CharField(
        max_length=100,
        choices=[('ethereum', 'Ethereum'), ('polygon', 'Polygon'), ('solana', 'Solana'), ('other', 'Other')],
        blank=True,
        null=True,
    )
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_url = models.URLField(blank=True, null=True)
    nft_metadata = models.JSONField(blank=True, null=True, help_text="Metadata of the NFT")
    copyright_hash = models.CharField(max_length=255, blank=True, null=True)

    objects = models.Manager()

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Fine Art"
        verbose_name_plural = "Fine Arts"


class VirtualInteractiveArt(NFTSaveMixin, models.Model):
    STYLE_CHOICES = [
        ('realism', 'Realism'),
        ('abstract', 'Abstract'),
        ('impressionism', 'Impressionism'),
        ('surrealism', 'Surrealism'),
        ('expressionism', 'Expressionism'),
        ('minimalism', 'Minimalism'),
        ('other', 'Other'),
    ]

    title = models.CharField(max_length=255)
    description = models.TextField()
    image = models.ImageField(upload_to='virtualart/')
    artist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='virtualart')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    style = models.CharField(max_length=50, choices=STYLE_CHOICES, default='other')
    is_for_sale = models.BooleanField(default=False)
    flowers = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # NFT Fields
    is_nft = models.BooleanField(default=False)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    blockchain = models.CharField(
        max_length=100,
        choices=[('ethereum', 'Ethereum'), ('polygon', 'Polygon'), ('solana', 'Solana'), ('other', 'Other')],
        blank=True,
        null=True,
    )
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_url = models.URLField(blank=True, null=True)
    nft_metadata = models.JSONField(blank=True, null=True, help_text="Metadata of the NFT")
    copyright_hash = models.CharField(max_length=255, blank=True, null=True)

    objects = models.Manager()

    def __str__(self):
        return self.title

    class Meta:
        # FIXED: was copy-pasted as "Fine Art" / "Fine Arts" (admin showed
        # two identical entries). Options-only change, no DB effect.
        verbose_name = "Virtual & Interactive Art"
        verbose_name_plural = "Virtual & Interactive Art"


class PhotographyContent(NFTSaveMixin, models.Model):
    CATEGORY_CHOICES = [
        ('fine-art', 'Fine Art Photography'),
        ('cinematic', 'Cinematic Photography'),
        ('experimental', 'Experimental Photography'),
        ('video', 'Short Films & Video Art'),
    ]

    title = models.CharField(max_length=255)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.CASCADE,
        related_name='photography_content',
        help_text="The user who uploaded this content"
    )
    description = models.TextField(blank=True, null=True, help_text="Description of the photography or video")
    image = models.ImageField(upload_to='photography/', blank=True, null=True, help_text="Main image or video thumbnail")
    artist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='photography_content_created',
        help_text="The artist who created this work"
    )
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, help_text="Price if for sale")
    is_for_sale = models.BooleanField(default=False, help_text="Is this item available for purchase?")
    likes = models.PositiveIntegerField(default=0, help_text="Number of likes or upvotes")
    is_featured = models.BooleanField(default=False, help_text="Featured on the homepage?")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    is_nft = models.BooleanField(default=False, help_text="Is this an NFT?")
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    BLOCKCHAIN_CHOICES = [
        ('ethereum', 'Ethereum'),
        ('polygon', 'Polygon'),
        ('solana', 'Solana'),
        ('tezos', 'Tezos'),
    ]
    blockchain = models.CharField(max_length=20, choices=BLOCKCHAIN_CHOICES, default='ethereum')
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_url = models.URLField(blank=True, null=True)
    nft_metadata = models.JSONField(blank=True, null=True, help_text="Metadata of the NFT")

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Photography Content"
        verbose_name_plural = "Photography Content"


class ConceptualMixedMedia(NFTSaveMixin, models.Model):
    STYLE_CHOICES = [
        ('conceptual', 'Conceptual Art'),
        ('mixed_media', 'Mixed Media'),
        ('installation', 'Installation Art'),
        ('performance', 'Performance Art'),
        ('other', 'Other'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='conceptual_mixed_media')
    title = models.CharField(max_length=255)
    description = models.TextField()
    image = models.ImageField(upload_to='conceptual_mixed_media/')

    artist = models.ForeignKey('Artist', on_delete=models.CASCADE)
    thumbnail = models.ImageField(upload_to="cinematography_thumbnails/", blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    style = models.CharField(max_length=50, choices=STYLE_CHOICES, default='other')
    is_for_sale = models.BooleanField(default=False)
    flowers = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)

    # NFT Fields
    is_nft = models.BooleanField(default=False)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    blockchain = models.CharField(
        max_length=100,
        choices=[('ethereum', 'Ethereum'), ('polygon', 'Polygon'), ('solana', 'Solana'), ('other', 'Other')],
        blank=True,
        null=True,
    )
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_url = models.URLField(blank=True, null=True)
    nft_metadata = models.JSONField(blank=True, null=True, help_text="Metadata of the NFT")
    copyright_hash = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return self.title

    class Meta:
        db_table = "profiles_conceptualmixedmedia"
        verbose_name = "Conceptual & Mixed Media"
        verbose_name_plural = "Conceptual & Mixed Media"


class AbstractArt(NFTSaveMixin, models.Model):
    STYLE_CHOICES = [
        ('geometric', 'Geometric'),
        ('lyrical', 'Lyrical'),
        ('minimalist', 'Minimalist'),
        ('cubism', 'Cubism'),
        ('surreal', 'Surreal'),
        ('expressionist', 'Expressionist'),
        ('other', 'Other'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='abstractarts')
    title = models.CharField(max_length=255)
    description = models.TextField()
    image = models.ImageField(upload_to='abstractarts/')
    artist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='abstractarts_created')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    style = models.CharField(max_length=50, choices=STYLE_CHOICES, default='other')
    is_for_sale = models.BooleanField(default=False)
    flowers = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    # NFT Fields
    is_nft = models.BooleanField(default=False)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    blockchain = models.CharField(
        max_length=100,
        choices=[('ethereum', 'Ethereum'), ('polygon', 'Polygon'), ('solana', 'Solana'), ('other', 'Other')],
        blank=True,
        null=True,
    )
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_url = models.URLField(blank=True, null=True)
    nft_metadata = models.JSONField(blank=True, null=True, help_text="Metadata of the NFT")
    copyright_hash = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Abstract Art"
        verbose_name_plural = "Abstract Arts"


class FashionArt(NFTSaveMixin, models.Model):
    CATEGORY_CHOICES = [
        ('avant_garde', 'Avant-Garde & Experimental Fashion'),
        ('textile_fabric', 'Textile & Fabric Art'),
        ('digital_3d_printed', 'Digital & 3D-Printed Fashion'),
        ('accessories_jewelry', 'Accessories & Jewelry Design'),
    ]

    artist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fashionart_as_artist"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="fashionart_as_user"
    )
    title = models.CharField(max_length=255)
    description = models.TextField()
    image = models.ImageField(upload_to='fashionarts/')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='avant_garde')
    is_for_sale = models.BooleanField(default=False)
    flowers = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # NFT Fields
    is_nft = models.BooleanField(default=False)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    blockchain = models.CharField(
        max_length=100,
        choices=[('ethereum', 'Ethereum'), ('polygon', 'Polygon'), ('solana', 'Solana'), ('other', 'Other')],
        blank=True,
        null=True,
    )
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_url = models.URLField(blank=True, null=True)
    nft_metadata = models.JSONField(blank=True, null=True, help_text="Metadata of the NFT")
    copyright_hash = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Fashion Art"
        verbose_name_plural = "Fashion Arts"


class DrawingArt(NFTSaveMixin, models.Model):
    ART_TYPE_CHOICES = [
        ('design_illustration', 'Design & Illustration'),
        ('editorial_book_illustration', 'Editorial & Book Illustration'),
        ('concept_art_character_design', 'Concept Art & Character Design'),
        ('typography_graphic_design', 'Typography & Graphic Design'),
        ('motion_design_animation', 'Motion Design & Animation'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='artworks')
    title = models.CharField(max_length=255)
    description = models.TextField()
    image = models.ImageField(upload_to='artworks/')
    artist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                               related_name='drawing_artworks_created')

    price = models.DecimalField(max_digits=10, decimal_places=2)
    art_type = models.CharField(max_length=50, choices=ART_TYPE_CHOICES, default='design_illustration')
    is_for_sale = models.BooleanField(default=False)
    flowers = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # NFT Fields
    is_nft = models.BooleanField(default=False)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    blockchain = models.CharField(
        max_length=100,
        choices=[('ethereum', 'Ethereum'), ('polygon', 'Polygon'), ('solana', 'Solana'), ('other', 'Other')],
        blank=True,
        null=True,
    )
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_url = models.URLField(blank=True, null=True)
    nft_metadata = models.JSONField(blank=True, null=True, help_text="Metadata of the NFT")
    copyright_hash = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Drawing Artwork"
        verbose_name_plural = "Drawing Artworks"


class Gallery(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField()
    wallet_address = models.CharField(max_length=255, null=True, blank=True)
    blockchain = models.CharField(max_length=100, choices=[
        ('ethereum', 'Ethereum'),
        ('polygon', 'Polygon'),
        ('solana', 'Solana'),
        ('other', 'Other')
    ], blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


# ─────────────────────────────────────────────────────────────────────────
# Artwork (the live marketplace model)
# ─────────────────────────────────────────────────────────────────────────

class Artwork(models.Model):
    ART_TYPE_CHOICES = [
        ('fine_arts', 'Fine Arts'),
        ('photography_cinematics', 'Photography & Cinematics'),
        ('abstract_art', 'Abstract Art'),
        ('conceptual_mixed_media', 'Conceptual & Mixed Media'),
        ('fashion_wearable_art', 'Fashion & Wearable Art'),

        ('painting', 'Painting'),
        ('drawing_illustration', 'Drawing & Illustration'),
        ('sculpture', 'Sculpture'),
        ('printmaking', 'Printmaking'),
        ('ceramics_pottery', 'Ceramics & Pottery'),

        ('digital_art', 'Digital Art'),
        ('graphic_design', 'Graphic Design'),
        ('3d_art_rendering', '3D Art & Rendering'),
        ('animation_motion_graphics', 'Animation & Motion Graphics'),
        ('game_art', 'Game Art'),
        ('nft_crypto_art', 'NFT & Crypto Art'),

        ('film_video', 'Film & Video'),
        ('visual_effects_vfx', 'Visual Effects (VFX)'),
        ('storyboarding', 'Storyboarding'),

        ('street_art_graffiti', 'Street Art & Graffiti'),
        ('tattoo_art', 'Tattoo Art'),
        ('folk_traditional_art', 'Folk & Traditional Art'),

        ('installation_art', 'Installation Art'),
        ('performance_art', 'Performance Art'),
        ('generative_ai_art', 'Generative AI Art'),

        ('advertising_art', 'Advertising Art'),
        ('product_design', 'Product Design'),
        ('architecture', 'Architecture'),

        ('calligraphy_typography', 'Calligraphy & Typography'),
    ]

    # ── Sale type (FIXED: these members were nested inside the Edition
    # class by mistake, so Artwork had no sale_type / clean() /
    # create_editions() / cover_image_url / available_editions_count, and
    # Edition got a sale_type column + a clean() that read fields it
    # doesn't have. Moved here, where the original comment said they
    # belong.) ───────────────────────────────────────────────────────────
    SALE_TYPE_UNIQUE = 'unique'
    SALE_TYPE_EDITION = 'edition'
    SALE_TYPE_CHOICES = [
        (SALE_TYPE_UNIQUE, 'Unique (1/1)'),
        (SALE_TYPE_EDITION, 'Limited Edition'),
    ]

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    image = models.ImageField(upload_to='artworks/')
    artist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='artworks_created'
    )

    price = models.DecimalField(max_digits=10, decimal_places=2)
    razorpay_order_id = models.CharField(max_length=64, blank=True, null=True, db_index=True)

    art_type = models.CharField(
        max_length=50,
        choices=ART_TYPE_CHOICES,
        default='fine_arts'
    )

    sale_type = models.CharField(max_length=10, choices=SALE_TYPE_CHOICES, default=SALE_TYPE_UNIQUE)

    # ── Sale / inventory ──
    is_for_sale = models.BooleanField(default=False)
    is_sold = models.BooleanField(default=False)

    # For editions. Required when sale_type == 'edition'; forced to 1 when
    # sale_type == 'unique' (see clean()).
    edition_total = models.PositiveIntegerField(blank=True, null=True)
    edition_sold = models.PositiveIntegerField(default=0)

    # ── Platform flags ──
    flowers = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='flowered_artworks',
        db_table='profiles_artwork_flowers'
    )

    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # ── Blockchain ──
    blockchain = models.CharField(
        max_length=100,
        choices=[
            ('ethereum', 'Ethereum'),
            ('polygon', 'Polygon'),
            ('solana', 'Solana'),
            ('other', 'Other'),
        ],
        blank=True,
        null=True
    )
    contract_address = models.CharField(max_length=255, blank=True, null=True)
    mint_date = models.DateTimeField(blank=True, null=True)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    is_nft = models.BooleanField(default=False)
    nft_url = models.URLField(blank=True, null=True)

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='artworks_bought',
    )

    razorpay_payment_id = models.CharField(max_length=64, blank=True, null=True)
    category = models.CharField(max_length=100, blank=True, null=True)

    def __str__(self):
        return self.title

    def clean(self):
        if self.sale_type == self.SALE_TYPE_EDITION:
            if not self.edition_total or self.edition_total < 1:
                raise ValidationError({'edition_total': 'Required (and >= 1) when sale_type is "edition".'})
        else:
            self.edition_total = 1

    def create_editions(self):
        """
        Generates this artwork's Edition inventory rows. Call once, right
        after the Artwork itself is first saved. Idempotent — no-ops if
        editions already exist.
        """
        if self.editions.exists():
            return
        total = self.edition_total or 1
        Edition.objects.bulk_create([
            Edition(artwork=self, edition_number=n) for n in range(1, total + 1)
        ])

    @property
    def cover_image_url(self):
        """
        Explicit cover ArtworkImage, else the first uploaded image, else
        the legacy single `image` field.
        """
        cover = self.images.filter(is_cover=True).first() or self.images.first()
        if cover:
            return cover.image.url
        return self.image.url if self.image else None

    @property
    def available_editions_count(self):
        return self.editions.filter(status=Edition.STATUS_AVAILABLE).count()


class ArtworkImage(models.Model):
    """
    Multi-image support for Artwork, with ordering and a single cover image.
    """
    artwork = models.ForeignKey('Artwork', on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='artworks/gallery/')
    order = models.PositiveIntegerField(default=0)
    is_cover = models.BooleanField(default=False)

    class Meta:
        ordering = ['order']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.is_cover:
            # Single-cover invariant enforced at the model layer.
            ArtworkImage.objects.filter(artwork=self.artwork).exclude(pk=self.pk).update(is_cover=False)

    def __str__(self):
        return f"{self.artwork.title} image #{self.order}{' (cover)' if self.is_cover else ''}"


class Edition(models.Model):
    """
    One numbered, individually-owned/mintable copy of an Artwork. A Unique
    (1/1) artwork gets exactly one Edition row; a Limited Edition of N gets
    N rows, so ownership, inventory and minting share one code path.
    """
    STATUS_AVAILABLE = 'available'
    STATUS_RESERVED = 'reserved'
    STATUS_SOLD = 'sold'
    STATUS_CHOICES = [
        (STATUS_AVAILABLE, 'Available'),
        (STATUS_RESERVED, 'Reserved'),  # e.g. mid-checkout, not yet paid
        (STATUS_SOLD, 'Sold'),
    ]

    MINT_PENDING = 'pending'
    MINT_VOUCHER_READY = 'voucher_ready'
    MINT_MINTED = 'minted'
    MINT_FAILED = 'failed'
    MINT_STATUS_CHOICES = [
        (MINT_PENDING, 'Pending'),
        (MINT_VOUCHER_READY, 'Voucher Ready'),
        (MINT_MINTED, 'Minted'),
        (MINT_FAILED, 'Failed'),
    ]

    artwork = models.ForeignKey('Artwork', on_delete=models.CASCADE, related_name='editions')
    edition_number = models.PositiveIntegerField()  # 1 for Unique; 1..N for Limited Edition
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='owned_editions',
    )
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_AVAILABLE)

    # NFT / blockchain — per-edition, since each numbered copy mints as its own token.
    is_nft = models.BooleanField(default=False)
    nft_contract_address = models.CharField(max_length=255, blank=True, null=True)
    nft_token_id = models.CharField(max_length=255, blank=True, null=True)
    token_uri = models.URLField(max_length=500, blank=True, null=True)
    voucher_signature = models.TextField(blank=True, null=True)
    voucher_nonce = models.BigIntegerField(blank=True, null=True)
    min_price_eth = models.CharField(max_length=50, blank=True, null=True)
    mint_status = models.CharField(max_length=20, choices=MINT_STATUS_CHOICES, default=MINT_PENDING)
    mint_date = models.DateTimeField(blank=True, null=True)
    transaction_id = models.CharField(max_length=100, blank=True, null=True)

    sold_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('artwork', 'edition_number')
        ordering = ['edition_number']

    def __str__(self):
        total = self.artwork.edition_total or 1
        return f"{self.artwork.title} #{self.edition_number}/{total}"


class SecureFile(models.Model):
    name = models.CharField(max_length=255)
    encrypted_content = models.BinaryField()

    # NOTE: encrypt_data / decrypt_data are not defined or imported anywhere
    # in this module — saving a SecureFile raises NameError until they're
    # provided (e.g. `from .encryption import encrypt_data, decrypt_data`).
    def save(self, *args, **kwargs):
        if self.name:
            self.encrypted_content = encrypt_data(self.name)  # noqa: F821
        super().save(*args, **kwargs)

    def get_decrypted_content(self):
        return decrypt_data(self.encrypted_content)  # noqa: F821


class CinematographyGallery(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    gallery = models.ForeignKey("Gallery", on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)
    blockchain = models.CharField(
        max_length=100,
        choices=[
            ("ethereum", "Ethereum"),
            ("polygon", "Polygon"),
            ("solana", "Solana"),
            ("other", "Other"),
        ],
        blank=True,
        null=True,
    )
    copyright_hash = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        # FIXED: referenced self.cinematography, which doesn't exist.
        return f"{self.title} in {self.gallery.name}"


class Exhibition(models.Model):
    gallery = models.ForeignKey(Gallery, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    description = models.TextField()
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    location = models.CharField(max_length=255)
    blockchain = models.CharField(max_length=100, choices=[
        ('ethereum', 'Ethereum'),
        ('polygon', 'Polygon'),
        ('solana', 'Solana'),
        ('other', 'Other')
    ], blank=True, null=True)
    copyright_hash = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class Appreciations(models.Model):
    artwork = models.ForeignKey(ArtGallery, on_delete=models.CASCADE)
    # FIXED: was OneToOneField(user) — a user could only ever appreciate ONE
    # artwork in total. Now one per (user, artwork). Needs a migration.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    blockchain = models.CharField(max_length=100, choices=[
        ('ethereum', 'Ethereum'),
        ('polygon', 'Polygon'),
        ('solana', 'Solana'),
        ('other', 'Other')
    ], blank=True, null=True)
    transaction_hash = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        unique_together = ('user', 'artwork')


class Subscription(models.Model):
    subscriber = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    blockchain = models.CharField(max_length=100, choices=[
        ('ethereum', 'Ethereum'),
        ('polygon', 'Polygon'),
        ('solana', 'Solana'),
        ('other', 'Other')
    ], blank=True, null=True)
    subscription_token_id = models.CharField(max_length=255, null=True, blank=True)


class FloweredArtwork(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='flowered_by_user'
    )
    related_artwork = models.ForeignKey(
        ArtGallery,
        on_delete=models.CASCADE,
        related_name='related_flowered_set'
    )
    flowered_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()


class FlowerGiver(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    artwork = models.ForeignKey(ArtGallery, on_delete=models.CASCADE)
    has_given = models.BooleanField(default=False)
    flowers_given = models.PositiveIntegerField(default=0)

    objects = models.Manager()

    def __str__(self):
        return f"{self.user} - {self.flowers_given} flowers"


class ArtCategory(models.Model):
    name = models.CharField(max_length=255)

    def __str__(self):
        return self.name


class ArtSubcategory(models.Model):
    category = models.ForeignKey(ArtCategory, on_delete=models.CASCADE, related_name="subcategories")
    name = models.CharField(max_length=255)

    def __str__(self):
        return self.name


class NFTTransaction(models.Model):
    artwork = models.ForeignKey(ArtGallery, on_delete=models.CASCADE)
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='bought_nfts')
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sold_nfts')
    transaction_hash = models.CharField(max_length=255, null=True, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=50)
    blockchain = models.CharField(max_length=100, choices=[
        ('ethereum', 'Ethereum'),
        ('polygon', 'Polygon'),
        ('solana', 'Solana'),
        ('other', 'Other')
    ], blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        # FIXED: referenced self.name / self.token_id, neither exists.
        return f"NFT sale {self.transaction_hash or self.pk}: {self.seller} → {self.buyer}"


class ProfileManager(models.Manager):
    def active_profiles(self):
        return self.filter(is_active=True)


class Plan(models.Model):
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.TextField()

    def __str__(self):
        return self.name


class SubscriptionPlan(models.Model):
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    duration_days = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    features = models.TextField(default='No features specified')
    stripe_price_id = models.CharField(max_length=100, blank=True, null=True)

    def __str__(self):
        return self.name


class UserSubscription(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.SET_NULL, null=True, blank=True)
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=False)
    stripe_checkout_session_id = models.CharField(max_length=255, blank=True, null=True)
    stripe_subscription_id = models.CharField(max_length=255, blank=True, null=True)

    def is_valid(self):
        """Check if subscription is still active."""
        # FIXED: called an undefined `now()`.
        return bool(self.is_active and self.end_date and self.end_date > timezone.now())

    def __str__(self):
        return f"{self.user.username} - {self.plan.name if self.plan else 'No Plan'}"


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    profile_picture = models.ImageField(upload_to='profile_pics/', blank=True, null=True)
    bio = models.TextField(blank=True, null=True)
    post_count = models.PositiveIntegerField(default=0)
    total_flowers = models.PositiveIntegerField(default=0)
    is_major = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    objects = ProfileManager()

    def update_post_count(self):
        self.post_count = Post.objects.filter(user=self.user).count()
        self.save(update_fields=['post_count'])

    def clean(self):
        self.total_flowers = self.total_flowers or 0
        if self.total_flowers < 0:
            raise ValidationError("Total flowers cannot be negative.")
        self.is_major = self.total_flowers > 100
        super().clean()

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username}'s Profile"


class BlockchainWallet(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    address = models.CharField(max_length=255, unique=True)
    # NOTE: `private_key` is a plaintext column next to `encrypted_private_key`.
    # Stop writing to it and drop it once nothing reads it.
    private_key = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    encrypted_private_key = models.TextField()

    def __str__(self):
        return f"{self.user.username} - {self.address}"


class Wallet(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    address = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return f"{self.user.username} - {self.address}"


class ArtType(models.Model):
    label = models.CharField(max_length=100)

    def __str__(self):
        return self.label


class EthereumTransaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    to_address = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=18, decimal_places=8)
    txn_hash = models.CharField(max_length=255, unique=True)
    status = models.CharField(max_length=20, choices=[("pending", "Pending"), ("confirmed", "Confirmed")],
                              default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Tx {self.txn_hash} - {self.amount} ETH"


class Painting(models.Model):
    title = models.CharField(max_length=255)
    image = models.ImageField(upload_to='paintings/')
    premiere_end_date = models.DateTimeField(null=True, blank=True)
    description = models.TextField(null=True, blank=True)

    objects = models.Manager()


# ─────────────────────────────────────────────────────────────────────────
# Posts
# ─────────────────────────────────────────────────────────────────────────

class PostManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)


class Post(models.Model):
    title = models.CharField(max_length=255)
    content = models.TextField()
    caption = models.TextField(blank=True, null=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    image = models.ImageField(upload_to='images/', blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    flowers = models.PositiveIntegerField(default=0)
    in_feed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    blockchain_address = models.CharField(max_length=42, blank=True,
                                          help_text="Blockchain wallet address for this post")
    transaction_id = models.CharField(max_length=100, blank=True, help_text="Transaction ID for NFT minting")
    token_id = models.CharField(max_length=100, blank=True, null=True)
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='purchased_posts'
    )
    artwork = models.ForeignKey(
        'Artwork', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='posts',
    )
    edition_total = models.PositiveIntegerField(null=True, blank=True)
    edition_sold = models.PositiveIntegerField(default=0)
    razorpay_order_id = models.CharField(max_length=64, blank=True, null=True, db_index=True)
    mint_date = models.DateTimeField(blank=True, null=True)
    blockchain = models.CharField(max_length=50, blank=True, default='ethereum')
    is_nft = models.BooleanField(default=False)
    is_for_sale = models.BooleanField(default=True)
    art_type = models.CharField(max_length=100, blank=True)
    token_uri = models.URLField(max_length=500, blank=True, null=True)
    voucher_signature = models.TextField(blank=True, null=True)
    voucher_nonce = models.BigIntegerField(blank=True, null=True)
    min_price_eth = models.CharField(max_length=50, blank=True, null=True)
    mint_status = models.CharField(
        max_length=20,
        choices=[('pending', 'Pending'), ('voucher_ready', 'Voucher Ready'), ('minted', 'Minted'), ('failed', 'Failed')],
        default='pending'
    )
    is_listed = models.BooleanField(default=False)

    exhibition_title = models.CharField(max_length=255, blank=True, null=True)
    exhibition_type = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        choices=[
            ('solo', 'Solo exhibition'),
            ('group', 'Group exhibition'),
            ('curated', 'Curated show'),
            ('art_fair', 'Art fair'),
            ('pop_up', 'Pop-up'),
            ('virtual', 'Virtual / online'),
            ('permanent', 'Permanent collection'),
            ('auction', 'Auction / sale'),
        ],
    )
    curator = models.CharField(max_length=120, blank=True, null=True)
    venue = models.CharField(max_length=180, blank=True, null=True)
    city = models.CharField(max_length=80, blank=True, null=True)
    exhibition_start = models.DateField(blank=True, null=True)
    exhibition_end = models.DateField(blank=True, null=True)
    press_note = models.TextField(blank=True, null=True)
    admission = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        choices=[
            ('free', 'Free'),
            ('ticketed', 'Ticketed'),
            ('invitation', 'By invitation'),
            ('members', 'Members only'),
        ],
    )
    artist_count = models.PositiveIntegerField(blank=True, null=True)

    creation_method = models.CharField(
        max_length=32,
        blank=True,
        default='',
        choices=[
            ('artist_created', 'Created entirely by the artist'),
            ('artist_created_ai_assisted', 'Created by the artist with AI assistance'),
            ('ai_generated', 'Generated primarily using AI'),
            ('unknown', "Not specified / artist isn't sure"),
        ],
    )
    ai_involvement = models.TextField(blank=True, default='')
    ai_tools_declared = models.CharField(max_length=255, blank=True, default='')

    objects = PostManager()

    # FIXED: __str__ was defined twice (the first, returning content[:50],
    # was silently overridden by the second).
    def __str__(self):
        return self.title

    def generate_caption(self):
        """Generate an AI-based caption using the post's content and title."""
        try:
            import openai  # FIXED: was never imported; the bare NameError was
            # swallowed by the except below, so this always returned the fallback.
            prompt = (
                f"You're an AI expert in generating captions for artistic expression. "
                f"Given the title: '{self.title}' and content: '{self.content}', "
                "write a creative and engaging caption suitable for a social media post."
            )
            response = openai.Completion.create(
                engine="text-davinci-003",
                prompt=prompt,
                max_tokens=50,
                temperature=0.7,
            )
            self.caption = response.choices[0].text.strip()
            return self.caption
        except Exception as e:
            self.caption = "Check out this amazing post!"
            logger.warning(f"AI Caption Generation Error: {e}")
            return self.caption


class PostImage(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='post_images')
    image = models.ImageField(upload_to='images/')
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"Image {self.order} for {self.post.title}"


class FlowerGiverManager:
    def __init__(self, user):
        self.user = user

    def give_flower(self, artwork):
        """
        Gives a flower to an Artwork from the current user.
        FIXED: used an undefined `Appreciation` model (and the existing
        `Appreciations` model points at ArtGallery, not Artwork). Uses the
        same Artwork.flowers relation as views.toggle_flower.
        """
        if not artwork:
            return {"success": False, "message": "Artwork does not exist."}
        if artwork.flowers.filter(pk=self.user.pk).exists():
            return {"success": False, "message": "You have already given a flower to this artwork."}
        artwork.flowers.add(self.user)
        return {"success": True, "message": "Flower given successfully!", "flower_count": artwork.flowers.count()}


def give_flower_view(request, artwork_id):
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "message": "User must be logged in."}, status=403)

    try:
        artwork = Artwork.objects.get(id=artwork_id)
    except Artwork.DoesNotExist:
        return JsonResponse({"success": False, "message": "Artwork not found."}, status=404)

    result = FlowerGiverManager(request.user).give_flower(artwork)
    return JsonResponse(result)


@csrf_exempt
def signup(request):
    # NOTE: legacy duplicate of views.register (no throttling, no username
    # Bloom-filter update). Prefer register(); kept so any URL still pointing
    # here keeps working. FIXED: it used django.contrib.auth.models.User
    # (the default auth model) instead of the project's CustomUser.
    if request.method == "POST":
        try:
            User = get_user_model()
            data = json.loads(request.body)
            username = data.get("username")
            email = data.get("email")
            password = data.get("password")
            full_name = data.get("full_name", "").strip()

            if not full_name or " " not in full_name:
                return JsonResponse({"error": "Please enter your full name."}, status=400)

            first_name, last_name = full_name.split(" ", 1)

            if User.objects.filter(username=username).exists():
                return JsonResponse({"error": "Username already taken!"}, status=400)

            if User.objects.filter(email=email).exists():
                return JsonResponse({"error": "Email already in use!"}, status=400)

            User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
            )
            return JsonResponse({"success": "Account created successfully!"})

        except Exception:
            logger.exception("signup failed")
            return JsonResponse({"error": "Something went wrong!"}, status=500)

    return JsonResponse({"error": "Invalid request"}, status=400)


class Like(models.Model):
    # FIXED: was OneToOneField(user) — each user could like exactly one post
    # in total. Now one like per (user, post). Needs a migration.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()

    class Meta:
        unique_together = ('user', 'post')


class Rating(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    value = models.IntegerField(choices=[(i, i) for i in range(1, 6)])
    created_at = models.DateTimeField(auto_now_add=True)


class AestheticMoment(models.Model):
    # NOTE: OneToOne means one moment per user, ever. Left as-is because I
    # can't tell if that's intended — if not, make it a ForeignKey.
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    video = models.FileField(upload_to='posts/videos/', blank=True, null=True)
    caption = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    blockchain_address = models.CharField(max_length=42, blank=True,
                                          help_text="Blockchain wallet address for this moment")
    transaction_id = models.CharField(max_length=100, blank=True, help_text="Transaction ID for NFT minting")

    objects = models.Manager()

    def __str__(self):
        return f"{self.user.username}'s aesthetic moment: {self.caption[:20]}"


class Follow(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='following'
    )
    following = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='followers'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('follower', 'following')

    def __str__(self):
        return f"{self.follower.username} → {self.following.username}"


class Notification(models.Model):
    NOTIFICATION_TYPES = [
        ('flower', 'Flower'),
        ('follow', 'Follow'),
        ('comment', 'Comment'),
        ('gallery_invite', 'Gallery Invite'),
    ]

    user       = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    post       = models.ForeignKey(Post, on_delete=models.CASCADE, null=True, blank=True)
    actor      = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name='sent_notifications', null=True, blank=True)
    notif_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES)
    artwork    = models.ForeignKey('Artwork', on_delete=models.CASCADE, null=True, blank=True)
    message    = models.TextField(blank=True)
    read       = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


# ─────────────────────────────────────────────────────────────────────────
# Gallery (catalogue) personalisation
# ─────────────────────────────────────────────────────────────────────────

class SavedArtwork(models.Model):
    user         = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_artworks')
    artwork_id   = models.CharField(max_length=255)   # the catalogue item's string id
    saved_at     = models.DateTimeField(auto_now_add=True)
    artwork_data = models.JSONField(default=dict)     # full catalogue item at save time

    class Meta:
        unique_together = ('user', 'artwork_id')
        ordering = ['-saved_at']

    def __str__(self):
        return f"{self.user.username} saved {self.artwork_id}"


class CatalogueEvent(models.Model):
    """
    Append-only activity log behind the gallery's "For you" ranking.
    Saves are NOT stored here — SavedArtwork is already the source of
    truth for those. Weights are assigned server-side, never trusted from
    the client. See profiles/personalization.py.
    """
    VIEW, DWELL, SEARCH, CATEGORY = 'view', 'dwell', 'search', 'category'
    KIND_CHOICES = [(VIEW, 'View'), (DWELL, 'Dwell'), (SEARCH, 'Search'), (CATEGORY, 'Category')]

    user       = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name='catalogue_events')
    kind       = models.CharField(max_length=10, choices=KIND_CHOICES)
    artwork_id = models.CharField(max_length=64, blank=True, default='')   # catalogue id (string)
    term       = models.CharField(max_length=120, blank=True, default='')  # search text / category
    weight     = models.FloatField(default=1.0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=['user', '-created_at'])]

    def __str__(self):
        return f"{self.user_id} {self.kind} {self.artwork_id or self.term}"


# ─────────────────────────────────────────────────────────────────────────
# Wallet / deposits
# ─────────────────────────────────────────────────────────────────────────

class FiatWallet(models.Model):
    """
    Spendable USD balance. Kept separate from CustomUser so balance writes
    don't lock the user row.
    """
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='fiat_wallet')
    balance_usd = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - ${self.balance_usd}"

    @classmethod
    def credit(cls, user, amount):
        """Atomically adds `amount`; select_for_update stops concurrent webhooks racing."""
        with transaction.atomic():
            wallet, _ = cls.objects.select_for_update().get_or_create(user=user)
            wallet.balance_usd = wallet.balance_usd + amount
            wallet.save(update_fields=['balance_usd', 'updated_at'])
            return wallet.balance_usd


class Deposit(models.Model):
    """
    One row per deposit attempt, for both Binance Pay and Paynow.
    `reference` is what we hand to the provider and what the frontend
    polls on (exposed as `prepay_id`).
    """
    METHOD_BINANCE = 'binance'
    METHOD_PAYNOW = 'paynow'
    METHOD_CHOICES = [
        (METHOD_BINANCE, 'Binance Pay'),
        (METHOD_PAYNOW, 'Paynow'),
    ]

    SUBMETHOD_ECOCASH = 'ecocash'
    SUBMETHOD_ONEMONEY = 'onemoney'
    SUBMETHOD_TELECASH = 'telecash'
    SUBMETHOD_CARD = 'card'
    SUBMETHOD_CHOICES = [
        (SUBMETHOD_ECOCASH, 'EcoCash'),
        (SUBMETHOD_ONEMONEY, 'OneMoney'),
        (SUBMETHOD_TELECASH, 'Telecash'),
        (SUBMETHOD_CARD, 'Visa / Mastercard'),
    ]
    MOBILE_SUBMETHODS = {SUBMETHOD_ECOCASH, SUBMETHOD_ONEMONEY, SUBMETHOD_TELECASH}

    STATUS_PENDING = 'pending'
    STATUS_PAID = 'paid'
    STATUS_EXPIRED = 'expired'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PAID, 'Paid'),
        (STATUS_EXPIRED, 'Expired'),
        (STATUS_FAILED, 'Failed'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='deposits')
    method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    submethod = models.CharField(max_length=20, choices=SUBMETHOD_CHOICES, blank=True, null=True)
    amount_usd = models.DecimalField(max_digits=10, decimal_places=2)
    phone = models.CharField(max_length=20, blank=True)

    reference = models.CharField(max_length=64, unique=True)
    poll_url = models.URLField(blank=True, null=True)
    redirect_url = models.URLField(blank=True, null=True)
    prepay_id = models.CharField(max_length=100, blank=True, null=True)
    qr_link = models.URLField(blank=True, null=True)
    qr_content = models.TextField(blank=True, null=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    credited = models.BooleanField(default=False)
    expire_time = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.reference} · {self.user.username} · {self.method} · {self.status}"

    @staticmethod
    def make_reference():
        return f"DEP-{uuid.uuid4().hex[:12].upper()}"


# ─────────────────────────────────────────────────────────────────────────
# Provenance
# ─────────────────────────────────────────────────────────────────────────
# FIXED: this section did `from .models import Artwork` — a module importing
# itself. Artwork is already defined above, so the line is simply gone.

class AssetProvenance(models.Model):
    # -- Creation classification (spec item 2) ---------------------------
    CREATION_ARTIST_CREATED = 'artist_created'
    CREATION_AI_ASSISTED = 'artist_created_ai_assisted'
    CREATION_AI_GENERATED = 'ai_generated'
    CREATION_UNKNOWN = 'unknown'
    CREATION_METHOD_CHOICES = [
        (CREATION_ARTIST_CREATED, 'Created entirely by the artist'),
        (CREATION_AI_ASSISTED, 'Created by the artist with AI assistance'),
        (CREATION_AI_GENERATED, 'Generated primarily using AI'),
        (CREATION_UNKNOWN, "Not specified / artist isn't sure"),
    ]

    # -- Platform enhancement (spec item 3) -------------------------------
    ENHANCEMENT_NONE = 'none'
    ENHANCEMENT_RESIZE = 'resize'
    ENHANCEMENT_COMPRESSION = 'compression'
    ENHANCEMENT_COLOR_CORRECTION = 'color_correction'
    ENHANCEMENT_DENOISE = 'denoise'
    ENHANCEMENT_SHARPEN = 'sharpen'
    ENHANCEMENT_SUPER_RESOLUTION = 'super_resolution'
    ENHANCEMENT_METHOD_CHOICES = [
        (ENHANCEMENT_NONE, 'None'),
        (ENHANCEMENT_RESIZE, 'Resize'),
        (ENHANCEMENT_COMPRESSION, 'Compression'),
        (ENHANCEMENT_COLOR_CORRECTION, 'Color correction'),
        (ENHANCEMENT_DENOISE, 'Denoise'),
        (ENHANCEMENT_SHARPEN, 'Sharpen'),
        (ENHANCEMENT_SUPER_RESOLUTION, 'Super resolution'),
    ]

    # -- Provenance / trust status (spec items 8, 10) --------------------
    PROVENANCE_UNVERIFIED = 'unverified'
    PROVENANCE_ARTIST_DECLARED = 'artist_declared'
    PROVENANCE_VERIFIED = 'verified'  # only ever set by a real C2PA backend
    PROVENANCE_STATUS_CHOICES = [
        (PROVENANCE_UNVERIFIED, 'Unverified'),
        (PROVENANCE_ARTIST_DECLARED, 'Declared by artist'),
        (PROVENANCE_VERIFIED, 'Verified'),
    ]

    # -- Async processing state (spec item 7) -----------------------------
    PROCESSING_PENDING = 'pending'
    PROCESSING_PROCESSING = 'processing'
    PROCESSING_COMPLETED = 'completed'
    PROCESSING_FAILED = 'failed'
    PROCESSING_STATUS_CHOICES = [
        (PROCESSING_PENDING, 'Pending'),
        (PROCESSING_PROCESSING, 'Processing'),
        (PROCESSING_COMPLETED, 'Completed'),
        (PROCESSING_FAILED, 'Failed'),
    ]

    artwork = models.OneToOneField(Artwork, on_delete=models.CASCADE, related_name='provenance')

    # Original preservation. Never overwritten after first set (enforced in
    # services/pipeline.py).
    original_image = models.ImageField(upload_to='artworks/originals/', null=True, blank=True)
    original_file_hash = models.CharField(max_length=64, blank=True, null=True, db_index=True)
    original_width = models.PositiveIntegerField(null=True, blank=True)
    original_height = models.PositiveIntegerField(null=True, blank=True)
    original_file_size = models.PositiveBigIntegerField(null=True, blank=True)
    original_file_type = models.CharField(max_length=20, blank=True, null=True)
    original_uploaded_at = models.DateTimeField(null=True, blank=True)
    original_uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    # Creation classification + artist disclosure
    creation_method = models.CharField(max_length=32, choices=CREATION_METHOD_CHOICES, default=CREATION_UNKNOWN)
    ai_involvement = models.TextField(blank=True, default='')
    ai_tools_declared = models.CharField(max_length=255, blank=True, default='')
    artist_ai_declaration = models.JSONField(default=dict, blank=True)

    # Platform enhancement — the single "current" display derivative. Every
    # attempt (including failures) is also a ProvenanceEvent.
    enhancement_method = models.CharField(max_length=32, choices=ENHANCEMENT_METHOD_CHOICES,
                                          default=ENHANCEMENT_NONE)
    enhancement_model = models.CharField(max_length=100, blank=True, null=True)
    enhancement_model_version = models.CharField(max_length=50, blank=True, null=True)
    enhancement_scale = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    enhanced_image = models.ImageField(upload_to='artworks/enhanced/', null=True, blank=True)
    enhancement_processed_at = models.DateTimeField(null=True, blank=True)
    enhancement_source_asset_id = models.CharField(max_length=64, blank=True, null=True)
    enhancement_result_asset_id = models.CharField(max_length=64, blank=True, null=True)

    # Quality analysis snapshot — informational only, NEVER evidence of AI involvement.
    quality_metadata = models.JSONField(default=dict, blank=True)

    # Provenance / Content Credentials (spec item 8)
    provenance_status = models.CharField(max_length=32, choices=PROVENANCE_STATUS_CHOICES,
                                         default=PROVENANCE_UNVERIFIED)
    provenance_metadata = models.JSONField(default=dict, blank=True)
    provenance_created_at = models.DateTimeField(auto_now_add=True)

    # Async pipeline state (spec item 7)
    processing_status = models.CharField(max_length=16, choices=PROCESSING_STATUS_CHOICES,
                                         default=PROCESSING_PENDING)
    processing_error = models.TextField(blank=True, null=True)
    processing_completed_at = models.DateTimeField(null=True, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Asset Provenance'
        verbose_name_plural = 'Asset Provenance Records'

    def __str__(self):
        return f"Provenance for {self.artwork.title}"


class ProvenanceEvent(models.Model):
    """
    Append-only history (spec item 11). Rows are never updated or deleted
    through normal application code.
    """
    EVENT_UPLOADED = 'artwork_uploaded'
    EVENT_ORIGINAL_PRESERVED = 'original_preserved'
    EVENT_DECLARATION_SUBMITTED = 'artist_declaration_submitted'
    EVENT_QUALITY_ANALYZED = 'quality_analysis_completed'
    EVENT_DERIVATIVE_GENERATED = 'derivative_generated'
    EVENT_IMAGE_ENHANCED = 'image_enhanced'
    EVENT_METADATA_UPDATED = 'metadata_updated'
    EVENT_ARTWORK_PUBLISHED = 'artwork_published'

    EVENT_CHOICES = [
        (EVENT_UPLOADED, 'Artwork uploaded'),
        (EVENT_ORIGINAL_PRESERVED, 'Original preserved'),
        (EVENT_DECLARATION_SUBMITTED, 'Artist declaration submitted'),
        (EVENT_QUALITY_ANALYZED, 'Quality analysis completed'),
        (EVENT_DERIVATIVE_GENERATED, 'Derivative generated'),
        (EVENT_IMAGE_ENHANCED, 'Image enhanced'),
        (EVENT_METADATA_UPDATED, 'Metadata updated'),
        (EVENT_ARTWORK_PUBLISHED, 'Artwork published'),
    ]

    artwork = models.ForeignKey(Artwork, on_delete=models.CASCADE, related_name='provenance_events')
    event_type = models.CharField(max_length=64, choices=EVENT_CHOICES)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    actor_label = models.CharField(max_length=32, default='system')  # 'artist' | 'system' | 'staff'
    source_asset_hash = models.CharField(max_length=64, blank=True, null=True)
    result_asset_hash = models.CharField(max_length=64, blank=True, null=True)
    metadata = models.JSONField(default=dict, blank=True)
    integrity_hash = models.CharField(max_length=64, blank=True, null=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'Provenance Event'

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("ProvenanceEvent rows are append-only and cannot be edited.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("ProvenanceEvent rows are append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.artwork_id} - {self.event_type} - {self.created_at:%Y-%m-%d %H:%M}"


# ─────────────────────────────────────────────────────────────────────────
# Settings / search
# ─────────────────────────────────────────────────────────────────────────

class UserSettings(models.Model):
    """
    One row per user, created lazily on first GET /api/settings/. Auth
    identity (email, username, user_type) stays on CustomUser — this only
    holds preferences.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='settings',
    )

    # Profile
    language = models.CharField(max_length=8, default='en')
    show_collection = models.BooleanField(default=True)
    show_provenance = models.BooleanField(default=True)

    # Notifications
    notify_channel    = models.CharField(max_length=8, default='both')  # both|app|email|none
    notify_follows    = models.BooleanField(default=True)
    notify_likes      = models.BooleanField(default=True)
    notify_comments   = models.BooleanField(default=True)
    notify_sales      = models.BooleanField(default=True)
    notify_gallery    = models.BooleanField(default=True)
    notify_wallet     = models.BooleanField(default=True)
    notify_newsletter = models.BooleanField(default=False)

    # Privacy
    is_private          = models.BooleanField(default=False)
    discoverable        = models.BooleanField(default=True)
    indexable           = models.BooleanField(default=True)
    story_read_receipts = models.BooleanField(default=True)
    dm_policy           = models.CharField(max_length=10, default='everyone')  # everyone|following|verified|nobody

    # Payments
    currency      = models.CharField(max_length=3, default='USD')
    currency_auto = models.BooleanField(default=True)

    # Account lifecycle — see deactivate_account/delete_account in views.py
    deactivated_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Stories music picker
    music_genre_counts = models.JSONField(default=dict, blank=True)
    music_recent       = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = 'profiles_user_settings'

    def __str__(self):
        return f"Settings<{self.user.username}>"


BLOOM_BITS = 1 << 20  # 1,048,576 bits = 128 KB
BLOOM_BYTES = BLOOM_BITS // 8


class UsernameBloomFilter(models.Model):
    """
    One row, id always 1. `bits` is the raw bitset. See profiles/bloom.py
    for how it's built and queried — this model is just the storage.
    """
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    bits = models.BinaryField(default=bytes(BLOOM_BYTES))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "profiles_username_bloom_filter"

    def __str__(self):
        return f"UsernameBloomFilter (updated {self.updated_at})"


from django.db import models

KIND_CHOICES = [
    ("artwork", "Artwork"),
    ("post", "Post"),
    ("profile", "Artist profile"),
]

CHANNEL_CHOICES = [
    ("link", "Plain link"),
    ("copy", "Copied link"),
    ("native", "Native share sheet"),
    ("instagram_story", "Instagram Story"),
    ("whatsapp_status", "WhatsApp Status"),
    ("download", "Story image download"),
]


class ShareEvent(models.Model):
    """A user pressed a share action. Anonymous by design (no auth required)."""

    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    object_id = models.CharField(max_length=64, db_index=True)  # id, or username for profiles
    channel = models.CharField(max_length=24, choices=CHANNEL_CHOICES)
    ref = models.CharField(max_length=150, blank=True, default="")  # sharer's username (client-reported)
    visitor_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["kind", "object_id", "channel"])]

    def __str__(self):
        return f"{self.kind}:{self.object_id} via {self.channel}"


class ReferralVisit(models.Model):
    """Someone landed on a shared link (?utm_medium=share[&ref=...])."""

    ref = models.CharField(max_length=150, blank=True, default="", db_index=True)
    channel = models.CharField(max_length=64, blank=True, default="")
    campaign = models.CharField(max_length=64, blank=True, default="")
    landing_path = models.CharField(max_length=255)
    visitor_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.ref or 'anon'} → {self.landing_path}"


# ── Append to the END of profiles/models.py ─────────────────────────────
from django.conf import settings
from django.db import models


class InvitationRequest(models.Model):
    """A request submitted on the public /invitation form, reviewed in Admin."""

    class Status(models.TextChoices):
        NEW = 'new', 'New'
        REVIEWING = 'reviewing', 'Reviewing'
        APPROVED = 'approved', 'Approved'
        DECLINED = 'declined', 'Declined'

    # What the visitor submitted
    name = models.CharField(max_length=120)
    email = models.EmailField()
    interest = models.CharField(max_length=280)
    artwork_types = models.JSONField(default=list, blank=True)   # e.g. ["Painting", "Sculpture"]
    budget_range = models.CharField(max_length=60, blank=True)   # optional

    # Admin review
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    admin_notes = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='+',
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} <{self.email}> [{self.status}]'

from datetime import timedelta
from django.utils import timezone


class Invitation(models.Model):
    """A secure, single-use invitation issued after approval."""

    request = models.OneToOneField(
        InvitationRequest,
        on_delete=models.CASCADE,
        related_name="invitation",
    )

    email = models.EmailField(db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)

    expires_at = models.DateTimeField()
    redeemed_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_valid(self):
        return (
            self.redeemed_at is None
            and self.revoked_at is None
            and self.expires_at > timezone.now()
        )

    def __str__(self):
        return f"Invitation for {self.email}"