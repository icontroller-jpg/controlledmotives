"""
Sandbox demo mode: lets a newcomer click through the whole journey without keys, curl or a second window.

OFF by default. Turn on only on a development or demo server:  OPENBANK_SANDBOX_DEMO = True
It is refused whenever OPENBANK_LIVE is on. It uses a built-in 'demo-bank' client that cannot sign real requests
(no scopes, key discarded), and it can only touch records that belong to that client.
"""
import base64
import secrets
import uuid

from django.conf import settings
from rest_framework.response import Response

from . import audit, services, signing
from .auth import needs_customer
from .base import OpenbankView
from .errors import ApiError
from .models import SCOPES, ApiClient, ArtRecord, Customer, EscrowTransaction, FinanceApplication, VerificationRequest

CLIENT = "demo-bank"
PEOPLE = {
    "gallery": ("demo-gallery", "Harare Gallery", ["gallery"]),
    "buyer": ("demo-buyer", "Buyer One", ["customer"]),
    "artist": ("demo-artist", "The Artist", ["artist"]),
}
ENTITLEMENTS = ["art_register", "finance_apply", "escrow_party"]


def enabled():
    return bool(getattr(settings, "OPENBANK_SANDBOX_DEMO", False)) and not getattr(settings, "OPENBANK_LIVE", False)


def is_demo_customer(cust):
    return enabled() and cust.client.name == CLIENT


def _require_enabled():
    if not enabled():
        raise ApiError("not_found", "Not found.", 404)


def demo_client():
    c = ApiClient.objects.filter(name=CLIENT).first()
    if c is None:
        # no scopes, and a public key whose private half was thrown away: nothing can ever sign as this client
        c = ApiClient.objects.create(name=CLIENT, kind="bank", key_id="k_demo_" + uuid.uuid4().hex[:8], public_key=signing.new_keypair()[1], scopes=[], is_active=True)
    return c


class DemoSession(OpenbankView):
    authentication_classes = []

    def post(self, request):
        _require_enabled()
        persona = request.data.get("persona", "gallery")
        if persona not in PEOPLE:
            raise ApiError("validation_error", "persona must be gallery, buyer or artist.", 422)
        client = demo_client()
        for key, (subject, name, roles) in PEOPLE.items():   # everyone exists, so the sale form can offer them
            c, _ = Customer.objects.get_or_create(client=client, subject=subject, defaults=dict(display_name=name))
            c.roles, c.entitlements, c.kyc_status = roles, ENTITLEMENTS, "verified"
            c.save()
        subject, name, roles = PEOPLE[persona]
        cust, raw, exp = services.open_session(client, dict(subject=subject, display_name=name, roles=roles, entitlements=ENTITLEMENTS, kyc_status="verified"))
        people = [{"persona": k, "id": str(Customer.objects.get(client=client, subject=v[0]).public_id), "name": v[1]} for k, v in PEOPLE.items()]
        return Response({"access_token": raw, "expires_at": exp, "persona": persona, "customer": {"id": str(cust.public_id), "name": cust.display_name}, "people": people}, status=201)


class DemoBank(OpenbankView):
    """Plays the bank for the signed-in demo customer. Same code paths as a real bank's signed calls."""
    permission_classes = [needs_customer()]

    def post(self, request):
        _require_enabled()
        cust = request.user.customer
        if cust.client.name != CLIENT:
            raise ApiError("not_found", "Not found.", 404)
        client, d = cust.client, request.data
        action, ident = d.get("action"), d.get("id")
        if action == "verify":
            art = self._own(ArtRecord, ident, client)
            v = art.verifications.filter(outcome=VerificationRequest.Outcome.NOT_ASSESSED).order_by("-id").first()
            if v is None:
                raise ApiError("wrong_state", "Ask for verification first.", 409)
            services.record_verification(client, v, "confirmed", "Checked by the demo bank")
        elif action == "value":
            art = self._own(ArtRecord, ident, client)
            services.attach_valuation(client, art, dict(valuer_name="Demo Valuers Ltd", valuer_credentials="Sandbox", valued_on=__import__("datetime").date.today(),
                                                        currency="USD", value_low=d.get("low", "18000.00"), value_high=d.get("high", "24000.00"),
                                                        methodology="Comparable sales (demo)", report_sha256="d" * 64))
        elif action == "application":
            app = self._own(FinanceApplication, ident, client)
            self._event(client, "application.status_changed", dict(reference=app.reference, status=d.get("status", "approved")))
        elif action == "funds":
            t = self._own(EscrowTransaction, ident, client)
            self._event(client, "escrow.funds_cleared", dict(reference=t.reference, amount=str(t.buyer_total), currency=t.currency, bank_ref=f"DEMO-{uuid.uuid4().hex[:8]}"))
        elif action == "settle":
            t = self._own(EscrowTransaction, ident, client)
            pays = [p for a in t.actions.all() for p in a.payments.all() if p.status in ("created", "submitted")]
            if not pays:
                raise ApiError("wrong_state", "There are no payments waiting for the bank.", 409)
            for p in pays:
                self._event(client, "payment.settled", dict(reference=p.reference, amount=str(p.amount), currency=p.currency, bank_ref=p.bank_ref))
        else:
            raise ApiError("validation_error", "Unknown demo action.", 422)
        return Response({"result": "done"})

    @staticmethod
    def _own(model, ident, client):
        flt = {"owner__client": client} if model is ArtRecord else {"client": client}
        try:
            obj = model.objects.filter(public_id=ident, **flt).first()
        except Exception:
            obj = None
        if obj is None:
            raise ApiError("not_found", "That record could not be found.", 404)
        return obj

    @staticmethod
    def _event(client, type_, data):
        result, note = services.apply_bank_event(client, {"id": "demo-" + uuid.uuid4().hex, "type": type_, "data": data})
        if result == "rejected":
            raise ApiError("bank_rejected", note, 409)


class RegisterSandboxClient(OpenbankView):
    """Sandbox only: register a browser-generated PUBLIC key as a throwaway bank client, so a developer needs no command line.
    Real clients (the bank, specialists) are registered by staff in the Django admin."""
    authentication_classes = []
    MAX_CLIENTS = 25

    def post(self, request):
        _require_enabled()
        pub = str(request.data.get("public_key", ""))
        try:
            ok = len(base64.b64decode(pub, validate=True)) == 32
        except Exception:
            ok = False
        if not ok:
            raise ApiError("validation_error", "public_key must be a base64 Ed25519 public key (32 bytes).", 422)
        old = list(ApiClient.objects.filter(name__startswith="sandbox-").order_by("-id").values_list("id", flat=True)[self.MAX_CLIENTS - 1:])
        ApiClient.objects.filter(id__in=old).delete()
        c = ApiClient.objects.create(name=f"sandbox-{secrets.token_hex(3)}", kind="bank", key_id="k_" + secrets.token_hex(8), public_key=pub, scopes=list(SCOPES))
        audit.log("system", "sandbox.client_registered", c.key_id)
        return Response({"key_id": c.key_id, "scopes": c.scopes}, status=201)
