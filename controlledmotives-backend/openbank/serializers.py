"""Input validation (DRF serializers) and output shapes (plain dicts, so what leaves the API is explicit)."""
import re

from decimal import Decimal

from rest_framework import serializers as s

from .models import SCOPES

CCY = s.RegexField(r"^[A-Z]{3}$", error_messages={"invalid": "Use a 3-letter ISO currency code in capitals."})
MONEY = dict(max_digits=18, decimal_places=2, min_value=Decimal("0.01"))
MONEY0 = dict(max_digits=18, decimal_places=2, min_value=Decimal("0.00"))   # a cost can be zero (the seller delivers it themselves)
SHA = s.RegexField(r"^[0-9a-f]{64}$", error_messages={"invalid": "Expected a lowercase SHA-256 hex digest."})


class BankSessionIn(s.Serializer):
    subject = s.CharField(max_length=128)
    display_name = s.CharField(max_length=160)
    email = s.EmailField(required=False, allow_blank=True)
    roles = s.ListField(child=s.CharField(max_length=24), required=False, max_length=8)
    entitlements = s.ListField(child=s.ChoiceField(choices=["art_register", "finance_apply", "escrow_party"]), required=False)
    kyc_status = s.CharField(max_length=24, required=False)


class EvidenceIn(s.Serializer):
    kind = s.CharField(max_length=40)
    filename = s.CharField(max_length=200)
    sha256 = SHA
    size = s.IntegerField(min_value=0, required=False)


class ArtIn(s.Serializer):
    title = s.CharField(max_length=200)
    artist_name = s.CharField(max_length=160)
    medium = s.CharField(max_length=160, required=False, allow_blank=True)
    year = s.IntegerField(min_value=1000, max_value=2200, required=False, allow_null=True)
    dimensions = s.CharField(max_length=80, required=False, allow_blank=True)
    edition = s.CharField(max_length=60, required=False, allow_blank=True)
    location = s.CharField(max_length=200, required=False, allow_blank=True)
    identity_ref = s.CharField(max_length=64, required=False, allow_blank=True)
    evidence = EvidenceIn(many=True, required=False, max_length=50)


class VerificationIn(s.Serializer):
    checklist = s.ListField(child=s.CharField(max_length=60), required=False, max_length=20)


class VerificationOutcomeIn(s.Serializer):
    outcome = s.ChoiceField(choices=["confirmed", "not_confirmed", "inconclusive"])
    note = s.CharField(max_length=500, required=False, allow_blank=True)


class ValuationIn(s.Serializer):
    """Customers send only art_id (a request). A specialist's client sends the report fields too."""
    art_id = s.UUIDField()
    valuer_name = s.CharField(max_length=160, required=False)
    valuer_credentials = s.CharField(max_length=255, required=False, allow_blank=True)
    valued_on = s.DateField(required=False)
    currency = CCY
    value_low = s.DecimalField(max_digits=18, decimal_places=2, min_value=0, required=False)
    value_high = s.DecimalField(max_digits=18, decimal_places=2, min_value=0, required=False)
    methodology = s.CharField(required=False, allow_blank=True, max_length=4000)
    assumptions = s.CharField(required=False, allow_blank=True, max_length=4000)
    limitations = s.CharField(required=False, allow_blank=True, max_length=4000)
    report_sha256 = SHA

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        if not self.context.get("report"):
            for f in list(self.fields):
                if f != "art_id":
                    self.fields.pop(f)
        else:
            for f in ("valuer_name", "valued_on", "value_low", "value_high", "report_sha256"):
                self.fields[f].required = True


class ApplicationIn(s.Serializer):
    art_id = s.UUIDField()
    requested_amount = s.DecimalField(**MONEY)
    currency = CCY
    purpose = s.CharField(max_length=300, required=False, allow_blank=True)
    term_months = s.IntegerField(min_value=1, max_value=360, required=False, allow_null=True)


class PartyIn(s.Serializer):
    customer_id = s.UUIDField()
    role = s.CharField(max_length=24)
    side = s.ChoiceField(choices=["buyer", "seller", "beneficiary"])


class ConditionIn(s.Serializer):
    key = s.RegexField(r"^[a-z0-9_]{2,40}$")
    description = s.CharField(max_length=300)


class DeliveryIn(s.Serializer):
    """Delivery the buyer pays for on top of the price. The cost and insurance are the quotes the parties agreed with the carrier."""
    carrier = s.CharField(max_length=60)
    service = s.CharField(max_length=60, required=False, allow_blank=True)
    cost = s.DecimalField(**MONEY0)
    insurance_cost = s.DecimalField(**MONEY0, required=False, default=Decimal("0.00"))
    beneficiary_ref = s.RegexField(r"^[A-Za-z0-9_.:-]{3,64}$", required=False, error_messages={"invalid": "An opaque reference, not an account number."})
    rate_source = s.ChoiceField(choices=["manual", "estimate", "carrier_quote", "specialist_quote"], required=False, default="manual")
    rate_ref = s.CharField(max_length=80, required=False, allow_blank=True)
    quote_doc_sha256 = s.RegexField(r"^[0-9a-f]{64}$", required=False, error_messages={"invalid": "The SHA-256 fingerprint of the quote document, 64 lowercase hex characters."})
    quote_doc_name = s.CharField(max_length=120, required=False, allow_blank=True)
    quote_valid_until = s.DateField(required=False)

    def validate(self, a):
        from django.utils import timezone
        errs = {}
        if a["rate_source"] == "specialist_quote":
            if not a.get("rate_ref"):
                errs["rate_ref"] = "Give the specialist's quote number."
            if not a.get("quote_doc_sha256"):
                errs["quote_doc_sha256"] = "Attach the written quote: send the fingerprint of the document."
            if not a.get("quote_valid_until"):
                errs["quote_valid_until"] = "Say until when the quote is valid."
            elif a["quote_valid_until"] < timezone.localdate():
                errs["quote_valid_until"] = "This quote has already expired."
        else:
            if a["rate_source"] != "manual" and not a.get("rate_ref"):
                errs["rate_ref"] = "Say which rate lookup the cost came from, or mark it manual."
            if a.get("quote_doc_sha256") or a.get("quote_valid_until"):
                errs["quote_doc_sha256"] = "A quote document only goes with rate_source specialist_quote."
        if errs:
            raise s.ValidationError(errs)
        return a


class RatesIn(s.Serializer):
    origin_country = s.ChoiceField(choices=["IN", "CA"])
    origin_postal = s.CharField(max_length=10)
    destination_country = s.ChoiceField(choices=["IN", "CA"])
    destination_postal = s.CharField(max_length=10)
    weight_kg = s.DecimalField(max_digits=7, decimal_places=2, min_value=Decimal("0.1"), max_value=Decimal("1000"))
    length_cm = s.DecimalField(max_digits=7, decimal_places=1, min_value=Decimal("1"), max_value=Decimal("1000"))
    width_cm = s.DecimalField(max_digits=7, decimal_places=1, min_value=Decimal("1"), max_value=Decimal("1000"))
    height_cm = s.DecimalField(max_digits=7, decimal_places=1, min_value=Decimal("1"), max_value=Decimal("1000"))
    declared_value = s.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0"), required=False, default=Decimal("0"))
    currency = CCY

    def validate(self, a):
        from .rates import POSTAL, POSTAL_HINT
        errs = {}
        for side in ("origin", "destination"):
            c, pc = a[f"{side}_country"], a[f"{side}_postal"].strip()
            if not POSTAL[c].match(pc):
                errs[f"{side}_postal"] = f"Not a valid {c} postal code ({POSTAL_HINT[c]})."
            else:
                a[f"{side}_postal"] = pc.upper()
        if errs:
            raise s.ValidationError(errs)
        return a


class QuoteIn(s.Serializer):
    price = s.DecimalField(**MONEY)
    delivery_cost = s.DecimalField(**MONEY0, required=False, default=Decimal("0.00"))
    insurance_cost = s.DecimalField(**MONEY0, required=False, default=Decimal("0.00"))


class DispatchIn(s.Serializer):
    tracking_ref = s.CharField(max_length=80, min_length=3)


class EscrowIn(s.Serializer):
    price = s.DecimalField(**MONEY)
    currency = CCY
    art_id = s.UUIDField(required=False)
    delivery = DeliveryIn(required=False)
    parties = PartyIn(many=True, min_length=2, max_length=10)
    conditions = ConditionIn(many=True, required=False, max_length=10)


class BasisIn(s.Serializer):
    type = s.CharField(max_length=30)
    reference = s.CharField(max_length=80)
    sha256 = SHA


class AllocationRowIn(s.Serializer):
    customer_id = s.UUIDField()
    percent = s.DecimalField(max_digits=6, decimal_places=3, min_value=Decimal("0.001"), max_value=100, required=False)
    amount = s.DecimalField(**MONEY, required=False)
    beneficiary_ref = s.RegexField(r"^[A-Za-z0-9_.:-]{3,64}$", error_messages={"invalid": "An opaque reference, not an account number."})
    basis = BasisIn()


class AllocationsIn(s.Serializer):
    allocations = AllocationRowIn(many=True, min_length=1, max_length=10)


class ActionIn(s.Serializer):
    reason = s.CharField(max_length=240, required=False, allow_blank=True)
    refund_beneficiary_ref = s.RegexField(r"^[A-Za-z0-9_.:-]{3,64}$", required=False)


class DecisionIn(s.Serializer):
    decision = s.ChoiceField(choices=["approve", "reject"])
    note = s.CharField(max_length=200, required=False, allow_blank=True)


class BankPaymentIn(s.Serializer):
    action_id = s.UUIDField()


class BankEscrowIn(s.Serializer):
    transaction_id = s.UUIDField()


class WebhookIn(s.Serializer):
    id = s.CharField(max_length=80)
    type = s.CharField(max_length=60)
    data = s.DictField()


# ---- outputs ---------------------------------------------------------------

def money(x):
    return None if x is None else f"{x:.2f}"


def art_out(a):
    return {"id": str(a.public_id), "title": a.title, "artist_name": a.artist_name, "medium": a.medium, "year": a.year, "dimensions": a.dimensions,
            "edition": a.edition, "location": a.location, "identity_ref": a.identity_ref, "evidence": a.evidence, "created_at": a.created_at,
            "verification": [verification_out(v) for v in a.verifications.all()],
            "valuations": [valuation_out(v) for v in a.valuations.all()]}


def verification_out(v):
    return {"id": str(v.public_id), "art_id": str(v.art.public_id), "checklist": v.checklist, "outcome": v.outcome, "outcome_by": v.outcome_by,
            "note": v.outcome_note, "decided_at": v.decided_at}


def valuation_out(v):
    return {"id": str(v.public_id), "art_id": str(v.art.public_id), "status": v.status, "valuer_name": v.valuer_name,
            "valuer_credentials": v.valuer_credentials, "valued_on": v.valued_on, "currency": v.currency, "value_low": money(v.value_low),
            "value_high": money(v.value_high), "methodology": v.methodology, "assumptions": v.assumptions, "limitations": v.limitations,
            "report_sha256": v.report_sha256}


def application_out(a, history=True):
    from .models import StatusEvent
    out = {"id": str(a.public_id), "reference": a.reference, "status": a.status, "art_id": str(a.art.public_id),
           "requested_amount": money(a.requested_amount), "currency": a.currency, "purpose": a.purpose, "term_months": a.term_months,
           "bank_ref": a.bank_ref, "snapshot_sha256": a.snapshot_sha256, "submitted_at": a.submitted_at,
           "notice": "Credit decisions are made by the bank. This status mirrors what the bank has reported."}
    if history:
        out["history"] = [{"status": e.to_status, "actor": e.actor, "note": e.note, "at": e.at}
                          for e in StatusEvent.objects.filter(kind="finance", ref=str(a.public_id))]
    return out


def txn_out(t):
    from .models import StatusEvent
    from . import services
    dv = getattr(t, "delivery", None)
    return {"id": str(t.public_id), "reference": t.reference, "status": t.status, "price": money(t.price), "currency": t.currency,
            "breakdown": services.breakdown(t.price, dv.cost if dv else 0, dv.insurance_cost if dv else 0, t.platform_fee_percent),
            "delivery": None if dv is None else {"carrier": dv.carrier, "service": dv.service, "cost": money(dv.cost), "insurance_cost": money(dv.insurance_cost),
                                                 "status": dv.status, "tracking_ref": dv.tracking_ref, "rate_source": dv.rate_source, "rate_ref": dv.rate_ref,
                                                 "quote_doc_sha256": dv.quote_doc_sha256, "quote_doc_name": dv.quote_doc_name, "quote_valid_until": dv.quote_valid_until, "dispatched_at": dv.dispatched_at, "delivered_at": dv.delivered_at},
            "simulated": t.simulated, "bank_ref": t.bank_ref, "funds_cleared_at": t.funds_cleared_at,
            "art_id": t.art and str(t.art.public_id),
            "parties": [{"customer_id": str(p.customer.public_id), "name": p.customer.display_name, "role": p.role, "side": p.side}
                        for p in t.parties.select_related("customer")],
            "allocations": [{"customer_id": str(a.party.customer.public_id), "percent": (f"{a.percent.normalize():f}" if a.percent is not None else None), "amount": money(a.amount),
                             "basis": {"type": a.basis_type, "reference": a.basis_reference, "sha256": a.basis_sha256}}
                            for a in t.allocations.select_related("party__customer")],
            "conditions": [{"key": c.key, "description": c.description, "confirmed": c.confirmed_at is not None, "confirmed_at": c.confirmed_at}
                           for c in t.conditions.all()],
            "actions": [action_out(a) for a in t.actions.all()],
            "history": [{"status": e.to_status, "actor": e.actor, "note": e.note, "at": e.at}
                        for e in StatusEvent.objects.filter(kind="escrow", ref=str(t.public_id))],
            "notice": "Funds are held and moved by the bank. This record mirrors what the bank reports."}


def action_out(a):
    return {"id": str(a.public_id), "kind": a.kind, "status": a.status, "requested_by": str(a.requested_by.public_id),
            "approved_by": a.approved_by and str(a.approved_by.public_id), "created_at": a.created_at, "decided_at": a.decided_at,
            "payments": [payment_out(p) for p in a.payments.all()]}


def payment_out(p):
    return {"id": str(p.public_id), "reference": p.reference, "status": p.status, "amount": money(p.amount), "currency": p.currency,
            "purpose": p.purpose, "beneficiary_ref": p.beneficiary_ref, "simulated": p.simulated, "bank_ref": p.bank_ref}


def recon_out(r):
    return {"platform_ref": r.platform_ref, "bank_ref": r.bank_ref, "expected_amount": money(r.expected_amount),
            "actual_amount": money(r.actual_amount), "currency": r.currency, "state": r.state, "note": r.note, "updated_at": r.updated_at}
