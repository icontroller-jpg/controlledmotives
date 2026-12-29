"""
artwork_intelligence/services/authenticity.py

Module 1. Gives every artwork a permanent identity, flags duplicates for human
review, and controls who may move an artwork between verification states.

Principles
  * A unique file hash never makes an artwork "authentic". Only a reviewer who is
    NOT the artist can mark it independently verified, and only with evidence.
  * Every status change is written to the hash-chained ledger.
  * The artist can claim authorship. Everything else needs the
    `artwork_intelligence.verify_artwork` permission.
"""
import logging
import os

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.text import get_valid_filename

from profiles.services.hashing import sha256_of_file

from ..models import (
    Attestation, ArtworkIdentity, EvidenceFile, LedgerEventType, VerificationStatus,
)
from . import fingerprint, ledger

logger = logging.getLogger(__name__)

DEFAULT_MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
EVIDENCE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf", ".mp4"}


class AuthenticityError(Exception):
    pass


class IdentityNotReady(AuthenticityError):
    """The original file has not been preserved and hashed yet."""


class InvalidTransition(AuthenticityError):
    pass


class NotAllowed(AuthenticityError):
    pass


class EvidenceRejected(AuthenticityError):
    pass


# --------------------------------------------------------------------------- #
#  Registration
# --------------------------------------------------------------------------- #

def register_identity(artwork):
    """
    Creates the permanent identity for an artwork once its original file has been
    preserved and hashed by the upload pipeline. Safe to call repeatedly.
    Returns (identity, created).
    """
    existing = ArtworkIdentity.objects.filter(artwork=artwork).first()
    if existing:
        return existing, False

    record = getattr(artwork, "provenance", None)
    if not record or not record.original_file_hash or not record.original_image:
        raise IdentityNotReady("The original file has not been preserved and hashed yet.")

    try:
        with record.original_image.open("rb") as handle:
            phash = fingerprint.dhash_of_image(handle)
    except ValueError:
        logger.warning("No visual fingerprint for artwork %s; registering with SHA-256 only.", artwork.pk)
        phash = ""

    with transaction.atomic():
        ledger.lock_chain(artwork)
        existing = ArtworkIdentity.objects.filter(artwork=artwork).first()
        if existing:
            return existing, False

        exact, near = fingerprint.find_duplicates(record.original_file_hash, phash)
        match, kind = None, None
        if exact:
            match, kind = exact[0], "exact"
        elif near:
            match, kind = near[0][0], "near"

        identity = ArtworkIdentity.objects.create(
            artwork=artwork,
            registered_by=artwork.artist,
            file_sha256=record.original_file_hash,
            perceptual_hash=phash,
            file_size=record.original_file_size,
            file_type=record.original_file_type or "",
            original_uploaded_at=record.original_uploaded_at,
            duplicate_of=match,
        )

        ledger.anchor_legacy_history(artwork)
        ledger.append_event(
            artwork, LedgerEventType.ARTWORK_REGISTERED, actor=artwork.artist, actor_label="artist",
            payload={
                "identity_id": str(identity.public_id),
                "file_sha256": identity.file_sha256,
                "perceptual_hash": identity.perceptual_hash,
                "file_type": identity.file_type,
                "file_size": identity.file_size,
                "artist_ref": ledger.public_ref(artwork.artist),
                "possible_duplicate_of": str(match.public_id) if match else None,
                "duplicate_kind": kind,
            },
        )

        # Same artist re-using their own image is normal (editions, relisting).
        # A DIFFERENT artist submitting the same or near-same picture goes to a
        # human. It is a flag for review, not an accusation.
        if match and match.artwork.artist_id != artwork.artist_id:
            _apply_status(
                identity, VerificationStatus.UNDER_REVIEW, actor=None, actor_label="system",
                reason=f"Automatic flag: {kind} match with another artist's registered artwork.",
            )
    return identity, True


def _apply_status(identity, new_status, *, actor, actor_label, reason):
    old = identity.verification_status
    identity.verification_status = new_status
    identity.status_changed_at = timezone.now()
    identity.save(update_fields=["verification_status", "status_changed_at"])
    ledger.append_event(
        identity.artwork, LedgerEventType.AUTHENTICITY_CHANGED, actor=actor, actor_label=actor_label,
        payload={"from": old, "to": new_status, "reason": reason},
    )


# --------------------------------------------------------------------------- #
#  Status changes
# --------------------------------------------------------------------------- #

def claim_authorship(identity, artist, statement):
    """The artist states they made this. It moves Unverified -> Artist claimed. It proves nothing by itself."""
    statement = (statement or "").strip()
    if not statement:
        raise AuthenticityError("A short statement is required.")
    with transaction.atomic():
        identity = ArtworkIdentity.objects.select_for_update().select_related("artwork").get(pk=identity.pk)
        if artist.pk != identity.artwork.artist_id:
            raise NotAllowed("Only the registered artist can claim authorship.")
        if identity.verification_status == VerificationStatus.ARTIST_CLAIMED:
            return identity
        if not identity.can_transition_to(VerificationStatus.ARTIST_CLAIMED):
            raise InvalidTransition(f"Cannot claim authorship while status is '{identity.verification_status}'.")
        _apply_status(identity, VerificationStatus.ARTIST_CLAIMED, actor=artist, actor_label="artist",
                      reason=statement[:500])
    return identity


def transition_status(identity, new_status, actor, reason):
    """Reviewer-only status changes (verify, reject, dispute, revoke, send to review)."""
    reason = (reason or "").strip()
    if not reason:
        raise AuthenticityError("A reason is required for every review decision.")
    with transaction.atomic():
        identity = ArtworkIdentity.objects.select_for_update().select_related("artwork").get(pk=identity.pk)
        if not actor.has_perm("artwork_intelligence.verify_artwork"):
            raise NotAllowed("You do not have permission to review artwork authenticity.")
        if not identity.can_transition_to(new_status):
            raise InvalidTransition(f"'{identity.verification_status}' cannot change to '{new_status}'.")

        if new_status == VerificationStatus.INDEPENDENTLY_VERIFIED:
            if actor.pk == identity.artwork.artist_id:
                raise NotAllowed("Nobody can independently verify their own artwork.")
            has_evidence = identity.evidence_files.exists()
            has_attestation = identity.attestations.filter(is_independent=True, revoked_at__isnull=True).exists()
            if not (has_evidence or has_attestation):
                raise AuthenticityError("Independent verification needs supporting evidence or an independent attestation.")

        _apply_status(identity, new_status, actor=actor, actor_label="staff", reason=reason)
    return identity


# --------------------------------------------------------------------------- #
#  Evidence
# --------------------------------------------------------------------------- #

def _looks_like(ext, head):
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".gif":
        return head.startswith((b"GIF87a", b"GIF89a"))
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext == ".pdf":
        return head.startswith(b"%PDF")
    if ext == ".mp4":
        return head[4:8] == b"ftyp"
    return False


def validate_evidence_upload(uploaded):
    limit = int(getattr(settings, "AI_MAX_EVIDENCE_BYTES", DEFAULT_MAX_EVIDENCE_BYTES))
    if uploaded.size > limit:
        raise EvidenceRejected(f"File is too large (limit {limit // (1024 * 1024)} MB).")
    ext = os.path.splitext(uploaded.name)[1].lower()
    if ext not in EVIDENCE_EXTENSIONS:
        raise EvidenceRejected("File type not allowed. Use JPG, PNG, WEBP, GIF, PDF or MP4.")
    uploaded.seek(0)
    head = uploaded.read(16)
    uploaded.seek(0)
    if not _looks_like(ext, head):
        raise EvidenceRejected("The file contents do not match its file type.")
    return ext


def add_evidence(identity, uploaded, kind, user, description="", confidential=True):
    identity = ArtworkIdentity.objects.select_related("artwork").get(pk=identity.pk)
    is_artist = user.pk == identity.artwork.artist_id
    if not (is_artist or user.has_perm("artwork_intelligence.verify_artwork")):
        raise NotAllowed("Only the artist or a reviewer can add evidence.")
    if kind not in dict(EvidenceFile.KIND_CHOICES):
        raise EvidenceRejected("Unknown evidence type.")
    validate_evidence_upload(uploaded)
    digest = sha256_of_file(uploaded)
    uploaded.name = get_valid_filename(os.path.basename(uploaded.name))[:100]

    with transaction.atomic():
        evidence = EvidenceFile.objects.create(
            identity=identity, uploaded_by=user, kind=kind, file=uploaded, sha256=digest,
            file_size=uploaded.size, description=description[:255], is_confidential=confidential,
        )
        ledger.append_event(
            identity.artwork, LedgerEventType.EVIDENCE_ADDED, actor=user,
            actor_label="artist" if is_artist else "staff",
            payload={"kind": kind, "sha256": digest, "size": uploaded.size},
            evidence=[{"sha256": digest, "kind": kind}],
        )
    return evidence


# --------------------------------------------------------------------------- #
#  Attestations
# --------------------------------------------------------------------------- #

def add_attestation(identity, attester, attester_name, attester_role, statement):
    statement = (statement or "").strip()
    if not statement or not (attester_name or "").strip():
        raise AuthenticityError("An attester name and a statement are required.")
    identity = ArtworkIdentity.objects.select_related("artwork").get(pk=identity.pk)
    import hashlib
    with transaction.atomic():
        attestation = Attestation.objects.create(
            identity=identity, attester=attester, attester_name=attester_name.strip()[:160],
            attester_role=(attester_role or "")[:120], statement=statement,
        )
        ledger.append_event(
            identity.artwork, LedgerEventType.ATTESTATION_ADDED, actor=attester, actor_label="collector",
            payload={
                "attestation_id": attestation.pk, "attester_name": attestation.attester_name,
                "statement_sha256": hashlib.sha256(statement.encode()).hexdigest(), "independent": False,
            },
        )
    return attestation


def mark_attestation_independent(attestation, reviewer):
    """A reviewer confirms the attester is unconnected to the artist. Only then does it count as independent."""
    attestation = Attestation.objects.select_related("identity__artwork").get(pk=attestation.pk)
    artwork = attestation.identity.artwork
    if not reviewer.has_perm("artwork_intelligence.verify_artwork"):
        raise NotAllowed("You do not have permission to review attestations.")
    if reviewer.pk == artwork.artist_id or attestation.attester_id == artwork.artist_id:
        raise NotAllowed("The artist cannot be, or approve, an independent attester.")
    with transaction.atomic():
        attestation.is_independent = True
        attestation.save(update_fields=["is_independent"])
        ledger.append_event(
            artwork, LedgerEventType.ATTESTATION_ADDED, actor=reviewer, actor_label="staff",
            payload={"attestation_id": attestation.pk, "independent": True},
        )
    return attestation