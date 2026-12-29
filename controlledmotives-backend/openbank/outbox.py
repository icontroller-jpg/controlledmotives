"""Reliable delivery to the bank: write the message first (with the business change), send it afterwards, retry until acknowledged."""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import audit
from .adapters import get_adapter
from .adapters.base import PermanentError, RetryableError
from .models import OutboxMessage

MAX_ATTEMPTS = 8


def queue(client, kind, ref, payload, dedupe_key):
    """Create (once) a message for the bank and try to deliver it as soon as the surrounding transaction commits."""
    msg, created = OutboxMessage.objects.get_or_create(dedupe_key=dedupe_key, defaults=dict(client=client, kind=kind, ref=str(ref), payload=payload))
    if created:
        transaction.on_commit(lambda: deliver(msg.pk))
    return msg


def deliver(message_id):
    """One delivery attempt. Safe to call twice: a sent message is never sent again."""
    from . import services  # late import: services queues messages

    with transaction.atomic():
        msg = OutboxMessage.objects.select_for_update().get(pk=message_id)
        if msg.status != OutboxMessage.Status.PENDING:
            return msg
        try:
            result = get_adapter(msg.kind).deliver(msg.kind, msg.payload, msg.dedupe_key)
        except RetryableError as e:
            msg.attempts += 1
            msg.last_error = str(e)[:300]
            msg.next_attempt_at = timezone.now() + timedelta(seconds=min(3600, 30 * 2 ** msg.attempts))
            if msg.attempts >= MAX_ATTEMPTS:
                msg.status = OutboxMessage.Status.DEAD
                audit.log("system", "outbox.dead", msg.ref, kind=msg.kind)
            msg.save()
            return msg
        except PermanentError as e:
            msg.attempts += 1
            msg.status, msg.last_error = OutboxMessage.Status.DEAD, str(e)[:300]
            msg.save()
            audit.log("system", "outbox.dead", msg.ref, kind=msg.kind, reason=str(e)[:120])
            return msg
        msg.status, msg.sent_at, msg.attempts = OutboxMessage.Status.SENT, timezone.now(), msg.attempts + 1
        msg.save()
        services.on_delivered(msg, result)
        audit.log("system", "outbox.sent", msg.ref, kind=msg.kind, bank_ref=result.bank_ref)
    return msg


def deliver_due(limit=50):
    ids = list(OutboxMessage.objects.filter(status=OutboxMessage.Status.PENDING, next_attempt_at__lte=timezone.now())
               .order_by("id").values_list("id", flat=True)[:limit])
    return [deliver(i) for i in ids]
