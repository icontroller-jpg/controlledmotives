from django.utils import timezone
from django.db import models
from django.contrib.auth.models import AbstractUser, Group, Permission
from django.core.exceptions import ValidationError
from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import json
import requests

import datetime

my_date = timezone.make_aware(datetime.datetime.now())
# Subscription Plan Model


class CustomUser(AbstractUser):
    email             = models.EmailField(unique=True)
    google_id         = models.CharField(max_length=255, null=True, blank=True)
    profile_image_url = models.URLField(null=True, blank=True)
    is_artist         = models.BooleanField(default=False)
    wallet_address    = models.CharField(max_length=42, blank=True, null=True)
    is_collector      = models.BooleanField(default=False, blank=True, null=True)
    previous_username = models.CharField(max_length=150, blank=True)
    has_chosen_type = models.BooleanField(default=False)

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

    gallery_name = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    city = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )
    is_verified  = models.BooleanField(default=False)  # manually verified by admin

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

# Thrift Store Item Model
class ThriftStoreItem(models.Model):
    name = models.CharField(max_length=255)  # Item name
    description = models.TextField()  # Item description
    price = models.DecimalField(max_digits=10, decimal_places=2)  # Item price
    image = models.ImageField(upload_to='thrift_store_items/')  # Image of the item
    created_at = models.DateTimeField(auto_now_add=True)  # Auto timestamp for creation
    updated_at = models.DateTimeField(auto_now=True)  # Auto timestamp for updates

    objects = models.Manager()


    def __str__(self):
        return self.name


class EmailAddress(models.Model):
    email = models.EmailField(unique=True)  # Remove conditionally unique constraints

class ExhibitionPlan(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    duration_days = models.PositiveIntegerField()  # Duration in days
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

# Feedback Model
class Feedback(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feedback")  # User giving feedback
    rating = models.PositiveSmallIntegerField(choices=[(i, i) for i in range(1, 6)])  # Rating (1 to 5)
    comment = models.TextField(blank=True, null=True)  # Optional comment
    created_at = models.DateTimeField(auto_now_add=True)  # Auto timestamp for creation
    is_helpful = models.PositiveIntegerField(default=0)  # Track how many users found this feedback helpful
    is_visible = models.BooleanField(default=True)  # If feedback is visible to other users
    source = models.CharField(max_length=50, choices=[('website', 'Website'), ('mobile', 'Mobile')], default='website')  # Where the feedback came from
    admin_notes = models.TextField(blank=True, null=True)
    is_flagged = models.BooleanField(default=False)  # Flag for inappropriate or spammy feedback
    helpful = models.BooleanField(default=False)

    objects = models.Manager()

    def __str__(self):
        return f"Feedback from {self.user} - Rating: {self.rating}"

    def mark_as_helpful(self):
        """Method to increment the helpful count."""
        self.is_helpful += 1
        self.save()

    def flag_as_inappropriate(self):
        """Method to flag feedback as inappropriate."""
        self.is_flagged = True
        self.save()

    def unflag_feedback(self):
        """Method to remove the inappropriate flag."""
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
        related_name='gallery_roster',  # gallery.gallery_roster.all()
        limit_choices_to={'user_type': 'gallery'},
    )
    artist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='gallery_memberships',  # artist.gallery_memberships.all()
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING)
    invited_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('gallery', 'artist')
        ordering = ['-invited_at']

    def __str__(self):
        return f"{self.gallery.username} → {self.artist.username} [{self.status}]"



# Models for Art and Moments
class Moment(models.Model):
    title = models.CharField(max_length=255)  # Moment title
    description = models.TextField(blank=True, null=True)  # Optional description
    image = models.ImageField(upload_to='aesthetic_moments/')  # Associated image
    created_at = models.DateTimeField(auto_now_add=True)  # Auto timestamp for creation

    objects = models.Manager()


    def __str__(self):
        return self.title


class ArtGallery(models.Model):
    title = models.CharField(max_length=255)  # Gallery title
    description = models.TextField(blank=True, null=True)  # Optional description
    image = models.ImageField(upload_to='art_galleries/')  # Gallery image
    created_at = models.DateTimeField(auto_now_add=True)  # Auto timestamp for creation
    users_who_flowered = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='flowered', blank=True)

    # NFT & Blockchain fields
    is_tokenized = models.BooleanField(default=False)  # Whether the artwork is tokenized
    blockchain_txn_hash = models.CharField(max_length=255, blank=True, null=True, unique=True)  # Transaction hash
    blockchain_address = models.CharField(max_length=255, blank=True, null=True)  # Address storing the NFT
    blockchain_network = models.CharField(
        max_length=50,
        choices=[
            ('Ethereum', 'Ethereum'),
            ('Polygon', 'Polygon'),
            ('Solana', 'Solana'),
            ('Tezos', 'Tezos'),
        ],
        default='Ethereum'
    )  # Blockchain network used

    # New Fields
    price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)  # Artwork price
    txn_hash = models.CharField(max_length=255, blank=True, null=True, unique=True)  # Transaction hash for sales

    objects = models.Manager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


    # Static File Model for File Management
class StaticFile(models.Model):
    file_name = models.CharField(max_length=255)  # File name
    file_path = models.CharField(max_length=255)  # Path to the file
    description = models.TextField(blank=True, null=True)  # Optional description

    objects = models.Manager()

    def __str__(self):
        return self.file_name


    # Models for Artworks
class AbstractArtwork(models.Model):
    title = models.CharField(max_length=255)  # Artwork title
    description = models.TextField(blank=True, null=True)  # Optional description
    image = models.ImageField(upload_to='abstract_artworks/')  # Artwork image
    created_at = models.DateTimeField(auto_now_add=True)  # Auto timestamp for creation

    def __str__(self):
        return self.title

    objects = models.Manager()


class DrawingArtwork(models.Model):
    title = models.CharField(max_length=255)  # Drawing title
    description = models.TextField(blank=True, null=True)  # Optional description
    image = models.ImageField(upload_to='drawing_artworks/')  # Associated image
    created_at = models.DateTimeField(auto_now_add=True)  # Auto timestamp for creation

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

    profile_picture = models.ImageField(
        upload_to='artist_profiles/'
    )

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES
    )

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


class FineArt(models.Model):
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

    def save(self, *args, **kwargs):
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(timezone.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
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

    def __str__(self):
        return self.title



    class Meta:
        verbose_name = "Fine Art"
        verbose_name_plural = "Fine Arts"

class VirtualInteractiveArt(models.Model):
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

    def save(self, *args, **kwargs):
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(timezone.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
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

    def __str__(self):
        return self.title



    class Meta:
        verbose_name = "Fine Art"
        verbose_name_plural = "Fine Arts"

class PhotographyContent(models.Model):
    CATEGORY_CHOICES = [
        ('fine-art', 'Fine Art Photography'),
        ('cinematic', 'Cinematic Photography'),
        ('experimental', 'Experimental Photography'),
        ('video', 'Short Films & Video Art'),
    ]

    # Existing fields
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)

    # New fields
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

    # NFT-related fields (optional, based on ConceptualMixedMedia)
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

    def save(self, *args, **kwargs):
        # Handle mint_date timezone
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(timezone.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        # Generate NFT URL and fetch metadata if applicable
        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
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

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Photography Content"
        verbose_name_plural = "Photography Content"



class ConceptualMixedMedia(models.Model):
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

    def save(self, *args, **kwargs):
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(timezone.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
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

    def __str__(self):
        return self.title

    class Meta:
        db_table = "profiles_conceptualmixedmedia"
        verbose_name = "Conceptual & Mixed Media"
        verbose_name_plural = "Conceptual & Mixed Media"


class AbstractArt(models.Model):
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

    def save(self, *args, **kwargs):
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(timezone.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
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

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Abstract Art"
        verbose_name_plural = "Abstract Arts"

class FashionArt(models.Model):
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
        related_name="fashionart_as_artist"  # Unique related_name
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="fashionart_as_user"  # Unique related_name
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

    def save(self, *args, **kwargs):
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(timezone.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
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

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = "Fashion Art"
        verbose_name_plural = "Fashion Arts"




class DrawingArt(models.Model):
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

    def save(self, *args, **kwargs):
        if self.mint_date:
            if isinstance(self.mint_date, str):
                self.mint_date = timezone.make_aware(timezone.datetime.fromisoformat(self.mint_date))
            elif timezone.is_naive(self.mint_date):
                self.mint_date = timezone.make_aware(self.mint_date)

        if self.is_nft and self.nft_contract_address and self.nft_token_id:
            self.nft_url = f"https://opensea.io/assets/{self.nft_contract_address}/{self.nft_token_id}"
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

    # ─────────────────────────────
    # SALE / INVENTORY
    # ─────────────────────────────

    is_for_sale = models.BooleanField(default=False)

    is_sold = models.BooleanField(default=False)

    # For editions
    edition_total = models.PositiveIntegerField(
        blank=True,
        null=True
    )

    edition_sold = models.PositiveIntegerField(
        default=0
    )

    # ─────────────────────────────
    # PLATFORM FLAGS
    # ─────────────────────────────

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

    # ─────────────────────────────
    # BLOCKCHAIN
    # ─────────────────────────────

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

    contract_address = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    mint_date = models.DateTimeField(
        blank=True,
        null=True
    )

    nft_contract_address = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    nft_token_id = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    is_nft = models.BooleanField(default=False)

    nft_url = models.URLField(
        blank=True,
        null=True
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='artworks_bought',
    )

    razorpay_payment_id = models.CharField(max_length=64, blank=True, null=True)
    category = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    def __str__(self):
        return self.title


class ArtworkImage(models.Model):
    """
    Multi-image support for Artwork, with ordering and a single cover
    image. Frontend drag-and-drop reordering maps directly onto `order`;
    the cover picker maps onto `is_cover`.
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
            # Enforce single-cover invariant at the model layer, not just
            # in the view — anything that ever creates an ArtworkImage
            # directly (admin, a script, a future endpoint) gets this for
            # free instead of needing to remember to unset the old cover.
            ArtworkImage.objects.filter(artwork=self.artwork).exclude(pk=self.pk).update(is_cover=False)

    def __str__(self):
        return f"{self.artwork.title} image #{self.order}{' (cover)' if self.is_cover else ''}"



class Edition(models.Model):
    """
    One numbered, individually-owned/mintable copy of an Artwork.

    Both sale types go through this table — a Unique (1/1) artwork gets
    exactly one Edition row (edition_number=1), a Limited Edition of N
    gets N rows. This means ownership, inventory, and NFT minting all
    have one code path regardless of sale_type, instead of a Unique-only
    path and a separate Edition-only path that would drift apart over
    time as features get added.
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

    # NFT / blockchain — per-edition, since each numbered copy mints as
    # its own token, not the artwork as a whole.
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

    # ──────────────────────────────────────────────
    # Artwork — patch the EXISTING class (don't replace it wholesale, this
    # model already has price/blockchain/nft/edition_total/edition_sold
    # fields worth keeping — just adding to it)
    # ──────────────────────────────────────────────
    #
    # Add these inside the existing Artwork class body:

    SALE_TYPE_UNIQUE = 'unique'
    SALE_TYPE_EDITION = 'edition'
    SALE_TYPE_CHOICES = [
        (SALE_TYPE_UNIQUE, 'Unique (1/1)'),
        (SALE_TYPE_EDITION, 'Limited Edition'),
    ]
    sale_type = models.CharField(max_length=10, choices=SALE_TYPE_CHOICES, default=SALE_TYPE_UNIQUE)

    # edition_total / edition_sold already exist on this model — reused
    # as-is. edition_total is required when sale_type == 'edition', and
    # forced to 1 when sale_type == 'unique' (see clean() below).

    def clean(self):
        if self.sale_type == self.SALE_TYPE_EDITION:
            if not self.edition_total or self.edition_total < 1:
                raise ValidationError({'edition_total': 'Required (and >= 1) when sale_type is "edition".'})
        else:
            self.edition_total = 1

    def create_editions(self):
        """
        Generates this artwork's Edition inventory rows. Call once, right
        after the Artwork itself is first saved. Idempotent — safe to
        call again (e.g. from a data-migration backfill script) since it
        no-ops if editions already exist, rather than risking duplicates.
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
        Resolves to the explicit cover ArtworkImage if one's set,
        otherwise the first uploaded image, otherwise falls back to the
        legacy single `image` field for artworks created before this
        redesign (or via any path that still only sets that field).
        """
        cover = self.images.filter(is_cover=True).first() or self.images.first()
        if cover:
            return cover.image.url
        return self.image.url if self.image else None

    @property
    def available_editions_count(self):
        return self.editions.filter(status=Edition.STATUS_AVAILABLE).count()


class SecureFile(models.Model):
    name = models.CharField(max_length=255)
    encrypted_content = models.BinaryField()  # Store encrypted data as binary

    def save(self, *args, **kwargs):
        if self.name:
            self.encrypted_content = encrypt_data(self.name)  # Encrypt before saving
        super().save(*args, **kwargs)

    def get_decrypted_content(self):
        """Decrypt the stored encrypted data"""
        return decrypt_data(self.encrypted_content)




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
        return f"{self.cinematography.title} in {self.gallery.name}"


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
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    blockchain = models.CharField(max_length=100, choices=[
        ('ethereum', 'Ethereum'),
        ('polygon', 'Polygon'),
        ('solana', 'Solana'),
        ('other', 'Other')
    ], blank=True, null=True)
    transaction_hash = models.CharField(max_length=255, null=True, blank=True)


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
    related_artwork = models.ForeignKey(  # Renamed from 'artwork'
        ArtGallery,
        on_delete=models.CASCADE,
        related_name='related_flowered_set'
    )
    flowered_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()


class FlowerGiver(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)  # Dynamically points to the user model
    artwork = models.ForeignKey(ArtGallery, on_delete=models.CASCADE)
    has_given = models.BooleanField(default=False)  # Track if user has given a flower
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
        return f"{self.name} - Token {self.token_id}"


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
    name = models.CharField(max_length=100)  # Name of the subscription plan
    price = models.DecimalField(max_digits=10, decimal_places=2)  # Price of the plan
    duration_days = models.IntegerField()  # Duration of the plan in days
    created_at = models.DateTimeField(auto_now_add=True)  # Auto timestamp for creation
    updated_at = models.DateTimeField(auto_now=True)  # Auto timestamp for updates
    features = models.TextField(default='No features specified')  # Description of features
    stripe_price_id = models.CharField(max_length=100, blank=True, null=True)  # Stripe Price ID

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
        """Check if subscription is still active"""
        return self.is_active and self.end_date and self.end_date > now()

    def __str__(self):
        return f"{self.user.username} - {self.plan.name if self.plan else 'No Plan'}"


# Profile Model
class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    profile_picture = models.ImageField(upload_to='profile_pics/', blank=True, null=True)  # Profile picture
    bio = models.TextField(blank=True, null=True)  # Bio
    post_count = models.PositiveIntegerField(default=0)  # Total number of posts
    total_flowers = models.PositiveIntegerField(default=0)  # Total flowers received
    is_major = models.BooleanField(default=False)  # Major artist flag
    is_active = models.BooleanField(default=True)
    objects = ProfileManager()

    def update_post_count(self):
        self.post_count = Post.objects.filter(user=self.user).count()
        self.save(update_fields=['post_count'])

    def clean(self):
        self.total_flowers = self.total_flowers or 0
        self.is_major = self.total_flowers > 100

        """Validates the profile and automatically sets is_major based on total_flowers."""
        if self.total_flowers > 100:
            self.is_major = True
        else:
            self.is_major = False

        if self.total_flowers < 0:
            raise ValidationError("Total flowers cannot be negative.")

        super().clean()

    def save(self, *args, **kwargs):
        """Ensure the profile is validated before saving."""
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username}'s Profile"


class BlockchainWallet(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    address = models.CharField(max_length=255, unique=True)
    private_key = models.TextField()  # Encrypt before storing!
    created_at = models.DateTimeField(auto_now_add=True)
    encrypted_private_key = models.TextField()

    def __str__(self):
        return f"{self.user.username} - {self.address}"


class Wallet(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    address = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return f"{self.user.username} - {self.address}"

from django.db import models

class ArtType(models.Model):
    label = models.CharField(max_length=100)

    def __str__(self):
        return self.label




class EthereumTransaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)  # Track the sender
    to_address = models.CharField(max_length=255)  # Receiver's wallet address
    amount = models.DecimalField(max_digits=18, decimal_places=8)  # Amount sent
    txn_hash = models.CharField(max_length=255, unique=True)  # Blockchain transaction hash
    status = models.CharField(max_length=20, choices=[("pending", "Pending"), ("confirmed", "Confirmed")],
                              default="pending")
    created_at = models.DateTimeField(auto_now_add=True)  # Timestamp when transaction was created

    def __str__(self):
        return f"Tx {self.txn_hash} - {self.amount} ETH"


class Painting(models.Model):
    title = models.CharField(max_length=255)
    image = models.ImageField(upload_to='paintings/')
    premiere_end_date = models.DateTimeField(null=True, blank=True)
    description = models.TextField(null=True, blank=True)

    objects = models.Manager()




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

    # Other fields...
    def __str__(self):
        return self.content[:50]

    objects = PostManager()

    def __str__(self):
        return self.title

    def generate_caption(self):
        """Generate an AI-based caption using the post's content and title."""
        try:
            # Customize the prompt for better caption generation
            prompt = (
                f"You're an AI expert in generating captions for artistic expression. "
                f"Given the title: '{self.title}' and content: '{self.content}', "
                "write a creative and engaging caption suitable for a social media post."
            )

            # Use OpenAI's GPT model to generate the caption
            response = openai.Completion.create(
                engine="text-davinci-003",  # Or use 'gpt-4' if available
                prompt=prompt,
                max_tokens=50,  # Adjust token limit for brevity
                temperature=0.7  # Adjust for more creativity (0.7 is a good balance)
            )

            # Extract and set the generated caption
            self.caption = response.choices[0].text.strip()
            return self.caption

        except Exception as e:
            # Handle errors (fallback to a default caption if AI fails)
            self.caption = "Check out this amazing post!"
            print(f"AI Caption Generation Error: {e}")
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
        Gives a flower to an artwork from the current user.
        Prevents duplicate flower-giving if needed.
        """
        if not artwork:
            return {"success": False, "message": "Artwork does not exist."}

        # Prevent duplicate flowers (optional)
        existing_flower = Appreciation.objects.filter(user=self.user, artwork=artwork).first()
        if existing_flower:
            return {"success": False, "message": "You have already given a flower to this artwork."}

        # Create a new appreciation (flower)
        flower = Appreciation.objects.create(user=self.user, artwork=artwork)
        return {"success": True, "message": "Flower given successfully!", "flower_id": flower.id}


def give_flower_view(request, artwork_id):
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "message": "User must be logged in."}, status=403)

    try:
        artwork = Artwork.objects.get(id=artwork_id)
    except Artwork.DoesNotExist:
        return JsonResponse({"success": False, "message": "Artwork not found."}, status=404)

    flower_manager = FlowerGiverManager(request.user)
    result = flower_manager.give_flower(artwork)
    return JsonResponse(result)


@csrf_exempt
def signup(request):
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            username = data.get("username")
            email = data.get("email")
            password = data.get("password")
            full_name = data.get("full_name", "").strip()

            if not full_name or " " not in full_name:
                return JsonResponse({"error": "Please enter your full name."}, status=400)

            first_name, last_name = full_name.split(" ", 1)  # Splitting full name into first & last name

            if User.objects.filter(username=username).exists():
                return JsonResponse({"error": "Username already taken!"}, status=400)

            if User.objects.filter(email=email).exists():
                return JsonResponse({"error": "Email already in use!"}, status=400)

            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name
            )
            return JsonResponse({"success": "Account created successfully!"})

        except Exception as e:
            return JsonResponse({"error": "Something went wrong!"}, status=500)

    return JsonResponse({"error": "Invalid request"}, status=400)

class Like(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()




class Rating(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    value = models.IntegerField(choices=[(i, i) for i in range(1, 6)])
    created_at = models.DateTimeField(auto_now_add=True)


class AestheticMoment(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    video = models.FileField(upload_to='posts/videos/', blank=True, null=True)  # Video field
    caption = models.TextField()  # Caption for the video
    created_at = models.DateTimeField(auto_now_add=True)
    blockchain_address = models.CharField(max_length=42, blank=True,                                  help_text="Blockchain wallet address for this moment")
    transaction_id = models.CharField(max_length=100, blank=True, help_text="Transaction ID for NFT minting")

    objects = models.Manager()

    def __str__(self):
        return f"{self.user.username}'s aesthetic moment: {self.caption[:20]}"  # Show first 20 chars of caption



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
    post = models.ForeignKey(Post, on_delete=models.CASCADE, null=True, blank=True)
    actor      = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sent_notifications', null=True, blank=True)
    notif_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES)
    artwork    = models.ForeignKey('Artwork', on_delete=models.CASCADE, null=True, blank=True)
    message    = models.TextField(blank=True)
    read       = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

class SavedArtwork(models.Model):
    user        = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_artworks')
    artwork_id  = models.CharField(max_length=255)   # the catalogue item's string id
    saved_at    = models.DateTimeField(auto_now_add=True)
    artwork_data = models.JSONField(default=dict)  # ← store full item

    class Meta:
        unique_together = ('user', 'artwork_id')
        ordering = ['-saved_at']

    def __str__(self):
        return f"{self.user.username} saved {self.artwork_id}"


import uuid
from django.db import transaction


class FiatWallet(models.Model):
    """
    Mirrors BlockchainWallet, but for the user's spendable USD balance.
    Kept separate from CustomUser so balance writes don't lock the user row
    (auth/session reads happen constantly; balance writes should be isolated).
    """
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='fiat_wallet')
    balance_usd = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - ${self.balance_usd}"

    @classmethod
    def credit(cls, user, amount):
        """
        Atomically adds `amount` to the user's balance. Uses select_for_update
        so two concurrent webhook deliveries for the same user can't race.
        Returns the new balance.
        """
        with transaction.atomic():
            wallet, _ = cls.objects.select_for_update().get_or_create(user=user)
            wallet.balance_usd = wallet.balance_usd + amount
            wallet.save(update_fields=['balance_usd', 'updated_at'])
            return wallet.balance_usd


class Deposit(models.Model):
    """
    One row per deposit attempt, for both Binance Pay and Paynow.
    `reference` is the value we hand to the payment provider and the value
    the frontend polls on — the API layer exposes it as `prepay_id` so the
    existing Deposit.jsx frontend doesn't need to change.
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

    reference = models.CharField(max_length=64, unique=True)  # our order id, sent to the provider
    poll_url = models.URLField(blank=True, null=True)  # Paynow: where we check status
    redirect_url = models.URLField(blank=True, null=True)  # Paynow card / Binance web fallback
    prepay_id = models.CharField(max_length=100, blank=True, null=True)  # Binance order id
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


from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError

from .models import Artwork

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

    # Original preservation. Never overwritten after first set (enforced
    # in services/pipeline.py, not here, so a Django admin edit isn't
    # silently blocked -- but every normal code path goes through the
    # pipeline / ProvenanceService only).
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

    # Platform enhancement -- tracks the single "current" display
    # derivative. Every enhancement *attempt* (including failed ones) is
    # additionally recorded as a ProvenanceEvent below, so history isn't
    # lost even though this only holds the latest successful one.
    enhancement_method = models.CharField(max_length=32, choices=ENHANCEMENT_METHOD_CHOICES,
                                          default=ENHANCEMENT_NONE)
    enhancement_model = models.CharField(max_length=100, blank=True, null=True)
    enhancement_model_version = models.CharField(max_length=50, blank=True, null=True)
    enhancement_scale = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    enhanced_image = models.ImageField(upload_to='artworks/enhanced/', null=True, blank=True)
    enhancement_processed_at = models.DateTimeField(null=True, blank=True)
    enhancement_source_asset_id = models.CharField(max_length=64, blank=True, null=True)
    enhancement_result_asset_id = models.CharField(max_length=64, blank=True, null=True)

    # Quality analysis snapshot (spec item 5) -- informational only,
    # NEVER used anywhere as evidence of AI involvement.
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
    Append-only history (spec item 11). Rows are never updated or
    deleted through normal application code -- see save()/delete()
    below -- so the event log stays a faithful record.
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


class UserSettings(models.Model):
    """
    One row per user, created lazily on first GET /api/settings/ (mirrors
    get_or_create_balance in wallet/models.py). Auth identity (email,
    username, user_type) stays on CustomUser — this only holds preferences.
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
    discoverable         = models.BooleanField(default=True)
    indexable             = models.BooleanField(default=True)
    story_read_receipts   = models.BooleanField(default=True)
    dm_policy              = models.CharField(max_length=10, default='everyone')  # everyone|following|verified|nobody

    # Payments
    currency      = models.CharField(max_length=3, default='USD')
    currency_auto = models.BooleanField(default=True)

    # Account lifecycle — see deactivate_account/delete_account in views.py
    deactivated_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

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
    One row, id always 1. `bits` is the raw bitset, read/written as a
    Python bytearray. See profiles/bloom.py for how it's built and
    queried — this model is just the storage.
    """
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    bits = models.BinaryField(default=bytes(BLOOM_BYTES))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "profiles_username_bloom_filter"

    def __str__(self):
        return f"UsernameBloomFilter (updated {self.updated_at})"
