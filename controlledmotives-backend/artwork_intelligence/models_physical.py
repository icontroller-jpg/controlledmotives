"""
artwork_intelligence/models_physical.py

Ties a physical artwork to its identity card, in two ways a collector can check without logging in:

  * PhysicalTag        - a secure NFC chip (NTAG 424 DNA) hidden in the frame or stretcher. Every tap produces a fresh
                         signed code, so a copied link or photo of the link fails.
  * SurfaceFingerprint - a macro photo of a marked area, kept as a texture signature. Supporting evidence only.

VerificationScan is an append-only log of every check, for dispute and abuse review.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from .models import AppendOnlyModel, ArtworkIdentity

User = settings.AUTH_USER_MODEL


class PhysicalTag(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        LOST = "lost", "Reported lost or stolen"
        REVOKED = "revoked", "Revoked (damaged, replaced or compromised)"

    identity = models.ForeignKey(ArtworkIdentity, on_delete=models.PROTECT, related_name="physical_tags")
    uid = models.CharField(max_length=14, unique=True, help_text="The chip's 7-byte serial, 14 upper-case hex characters.")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    status_note = models.CharField(max_length=255, blank=True, default="")
    last_counter = models.PositiveIntegerField(null=True, blank=True, help_text="Highest read counter accepted so far.")
    last_seen_at = models.DateTimeField(null=True, blank=True)
    registered_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    registered_at = models.DateTimeField(default=timezone.now, editable=False)

    def __str__(self):
        return f"{self.uid} ({self.status}) for identity {self.identity_id}"


class SurfaceFingerprint(models.Model):
    identity = models.ForeignKey(ArtworkIdentity, on_delete=models.PROTECT, related_name="surface_fingerprints")
    region_note = models.CharField(max_length=200, help_text="Where to photograph, e.g. 'lower-right corner, 3 cm from the edge'.")
    descriptor = models.BinaryField(help_text="Texture signature (128x128 values), not a picture.")
    image_sha256 = models.CharField(max_length=64, db_index=True)
    is_active = models.BooleanField(default=True)
    registered_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    def __str__(self):
        return f"Surface fingerprint for identity {self.identity_id} ({self.region_note})"


class VerificationScan(AppendOnlyModel):
    class Kind(models.TextChoices):
        TAP = "tap", "NFC tap"
        SURFACE = "surface", "Surface scan"

    kind = models.CharField(max_length=8, choices=Kind.choices)
    identity = models.ForeignKey(ArtworkIdentity, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    tag = models.ForeignKey(PhysicalTag, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    result = models.CharField(max_length=24, db_index=True)
    score = models.FloatField(null=True, blank=True)
    client_hash = models.CharField(max_length=16, blank=True, default="", help_text="Salted hash of the caller's address, for abuse review only.")
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)

    class Meta:
        ordering = ["-created_at"]