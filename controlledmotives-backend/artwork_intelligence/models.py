"""
artwork_intelligence/models.py

Phase 2 schema for the Artwork Intelligence & Market Integrity system.

Design rules (see the master spec):
  * Nothing here replaces or edits profiles.* or wallet.* tables. We only
    point at them (Artwork, Post) with PROTECT foreign keys.
  * History is append-only. LedgerEvent and ChainCheckpoint cannot be
    updated or deleted through the ORM. (A Postgres trigger that enforces
    the same rule inside the database arrives in Phase 4.)
  * A risk score is never proof of fraud. Alerts are things a human reviews.
  * Private account details never go into ledger payloads. Public
    references are opaque ("owner_ref") values, not user ids.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

User = settings.AUTH_USER_MODEL

# --------------------------------------------------------------------------- #
#  Shared helpers
# --------------------------------------------------------------------------- #

class ImmutableRecordError(Exception):
    """Raised when code tries to edit or delete an append-only record."""


class AppendOnlyQuerySet(models.QuerySet):
    """Blocks bulk edits and deletes so history cannot be rewritten in bulk."""

    def _blocked(self, *args, **kwargs):
        raise ImmutableRecordError("This table is append-only. Add a new correcting record instead.")

    update = _blocked
    delete = _blocked
    bulk_update = _blocked
    bulk_create = _blocked


class AppendOnlyModel(models.Model):
    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        # `_state.adding` is True only for a brand-new, unsaved object.
        if not self._state.adding:
            raise ImmutableRecordError(f"{self.__class__.__name__} rows cannot be edited.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError(f"{self.__class__.__name__} rows cannot be deleted.")


# --------------------------------------------------------------------------- #
#  Module 1 - Authenticity
# --------------------------------------------------------------------------- #

class VerificationStatus(models.TextChoices):
    UNVERIFIED = "unverified", "Unverified"
    ARTIST_CLAIMED = "artist_claimed", "Artist claimed"
    UNDER_REVIEW = "under_review", "Under review"
    INDEPENDENTLY_VERIFIED = "independently_verified", "Independently verified"
    DISPUTED = "disputed", "Disputed"
    REVOKED = "revoked", "Revoked"


# Which status may follow which. Moving to INDEPENDENTLY_VERIFIED must be done
# by staff other than the artist (enforced by the Phase 3 service, not here).
ALLOWED_TRANSITIONS = {
    VerificationStatus.UNVERIFIED: {
        VerificationStatus.ARTIST_CLAIMED,
        VerificationStatus.UNDER_REVIEW,
    },
    VerificationStatus.ARTIST_CLAIMED: {
        VerificationStatus.UNVERIFIED,        # claim rejected
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.DISPUTED,
        VerificationStatus.REVOKED,
    },
    VerificationStatus.UNDER_REVIEW: {
        VerificationStatus.UNVERIFIED,        # claim rejected
        VerificationStatus.ARTIST_CLAIMED,    # more evidence requested
        VerificationStatus.INDEPENDENTLY_VERIFIED,
        VerificationStatus.DISPUTED,
        VerificationStatus.REVOKED,
    },
    VerificationStatus.INDEPENDENTLY_VERIFIED: {
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.DISPUTED,
        VerificationStatus.REVOKED,
    },
    VerificationStatus.DISPUTED: {
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.REVOKED,
    },
    VerificationStatus.REVOKED: {
        VerificationStatus.UNDER_REVIEW,      # re-examination after a wrongful revoke
    },
}


class ArtworkIdentity(models.Model):
    """
    The permanent identity card of an artwork. One row per profiles.Artwork.
    The SHA-256 proves the FILE has not changed. It does not prove who made it.
    """
    artwork = models.OneToOneField("profiles.Artwork", on_delete=models.PROTECT, related_name="identity")
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    registered_at = models.DateTimeField(default=timezone.now, editable=False)
    registered_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    file_sha256 = models.CharField(max_length=64, db_index=True)
    perceptual_hash = models.CharField(max_length=32, blank=True, default="", db_index=True)
    file_size = models.PositiveBigIntegerField(null=True, blank=True)
    file_type = models.CharField(max_length=20, blank=True, default="")
    original_uploaded_at = models.DateTimeField(null=True, blank=True)

    verification_status = models.CharField(
        max_length=24, choices=VerificationStatus.choices, default=VerificationStatus.UNVERIFIED, db_index=True
    )
    status_changed_at = models.DateTimeField(default=timezone.now)
    duplicate_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="possible_duplicates",
        help_text="Set when an exact or visually-near duplicate of an earlier registration is detected.",
    )

    class Meta:
        verbose_name_plural = "Artwork identities"
        permissions = [
            ("verify_artwork", "Can verify or reject artwork authenticity"),
            ("view_confidential_evidence", "Can view confidential evidence files"),
        ]

    def __str__(self):
        return f"{self.public_id} ({self.get_verification_status_display()})"

    def can_transition_to(self, new_status):
        return new_status in ALLOWED_TRANSITIONS.get(self.verification_status, set())


def evidence_upload_path(instance, filename):
    # Private location, never served from MEDIA_URL directly.
    return f"private_evidence/{instance.identity.public_id}/{uuid.uuid4().hex}_{filename}"


class EvidenceFile(models.Model):
    """Creation evidence an artist (or investigator) uploads: sketches, process photos, raw files."""
    KIND_CHOICES = [
        ("creation_process", "Creation process (sketches, work-in-progress)"),
        ("source_file", "Original source file"),
        ("artist_identity", "Artist identity document"),
        ("exhibition_proof", "Exhibition proof"),
        ("appraisal", "Independent appraisal"),
        ("other", "Other"),
    ]
    identity = models.ForeignKey(ArtworkIdentity, on_delete=models.PROTECT, related_name="evidence_files")
    uploaded_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=24, choices=KIND_CHOICES, default="other")
    file = models.FileField(upload_to=evidence_upload_path)
    sha256 = models.CharField(max_length=64, db_index=True)
    file_size = models.PositiveBigIntegerField(default=0)
    description = models.CharField(max_length=255, blank=True, default="")
    is_confidential = models.BooleanField(default=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.kind} for {self.identity_id}"


class Attestation(models.Model):
    """A statement by an independent party (gallery, curator, expert) about an artwork."""
    identity = models.ForeignKey(ArtworkIdentity, on_delete=models.PROTECT, related_name="attestations")
    attester = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    attester_name = models.CharField(max_length=160)
    attester_role = models.CharField(max_length=120, blank=True, default="")
    statement = models.TextField()
    is_independent = models.BooleanField(
        default=False, help_text="Only staff may set this, after checking the attester is unconnected to the artist."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.TextField(blank=True, default="")

    def __str__(self):
        return f"Attestation by {self.attester_name}"


# --------------------------------------------------------------------------- #
#  Module 2 - Provenance ledger (hash-chained, append-only)
# --------------------------------------------------------------------------- #

class LedgerEventType(models.TextChoices):
    ARTIST_REGISTERED = "artist_registered", "Artist registered"
    ARTWORK_CREATED = "artwork_created", "Artwork created"
    ARTWORK_REGISTERED = "artwork_registered", "Artwork registered"
    LEGACY_ANCHOR = "legacy_anchor", "Earlier upload history anchored"
    AUTHENTICITY_CHANGED = "authenticity_changed", "Authenticity status changed"
    ATTESTATION_ADDED = "attestation_added", "Attestation added"
    EVIDENCE_ADDED = "evidence_added", "Supporting evidence added"
    EXHIBITION = "exhibition", "Exhibition"
    LISTED = "listed", "Listed for sale"
    OFFER = "offer", "Offer made"
    SALE_COMPLETED = "sale_completed", "Sale completed"
    OWNERSHIP_TRANSFERRED = "ownership_transferred", "Ownership transferred"
    VALUATION_RECORDED = "valuation_recorded", "Valuation recorded"
    CERTIFICATE_ISSUED = "certificate_issued", "Certificate issued"
    CERTIFICATE_REVOKED = "certificate_revoked", "Certificate revoked"
    DISPUTE_OPENED = "dispute_opened", "Dispute opened"
    DISPUTE_RESOLVED = "dispute_resolved", "Dispute resolved"
    CORRECTION = "correction", "Correction"


class LedgerEvent(AppendOnlyModel):
    """
    One link in an artwork's hash chain. event_hash covers the canonical form of
    (artwork public id, seq, type, actor_ref, payload, evidence, created_at,
    prev_hash), so changing any past row breaks every later hash.

    Corrections are new events whose `corrects` points at the earlier event.
    The chain is built and verified by the Phase 4 service. This table only
    stores it and refuses edits.
    """
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    artwork = models.ForeignKey("profiles.Artwork", on_delete=models.PROTECT, related_name="ledger_events")
    seq = models.PositiveIntegerField(help_text="1, 2, 3 ... within one artwork's chain.")
    event_type = models.CharField(max_length=32, choices=LedgerEventType.choices)

    # Who did it, without storing a user id or personal details.
    actor_ref = models.CharField(max_length=64, blank=True, default="")
    actor_label = models.CharField(max_length=16, default="system")  # artist | collector | staff | system

    payload = models.JSONField(default=dict, blank=True)
    evidence = models.JSONField(default=list, blank=True)  # [{"sha256": "...", "kind": "..."}]
    corrects = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="corrections")

    prev_hash = models.CharField(max_length=64, blank=True, default="")
    event_hash = models.CharField(max_length=64, unique=True)
    chain_version = models.PositiveSmallIntegerField(default=2)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["artwork_id", "seq"]
        constraints = [
            models.UniqueConstraint(fields=["artwork", "seq"], name="ai_ledger_unique_seq_per_artwork"),
        ]
        indexes = [models.Index(fields=["artwork", "event_type"])]

    def __str__(self):
        return f"#{self.seq} {self.event_type} (artwork {self.artwork_id})"


class ChainCheckpoint(AppendOnlyModel):
    """
    A signed snapshot of every artwork's chain head. A copy is stored OUTSIDE the
    main database, so someone who edits the database cannot also rewrite the proof.
    """
    root_hash = models.CharField(max_length=64)
    artworks_covered = models.PositiveIntegerField()
    events_covered = models.PositiveBigIntegerField()
    signature = models.TextField()
    key_id = models.CharField(max_length=64)
    storage_key = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Checkpoint {self.created_at:%Y-%m-%d %H:%M} ({self.events_covered} events)"


# --------------------------------------------------------------------------- #
#  Module 3 - Ownership
# --------------------------------------------------------------------------- #

class OwnershipRecord(models.Model):
    """
    A period of ownership. Exactly one VERIFIED, still-open row may exist per
    (artwork, edition_number). An unverified claim never becomes official by itself.
    """
    class Status(models.TextChoices):
        PENDING = "pending", "Pending verification"
        VERIFIED = "verified", "Verified"
        DISPUTED = "disputed", "Disputed"
        REJECTED = "rejected", "Rejected"

    class Via(models.TextChoices):
        PRIMARY_SALE = "primary_sale", "Primary sale"
        RESALE = "resale", "Resale"
        AUTHORIZED_TRANSFER = "authorized_transfer", "Authorized transfer"
        ADMIN_CORRECTION = "admin_correction", "Administrator correction"

    artwork = models.ForeignKey("profiles.Artwork", on_delete=models.PROTECT, related_name="ownership_records")
    edition_number = models.PositiveIntegerField(default=1)
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    owner_ref = models.CharField(max_length=64, db_index=True, help_text="Opaque public reference. Never a user id.")

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    acquired_via = models.CharField(max_length=24, choices=Via.choices)
    acquired_at = models.DateTimeField(default=timezone.now)
    relinquished_at = models.DateTimeField(null=True, blank=True)

    market_sale = models.ForeignKey("MarketSale", null=True, blank=True, on_delete=models.PROTECT, related_name="ownership_records")
    ledger_event = models.ForeignKey(LedgerEvent, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    verified_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    verified_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["artwork", "edition_number"],
                condition=Q(status="verified", relinquished_at__isnull=True),
                name="ai_one_current_verified_owner",
            ),
        ]
        indexes = [models.Index(fields=["artwork", "edition_number", "acquired_at"])]

    def __str__(self):
        return f"{self.owner_ref} owns artwork {self.artwork_id} #{self.edition_number} [{self.status}]"


# --------------------------------------------------------------------------- #
#  Completed sales (the only evidence the market engines are allowed to use)
# --------------------------------------------------------------------------- #

class MarketSale(models.Model):
    """
    One COMPLETED purchase, normalized from whichever payment path produced it
    (wallet ArtSale, Razorpay). Asking prices, views and unaccepted offers never
    appear here.
    """
    class Source(models.TextChoices):
        WALLET_ART_SALE = "wallet_art_sale", "Wallet ArtSale"
        RAZORPAY = "razorpay", "Razorpay payment"

    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"
        REVERSED = "reversed", "Reversed / refunded"
        DISPUTED = "disputed", "Disputed"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    source = models.CharField(max_length=20, choices=Source.choices)
    source_ref = models.CharField(max_length=64, help_text="ArtSale id, or Razorpay payment id.")

    artwork = models.ForeignKey("profiles.Artwork", null=True, blank=True, on_delete=models.PROTECT, related_name="market_sales")
    post = models.ForeignKey("profiles.Post", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    edition_number = models.PositiveIntegerField(default=1)

    buyer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    seller = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")

    amount = models.DecimalField(max_digits=30, decimal_places=18)
    currency = models.CharField(max_length=10)
    amount_usd = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    usd_basis = models.CharField(max_length=120, blank=True, default="", help_text="How amount_usd was derived.")

    completed_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.COMPLETED, db_index=True)
    excluded_from_valuation = models.BooleanField(default=False)
    exclusion_reason = models.CharField(max_length=255, blank=True, default="")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-completed_at"]
        constraints = [
            models.UniqueConstraint(fields=["source", "source_ref"], name="ai_sale_unique_per_source"),
        ]
        indexes = [
            models.Index(fields=["artwork", "completed_at"]),
            models.Index(fields=["buyer", "seller"]),
        ]

    def __str__(self):
        return f"{self.source}:{self.source_ref} {self.amount} {self.currency}"


# --------------------------------------------------------------------------- #
#  Modules 4 & 5 - Market integrity
# --------------------------------------------------------------------------- #

def default_risk_weights():
    # Sums to 100 so a score of 100 means every indicator is maxed out.
    return {
        "price_velocity": 20,
        "repeat_counterparties": 20,
        "related_accounts": 20,
        "rapid_resale": 10,
        "circular_transfers": 15,
        "volume_spike": 5,
        "cancellations": 5,
        "concentration": 5,
    }


def default_risk_params():
    return {
        "window_days": 30,
        "price_jump_ratio": 2.0,
        "rapid_resale_hours": 72,
        "min_sales_for_scoring": 2,
    }


class RiskConfig(models.Model):
    """Staff-editable scoring weights and thresholds. Exactly one row may be active."""
    name = models.CharField(max_length=80, unique=True)
    weights = models.JSONField(default=default_risk_weights)
    params = models.JSONField(default=default_risk_params)
    medium_from = models.PositiveSmallIntegerField(default=30)
    high_from = models.PositiveSmallIntegerField(default=60)
    is_active = models.BooleanField(default=False)
    updated_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["is_active"], condition=Q(is_active=True), name="ai_one_active_risk_config"),
        ]

    def __str__(self):
        return f"{self.name}{' (active)' if self.is_active else ''}"


class MarketAlert(models.Model):
    """
    A flag for a human to review. It is NOT a finding of fraud, and nothing
    here triggers automatic suspension.
    """
    class Classification(models.TextChoices):
        LOW = "low", "Low risk"
        MEDIUM = "medium", "Medium risk"
        HIGH = "high", "High risk"

    class ReviewStatus(models.TextChoices):
        OPEN = "open", "Open"
        IN_REVIEW = "in_review", "In review"
        EVIDENCE_REQUESTED = "evidence_requested", "Evidence requested"
        RESOLVED_NO_ISSUE = "resolved_no_issue", "Resolved - no issue found"
        RESOLVED_CONFIRMED = "resolved_confirmed", "Resolved - concern confirmed"
        DISMISSED = "dismissed", "Dismissed"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    artwork = models.ForeignKey("profiles.Artwork", on_delete=models.PROTECT, related_name="market_alerts")
    risk_score = models.PositiveSmallIntegerField()
    classification = models.CharField(max_length=8, choices=Classification.choices, db_index=True)
    reasons = models.JSONField(default=list, help_text="[{code, points, explanation}] - why the score is what it is.")
    evidence = models.JSONField(default=dict, blank=True)
    related_sales = models.ManyToManyField(MarketSale, blank=True, related_name="alerts")
    config_snapshot = models.JSONField(default=dict, blank=True, help_text="Weights used, so the score can be reproduced.")
    detected_at = models.DateTimeField(default=timezone.now, db_index=True)

    status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.OPEN, db_index=True)
    assigned_to = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    outcome = models.TextField(blank=True, default="")
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-detected_at"]
        permissions = [("review_alerts", "Can review and resolve market integrity alerts")]

    def __str__(self):
        return f"Alert {self.public_id} artwork {self.artwork_id} score {self.risk_score}"


class AlertNote(models.Model):
    """Investigation history. Notes are only ever added."""
    alert = models.ForeignKey(MarketAlert, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


# --------------------------------------------------------------------------- #
#  Module 6 - Valuation
# --------------------------------------------------------------------------- #

class ValuationRecord(models.Model):
    """Keeps listing prices, asking prices, real sales, appraisals and estimates apart."""
    class Kind(models.TextChoices):
        ORIGINAL_LISTING = "original_listing", "Original listing price"
        ASKING = "asking", "Current asking price"
        COMPLETED_SALE = "completed_sale", "Completed sale price"
        APPRAISAL = "appraisal", "Independent appraisal"
        ESTIMATE = "estimate", "Estimated market value"

    class Confidence(models.TextChoices):
        INSUFFICIENT = "insufficient", "Insufficient evidence"
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    artwork = models.ForeignKey("profiles.Artwork", on_delete=models.PROTECT, related_name="valuations")
    kind = models.CharField(max_length=16, choices=Kind.choices, db_index=True)
    amount_low = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    amount_high = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=10, default="USD")
    confidence = models.CharField(max_length=14, choices=Confidence.choices, blank=True, default="")
    methodology = models.TextField(blank=True, default="")
    evidence = models.JSONField(default=dict, blank=True)
    market_sale = models.ForeignKey(MarketSale, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    appraiser_name = models.CharField(max_length=160, blank=True, default="")
    is_suspicious = models.BooleanField(default=False)
    valued_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-valued_at"]
        indexes = [models.Index(fields=["artwork", "kind", "valued_at"])]

    def __str__(self):
        return f"{self.kind} {self.amount_low}-{self.amount_high} {self.currency}"


# --------------------------------------------------------------------------- #
#  Modules 3, 8, 9 - Disputes and certificates
# --------------------------------------------------------------------------- #

class Dispute(models.Model):
    class Kind(models.TextChoices):
        AUTHENTICITY = "authenticity", "Authenticity"
        OWNERSHIP = "ownership", "Ownership"
        TRANSFER = "transfer", "Transfer"
        VALUATION = "valuation", "Valuation"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        INVESTIGATING = "investigating", "Under investigation"
        UPHELD = "upheld", "Resolved - upheld"
        REJECTED = "rejected", "Resolved - rejected"

    artwork = models.ForeignKey("profiles.Artwork", on_delete=models.PROTECT, related_name="disputes")
    kind = models.CharField(max_length=14, choices=Kind.choices)
    opened_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    description = models.TextField()
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.OPEN, db_index=True)
    resolution = models.TextField(blank=True, default="")
    opened_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        permissions = [("manage_disputes", "Can investigate and resolve disputes")]


class Certificate(models.Model):
    """
    Public provenance certificate. verification_id is what a collector types in
    (or scans) to check it without logging in. content_hash and ledger_head_hash
    pin what the certificate said on the day it was issued.
    """
    class Status(models.TextChoices):
        VALID = "valid", "Valid"
        SUPERSEDED = "superseded", "Superseded by a newer certificate"
        REVOKED = "revoked", "Revoked"

    artwork = models.ForeignKey("profiles.Artwork", on_delete=models.PROTECT, related_name="certificates")
    version = models.PositiveIntegerField(default=1)
    verification_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.VALID, db_index=True)

    issued_at = models.DateTimeField(default=timezone.now, editable=False)
    issued_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    snapshot = models.JSONField(default=dict, help_text="Public-safe facts shown on the certificate when issued.")
    content_hash = models.CharField(max_length=64)
    ledger_head_hash = models.CharField(max_length=64, blank=True, default="")

    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    revoked_reason = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["artwork", "version"], name="ai_certificate_unique_version"),
        ]
        permissions = [("revoke_certificate", "Can revoke certificates")]

    def __str__(self):
        return f"Certificate {self.verification_id} v{self.version} [{self.status}]"


# --------------------------------------------------------------------------- #
#  Audit trail for every table that CAN change (the ledger already is one).
# --------------------------------------------------------------------------- #

from auditlog.registry import auditlog  # noqa: E402

for _model in (
    ArtworkIdentity,
    EvidenceFile,
    Attestation,
    OwnershipRecord,
    MarketSale,
    RiskConfig,
    MarketAlert,
    AlertNote,
    ValuationRecord,
    Dispute,
    Certificate,
):
    auditlog.register(_model)


# Import physical artwork models only after their dependencies
# (AppendOnlyModel and ArtworkIdentity) have been defined.
from .models_physical import (  # noqa: E402, F401
    PhysicalTag,
    SurfaceFingerprint,
    VerificationScan,
)