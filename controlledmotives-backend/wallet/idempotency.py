"""
wallet/idempotency.py
----------------------
@idempotent("endpoint_name") decorator for any view that moves money.

Client sends an Idempotency-Key header (or an `idempotency_key` body
field). First request with a given (user, endpoint, key) runs for
real and caches its response; any replay — same key, same body — gets
the cached response back instead of running again. Same key with a
DIFFERENT body is rejected outright (409), since that's not a retry,
it's a bug or an attack. A request that raised (5xx, unhandled
exception) is marked FAILED and can be retried with the same key,
since nothing committed; a request that returned any Response (even a
4xx decline like insufficient funds) is cached as COMPLETED, since
that was a real, final answer.
"""

import hashlib
import json
from functools import wraps

from django.db import transaction as db_transaction
from django.db.utils import IntegrityError
from rest_framework.response import Response

from .models import IdempotencyKey


def _body_hash(request):
    try:
        payload = request.data
    except Exception:
        payload = {}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _replay_or_conflict(record, body_hash):
    """Returns a Response to short-circuit with, or None to proceed."""
    if record.request_hash != body_hash:
        return Response(
            {"error": "This idempotency key was already used with different parameters."},
            status=409,
        )
    if record.status == IdempotencyKey.Status.COMPLETED:
        return Response(record.response_body, status=record.response_status)
    if record.status == IdempotencyKey.Status.IN_PROGRESS:
        return Response(
            {"error": "A request with this idempotency key is already being processed."},
            status=409,
        )
    return None  # FAILED — safe to retry for real


def idempotent(endpoint_name):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            key = request.headers.get("Idempotency-Key") or str(request.data.get("idempotency_key") or "").strip()
            if not key:
                return Response({"error": "An Idempotency-Key header is required for this action."}, status=400)
            if len(key) > 128:
                return Response({"error": "Idempotency-Key is too long."}, status=400)

            body_hash = _body_hash(request)

            with db_transaction.atomic():
                record = (
                    IdempotencyKey.objects
                    .select_for_update()
                    .filter(user=request.user, endpoint=endpoint_name, key=key)
                    .first()
                )

                if record is None:
                    try:
                        record = IdempotencyKey.objects.create(
                            user=request.user,
                            endpoint=endpoint_name,
                            key=key,
                            request_hash=body_hash,
                            status=IdempotencyKey.Status.IN_PROGRESS,
                        )
                    except IntegrityError:
                        # Lost a race to create the same key in parallel.
                        record = IdempotencyKey.objects.select_for_update().get(
                            user=request.user, endpoint=endpoint_name, key=key,
                        )
                        short_circuit = _replay_or_conflict(record, body_hash)
                        if short_circuit is not None:
                            return short_circuit
                        record.status = IdempotencyKey.Status.IN_PROGRESS
                        record.save(update_fields=["status", "updated_at"])
                else:
                    short_circuit = _replay_or_conflict(record, body_hash)
                    if short_circuit is not None:
                        return short_circuit
                    record.status = IdempotencyKey.Status.IN_PROGRESS
                    record.save(update_fields=["status", "updated_at"])

            # Run the real view outside the lock above — the lock's job was
            # only to safely claim the key. A genuine duplicate arriving
            # while this is running will see status=IN_PROGRESS and get a
            # clean 409 instead of running twice.
            try:
                response = view_func(request, *args, **kwargs)
            except Exception:
                IdempotencyKey.objects.filter(pk=record.pk).update(status=IdempotencyKey.Status.FAILED)
                raise

            IdempotencyKey.objects.filter(pk=record.pk).update(
                status=IdempotencyKey.Status.COMPLETED,
                response_status=response.status_code,
                response_body=response.data,
            )
            return response

        return wrapped
    return decorator