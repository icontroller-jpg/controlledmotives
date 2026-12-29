"""Who is calling, and what they may do."""
import hashlib
from dataclasses import dataclass
from typing import Any

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from . import signing
from .errors import ApiError
from .models import SessionToken


@dataclass
class Principal:
    kind: str                      # "client" | "customer"
    client: Any
    customer: Any = None

    is_authenticated = True

    @property
    def label(self):
        return f"client:{self.client.name}" if self.kind == "client" else f"customer:{self.customer.public_id}"


class ClientSignatureAuth(BaseAuthentication):
    """Server-to-server callers sign each request (see signing.py)."""

    def authenticate(self, request):
        if "X-CM-Key-Id" not in request.headers:
            return None
        try:
            client = signing.verify_request(request.headers, request.method, request.get_full_path(), request._request.body)
        except signing.SignatureError as e:
            raise ApiError(e.code, e.message, 401)
        return Principal("client", client), client

    def authenticate_header(self, request):
        return "CM-Signature"


class CustomerSessionAuth(BaseAuthentication):
    """A bank customer holds a short-lived bearer token issued by POST /auth/bank-session/."""

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer cmb_"):
            return None
        digest = hashlib.sha256(header[len("Bearer "):].encode()).hexdigest()
        sess = SessionToken.objects.select_related("customer__client").filter(
            token_hash=digest, revoked=False, expires_at__gt=timezone.now(), customer__client__is_active=True).first()
        if sess is None:
            raise ApiError("session_invalid", "The session has expired or is not valid. Ask the bank to start a new one.", 401)
        return Principal("customer", sess.customer.client, sess.customer), sess

    def authenticate_header(self, request):
        return "Bearer"


def needs_scope(scope):
    class _Scope(BasePermission):
        message = f"This credential lacks the '{scope}' scope."

        def has_permission(self, request, view):
            p = request.user
            return bool(getattr(p, "kind", None) == "client" and p.client.has_scope(scope))

    _Scope.__name__ = f"Scope_{scope.replace(':', '_')}"
    return _Scope


def needs_customer(entitlement=None):
    class _Customer(BasePermission):
        message = "A bank-authorised customer session is required." if not entitlement else f"The bank has not enabled '{entitlement}' for this customer."

        def has_permission(self, request, view):
            p = request.user
            if getattr(p, "kind", None) != "customer":
                return False
            return entitlement is None or entitlement in (p.customer.entitlements or [])

    _Customer.__name__ = f"Customer_{entitlement or 'any'}"
    return _Customer
