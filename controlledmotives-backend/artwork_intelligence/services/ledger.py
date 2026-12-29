"""
artwork_intelligence/services/ledger.py

The ONLY place that writes LedgerEvent rows. Every event stores the hash of the
event before it, so changing any old row breaks every hash after it.

What the hash covers: chain version, artwork id, position (seq), event type,
public actor reference, payload, evidence list, the event it corrects, the exact
timestamp, and the previous hash.

What it cannot do alone: a person with full database access could rewrite the
whole chain and recompute every hash. That is what signed checkpoints stored
outside the database are for (built later in Phase 4).
"""
import hashlib
import hmac
import json
from datetime import timezone as dt_timezone
from decimal import Decimal
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ..models import LedgerEvent, LedgerEventType

CHAIN_VERSION = 2

# Payload keys that must never reach the ledger (spec section 14).
FORBIDDEN_KEY_PARTS = (
    "password", "passwd", "secret", "token", "card", "cvv", "iban", "account_number",
    "ssn", "email", "phone", "private_key", "seed", "mnemonic", "jwt", "authorization",
)


class LedgerError(Exception):
    pass


# --------------------------------------------------------------------------- #
#  Canonical form
# --------------------------------------------------------------------------- #

def format_ts(dt):
    return dt.astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _default(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, UUID):
        return str(obj)
    if hasattr(obj, "astimezone"):
        return format_ts(obj)
    raise TypeError(f"Cannot put {type(obj).__name__} in a ledger payload.")


def canonical_json(value):
    """Same input always gives the same text: sorted keys, no spaces, fixed number/date formats."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_default)


def normalize(value):
    """Round-trips through JSON so what we hash is exactly what the database will hand back."""
    return json.loads(canonical_json(value))


def _check_keys(value, path="payload"):
    if isinstance(value, dict):
        for key, inner in value.items():
            lowered = str(key).lower()
            if any(part in lowered for part in FORBIDDEN_KEY_PARTS):
                raise LedgerError(f"'{path}.{key}' looks like sensitive data and cannot be stored in the ledger.")
            _check_keys(inner, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for item in value:
            _check_keys(item, path)


def compute_event_hash(*, artwork_id, seq, event_type, actor_ref, actor_label,
                       payload, evidence, corrects_hash, created_at, prev_hash):
    body = {
        "v": CHAIN_VERSION,
        "artwork_id": artwork_id,
        "seq": seq,
        "event_type": event_type,
        "actor_ref": actor_ref,
        "actor_label": actor_label,
        "payload": payload,
        "evidence": evidence,
        "corrects": corrects_hash,
        "created_at": format_ts(created_at),
        "prev_hash": prev_hash,
    }
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


def public_ref(user):
    """
    A stable, opaque label for a person ("owner_ref", "actor_ref"). It cannot be
    turned back into a user id without the secret key.
    Set AI_PUBLIC_REF_KEY once and never change it, or every reference changes.
    """
    key = getattr(settings, "AI_PUBLIC_REF_KEY", "") or settings.SECRET_KEY
    return hmac.new(key.encode(), f"user:{user.pk}".encode(), hashlib.sha256).hexdigest()[:24]


# --------------------------------------------------------------------------- #
#  Writing
# --------------------------------------------------------------------------- #

def lock_chain(artwork):
    """Serializes writers to one artwork's chain, so two events can't both claim seq 5."""
    from profiles.models import Artwork
    return list(Artwork.objects.select_for_update().filter(pk=artwork.pk).values_list("pk", flat=True))


def append_event(artwork, event_type, *, actor=None, actor_label="system",
                 payload=None, evidence=None, corrects=None):
    if event_type not in LedgerEventType.values:
        raise LedgerError(f"Unknown event type '{event_type}'.")
    payload = normalize(payload or {})
    evidence = normalize(evidence or [])
    _check_keys(payload)
    for item in evidence:
        _check_keys(item, "evidence")

    if corrects is not None and corrects.artwork_id != artwork.pk:
        raise LedgerError("A correction must point at an event on the same artwork.")

    actor_ref = public_ref(actor) if actor is not None and getattr(actor, "pk", None) else ""

    with transaction.atomic():
        lock_chain(artwork)
        last = LedgerEvent.objects.filter(artwork=artwork).order_by("-seq").first()
        seq = last.seq + 1 if last else 1
        prev_hash = last.event_hash if last else ""
        created_at = timezone.now()

        event_hash = compute_event_hash(
            artwork_id=artwork.pk, seq=seq, event_type=event_type, actor_ref=actor_ref,
            actor_label=actor_label, payload=payload, evidence=evidence,
            corrects_hash=corrects.event_hash if corrects else None,
            created_at=created_at, prev_hash=prev_hash,
        )
        return LedgerEvent.objects.create(
            artwork=artwork, seq=seq, event_type=event_type, actor_ref=actor_ref,
            actor_label=actor_label, payload=payload, evidence=evidence, corrects=corrects,
            prev_hash=prev_hash, event_hash=event_hash, chain_version=CHAIN_VERSION,
            created_at=created_at,
        )


def anchor_legacy_history(artwork):
    """
    Records, once, the head of the OLD upload-history chain (profiles.ProvenanceEvent)
    inside the new chain. The old rows stay exactly as they are; from now on they are
    covered by this chain too. Returns the new event, or None if already anchored.
    """
    from profiles.models import ProvenanceEvent

    with transaction.atomic():
        lock_chain(artwork)
        if LedgerEvent.objects.filter(artwork=artwork, event_type=LedgerEventType.LEGACY_ANCHOR).exists():
            return None
        legacy = ProvenanceEvent.objects.filter(artwork=artwork).order_by("created_at", "id")
        last = legacy.last()
        return append_event(
            artwork, LedgerEventType.LEGACY_ANCHOR,
            payload={
                "legacy_event_count": legacy.count(),
                "legacy_head_hash": (last.integrity_hash or "") if last else "",
                "legacy_head_at": format_ts(last.created_at) if last else None,
            },
        )


# --------------------------------------------------------------------------- #
#  Verifying
# --------------------------------------------------------------------------- #

def verify_chain(artwork):
    """
    Re-computes every hash from scratch. Returns
      {"ok": bool, "events_checked": n, "head_hash": "...", "first_bad_seq": n|None, "problem": "..."|None}
    """
    events = list(LedgerEvent.objects.filter(artwork=artwork).order_by("seq").select_related("corrects"))
    prev_hash = ""
    for index, event in enumerate(events, start=1):
        problem = None
        if event.seq != index:
            problem = f"Expected event number {index} but found {event.seq} (an event is missing or duplicated)."
        elif event.prev_hash != prev_hash:
            problem = "This event does not link to the event before it."
        else:
            expected = compute_event_hash(
                artwork_id=event.artwork_id, seq=event.seq, event_type=event.event_type,
                actor_ref=event.actor_ref, actor_label=event.actor_label, payload=event.payload,
                evidence=event.evidence, corrects_hash=event.corrects.event_hash if event.corrects_id else None,
                created_at=event.created_at, prev_hash=event.prev_hash,
            )
            if expected != event.event_hash:
                problem = "The stored contents no longer match this event's fingerprint."
        if problem:
            return {"ok": False, "events_checked": index, "head_hash": prev_hash,
                    "first_bad_seq": event.seq, "problem": problem}
        prev_hash = event.event_hash
    return {"ok": True, "events_checked": len(events), "head_hash": prev_hash,
            "first_bad_seq": None, "problem": None}