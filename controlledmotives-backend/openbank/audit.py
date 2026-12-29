"""Tamper-evident audit trail: each event's hash covers the one before it, so editing or removing any row breaks the chain."""
import hashlib
import json

from django.db import transaction
from django.utils import timezone

from .models import AuditEvent, AuditHead


def _digest(seq, at, actor, action, ref, detail, prev):
    body = json.dumps(detail, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(f"{seq}|{at.isoformat()}|{actor}|{action}|{ref}|{body}|{prev}".encode()).hexdigest()


def log(actor, action, ref="", **detail):
    """Append an event. Never put personal data, account numbers or secrets in `detail`."""
    with transaction.atomic():
        AuditHead.objects.get_or_create(pk=1)
        head = AuditHead.objects.select_for_update().get(pk=1)
        seq, at = head.last_seq + 1, timezone.now()
        h = _digest(seq, at, actor, action, str(ref), detail, head.last_hash)
        ev = AuditEvent.objects.create(seq=seq, at=at, actor=actor, action=action, ref=str(ref), detail=detail,
                                       prev_hash=head.last_hash, hash=h)
        head.last_seq, head.last_hash = seq, h
        head.save(update_fields=["last_seq", "last_hash"])
    return ev


def verify_chain():
    """(True, count) if intact, else (False, first_bad_seq)."""
    prev, expected_seq, count = "", 1, 0
    for ev in AuditEvent.objects.order_by("seq").iterator():
        if ev.seq != expected_seq or ev.prev_hash != prev or ev.hash != _digest(ev.seq, ev.at, ev.actor, ev.action, ev.ref, ev.detail, prev):
            return False, ev.seq
        prev, expected_seq, count = ev.hash, expected_seq + 1, count + 1
    head = AuditHead.objects.filter(pk=1).first()
    if head and (head.last_seq != count or head.last_hash != prev):
        return False, count + 1
    return True, count


def record_status(kind, ref, from_status, to_status, actor, note=""):
    from .models import StatusEvent
    StatusEvent.objects.create(kind=kind, ref=str(ref), from_status=from_status, to_status=to_status, actor=actor, note=note[:255])
    log(actor, f"{kind}.status", ref, **{"from": from_status, "to": to_status})
