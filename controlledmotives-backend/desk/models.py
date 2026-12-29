import uuid
from datetime import timedelta

from django.db import models
from django.utils import timezone


class Member(models.Model):
    """
    A gatekeeper. Deliberately NOT a CustomUser: social accounts get a public
    artist profile, a wallet and appear in public user search.
    """
    ROLE_CHOICES = [
        ('art_advisor', 'Independent art advisor'),
        ('private_banker', 'Private banker'),
        ('family_office', 'Family office manager'),
        ('estate_counsel', 'Estate lawyer'),
        ('gallery', 'Gallery director'),
    ]
    STATUS_CHOICES = [('pending', 'Pending verification'), ('verified', 'Verified'),
                      ('suspended', 'Suspended')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=128)
    full_name = models.CharField(max_length=120)
    firm = models.CharField(max_length=160)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    verified_at = models.DateTimeField(null=True, blank=True)
    is_operator = models.BooleanField(default=False, help_text='May invite and verify members. Set only from the command line.')

    brand_name = models.CharField(max_length=120, blank=True)
    brand_accent = models.CharField(max_length=7, default='#6B5A3E')
    brand_contact = models.CharField(max_length=200, blank=True)

    failed_logins = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    is_authenticated = True
    is_anonymous = False

    def __str__(self):
        return f'{self.full_name} ({self.firm})'


class Invitation(models.Model):
    code_hash = models.CharField(max_length=64, unique=True)
    email = models.EmailField(help_text='Only this address can redeem the code.')
    role = models.CharField(max_length=20, choices=Member.ROLE_CHOICES)
    expires_at = models.DateTimeField()
    redeemed_by = models.OneToOneField(Member, null=True, blank=True, on_delete=models.SET_NULL)
    redeemed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class MemberSession(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='sessions')
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class Work(models.Model):
    """An advisor's private inventory record. Never exposed publicly."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='works')
    artist_name = models.CharField(max_length=160)
    title = models.CharField(max_length=240)
    year = models.PositiveIntegerField(null=True, blank=True)
    medium = models.CharField(max_length=240, blank=True)
    dimensions = models.CharField(max_length=160, blank=True)
    edition = models.CharField(max_length=120, blank=True)
    signature = models.CharField(max_length=240, blank=True)
    description = models.TextField(blank=True)
    provenance = models.JSONField(default=list, blank=True)    # [{from_year,to_year,holder,note}]
    exhibitions = models.JSONField(default=list, blank=True)   # [{year,venue,title}]
    literature = models.TextField(blank=True)
    condition_summary = models.TextField(blank=True)
    condition_date = models.DateField(null=True, blank=True)
    condition_by = models.CharField(max_length=160, blank=True)
    price_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    price_currency = models.CharField(max_length=3, default='USD')
    internal_notes = models.TextField(blank=True)             # never leaves the desk
    source_artwork_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)  # platform collection origin
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']


class WorkImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name='images')
    path = models.CharField(max_length=255)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class ViewingRoom(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='rooms')
    title = models.CharField(max_length=160)
    note = models.TextField(blank=True)
    nda_text = models.TextField()
    allow_dossier = models.BooleanField(default=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def state(self):
        if self.revoked_at:
            return 'revoked'
        return 'expired' if self.expires_at <= timezone.now() else 'live'


class RoomItem(models.Model):
    PRICE_MODES = [('hidden', 'No price line'), ('on_request', 'Price on request'),
                   ('shown', 'Show a price to this room')]
    room = models.ForeignKey(ViewingRoom, on_delete=models.CASCADE, related_name='items')
    work = models.ForeignKey(Work, on_delete=models.PROTECT, related_name='room_items')
    position = models.PositiveSmallIntegerField(default=0)
    price_mode = models.CharField(max_length=10, choices=PRICE_MODES, default='on_request')
    price_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    price_currency = models.CharField(max_length=3, default='USD')

    class Meta:
        ordering = ['position', 'id']
        unique_together = [('room', 'work')]


class Recipient(models.Model):
    """One link + one passphrase per person, so activity is attributable."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(ViewingRoom, on_delete=models.CASCADE, related_name='recipients')
    label = models.CharField(max_length=120)
    link_nonce = models.CharField(max_length=32)
    token_hash = models.CharField(max_length=64, unique=True)
    passphrase_hash = models.CharField(max_length=128)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class ViewerSession(models.Model):
    recipient = models.ForeignKey(Recipient, on_delete=models.CASCADE, related_name='sessions')
    token_hash = models.CharField(max_length=64, unique=True)
    device_hash = models.CharField(max_length=64)
    nda_accepted = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    last_beat_at = models.DateTimeField(null=True, blank=True)
    last_beat_item = models.ForeignKey(RoomItem, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)


class NdaAcceptance(models.Model):
    recipient = models.ForeignKey(Recipient, on_delete=models.CASCADE, related_name='acceptances')
    typed_name = models.CharField(max_length=120)
    text_sha256 = models.CharField(max_length=64)
    accepted_at = models.DateTimeField(auto_now_add=True)


class Engagement(models.Model):
    """No IP addresses or user-agent strings are stored."""
    KINDS = [('open', 'Opened'), ('nda', 'Accepted terms'), ('dwell', 'Viewing time'),
             ('dossier', 'Downloaded dossier'), ('enquiry', 'Asked about a work'),
             ('bad_pass', 'Wrong passphrase')]
    recipient = models.ForeignKey(Recipient, on_delete=models.CASCADE, related_name='events')
    item = models.ForeignKey(RoomItem, null=True, blank=True, on_delete=models.CASCADE)
    kind = models.CharField(max_length=10, choices=KINDS)
    seconds = models.PositiveIntegerField(default=0)
    message = models.CharField(max_length=500, blank=True)
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['recipient', 'kind'])]


BANDS = [('b1', 'Under 250k'), ('b2', '250k – 1m'), ('b3', '1m – 5m'),
         ('b4', '5m – 20m'), ('b5', 'Above 20m')]
CATEGORIES = [('painting', 'Painting'), ('sculpture', 'Sculpture'), ('works_on_paper', 'Works on paper'),
              ('photography', 'Photography'), ('design', 'Design'), ('other', 'Other')]
REGIONS = [('undisclosed', 'Undisclosed'), ('europe', 'Europe'), ('uk', 'United Kingdom'),
           ('americas', 'Americas'), ('mideast', 'Middle East'), ('asia', 'Asia-Pacific'),
           ('africa', 'Africa')]


def default_whisper_expiry():
    return timezone.now() + timedelta(days=30)


class WhisperPost(models.Model):
    """Anonymous to other members. No title, no image: nothing that can 'burn' a work."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    author = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='whispers')
    kind = models.CharField(max_length=3, choices=[('wtb', 'Want to buy'), ('ats', 'Available to sell')])
    artist_name = models.CharField(max_length=160)
    artist_key = models.CharField(max_length=160, db_index=True)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    year_from = models.PositiveIntegerField(null=True, blank=True)
    year_to = models.PositiveIntegerField(null=True, blank=True)
    band = models.CharField(max_length=2, choices=BANDS)
    region = models.CharField(max_length=20, choices=REGIONS, default='undisclosed')
    note = models.CharField(max_length=280, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(default=default_whisper_expiry)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class WhisperIntro(models.Model):
    post = models.ForeignKey(WhisperPost, on_delete=models.CASCADE, related_name='intros')
    sender = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='intros_sent')
    message = models.CharField(max_length=500)
    status = models.CharField(max_length=10, default='pending',
                              choices=[('pending', 'Pending'), ('accepted', 'Accepted'),
                                       ('declined', 'Declined')])
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = [('post', 'sender')]


class AuditEntry(models.Model):
    member = models.ForeignKey(Member, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=60)
    object_ref = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


from .models_vault import *  # noqa: E402,F401,F403  (Phase 2 models)
from .models_deal import *  # noqa: E402,F401,F403  (Phase 3 models)
from .models_catalogue import *  # noqa: E402,F401,F403  (platform collection listings)