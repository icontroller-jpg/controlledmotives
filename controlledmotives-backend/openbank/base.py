"""Shared behaviour for every endpoint: one error shape, idempotency, throttling, no caching."""
import hashlib
import json
import re

from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework import exceptions as drf
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from .auth import ClientSignatureAuth, CustomerSessionAuth
from .errors import ApiError
from .models import IdempotencyRecord

API_VERSION = "1"
KEY_RE = re.compile(r"^[A-Za-z0-9_.:-]{8,80}$")


class PrincipalThrottle(SimpleRateThrottle):
    scope = "openbank"

    def get_rate(self):
        return "120/min"

    def allow_request(self, request, view):
        p = getattr(request, "user", None)
        self.rate = "600/min" if getattr(p, "kind", None) == "client" else "120/min"
        self.num_requests, self.duration = self.parse_rate(self.rate)
        return super().allow_request(request, view)

    def get_cache_key(self, request, view):
        p = getattr(request, "user", None)
        ident = p.label if getattr(p, "is_authenticated", False) and hasattr(p, "label") else self.get_ident(request)
        return f"openbank-throttle:{ident}"


class OpenbankView(APIView):
    authentication_classes = [ClientSignatureAuth, CustomerSessionAuth]
    permission_classes = []
    throttle_classes = [PrincipalThrottle]
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]

    # -- one error shape ---------------------------------------------------
    def handle_exception(self, exc):
        if isinstance(exc, Http404):
            exc = drf.NotFound("That record does not exist, or is not yours to see.")
        if isinstance(exc, ApiError):
            body = {"code": exc.code, "message": exc.message}
            if exc.details is not None:
                body["details"] = exc.details
            return self._error(exc.status_code, body)
        if isinstance(exc, drf.ValidationError):
            return self._error(422, {"code": "validation_error", "message": "The request is not valid.", "details": exc.detail})
        if isinstance(exc, (drf.NotAuthenticated, drf.AuthenticationFailed)):
            return self._error(401, {"code": "unauthenticated", "message": "Sign the request or present a valid session."})
        if isinstance(exc, drf.PermissionDenied):
            return self._error(403, {"code": "forbidden", "message": str(exc.detail)})
        if isinstance(exc, drf.NotFound):
            return self._error(404, {"code": "not_found", "message": str(exc.detail)})
        if isinstance(exc, drf.Throttled):
            r = self._error(429, {"code": "rate_limited", "message": "Too many requests."})
            if exc.wait:
                r["Retry-After"] = str(int(exc.wait) + 1)
            return r
        if isinstance(exc, (drf.ParseError, drf.UnsupportedMediaType, drf.MethodNotAllowed, drf.NotAcceptable)):
            return self._error(getattr(exc, "status_code", 400), {"code": "bad_request", "message": str(exc.detail)})
        return super().handle_exception(exc)

    @staticmethod
    def _error(status, body):
        return Response({"error": body}, status=status)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["X-API-Version"] = API_VERSION
        add_never_cache_headers(response)
        return response

    # -- idempotency -------------------------------------------------------
    def idempotent(self, request, work):
        """Run `work()` (returns Response) at most once per Idempotency-Key. A repeat gets the first answer back."""
        key = request.headers.get("Idempotency-Key", "")
        if not KEY_RE.match(key):
            raise ApiError("idempotency_key_required",
                           "Send an Idempotency-Key header (8 to 80 characters: letters, digits, _ . : -). Reuse the same key to retry.", 400)
        principal = request.user.label[:64]
        body_hash = hashlib.sha256(request.method.encode() + request.path.encode() + request._request.body).hexdigest()

        def replay(rec):
            if rec.request_hash != body_hash:
                raise ApiError("idempotency_key_reuse", "That Idempotency-Key was already used for a different request.", 409)
            if rec.status_code is None:
                raise ApiError("request_in_progress", "The first request with this key is still being processed.", 409)
            r = Response(rec.response_body, status=rec.status_code)
            r["Idempotent-Replay"] = "true"
            return r

        existing = IdempotencyRecord.objects.filter(principal=principal, key=key).first()
        if existing:
            return replay(existing)
        try:
            with transaction.atomic():
                rec = IdempotencyRecord.objects.create(principal=principal, key=key, method_path=f"{request.method} {request.path}"[:200],
                                                       request_hash=body_hash)
                response = work()
                if 200 <= response.status_code < 300:
                    rec.status_code = response.status_code
                    rec.response_body = json.loads(JSONRenderer().render(response.data))
                    rec.save(update_fields=["status_code", "response_body"])
                else:
                    transaction.set_rollback(True)  # errors leave no record, so a corrected retry can reuse the key
                return response
        except IntegrityError:
            return replay(IdempotencyRecord.objects.get(principal=principal, key=key))
