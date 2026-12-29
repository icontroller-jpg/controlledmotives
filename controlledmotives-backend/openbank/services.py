"""
Business rules. Views stay thin; every state change goes through here so the rules live in one place.

What this module never does: approve credit, hold money, or decide that money moved. Those facts only ever arrive from the
bank (webhook events). We record intent, send instructions through the adapter, and record what the bank reports.
"""
import hashlib
import json
import secrets
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import audit, outbox
from .errors import ApiError
from .models import (Allocation, ArtRecord, Customer, Delivery, EscrowAction, EscrowCondition, EscrowParty, EscrowTransaction,
                     FinanceApplication, Payment, ReconciliationEntry, SessionToken, VerificationRequest, Valuation)

CENT = Decimal("0.01")
SESSION_MINUTES = 15
_B32 = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _ref(prefix):
    return f"{prefix}-" + "".join(secrets.choice(_B32) for _ in range(8))


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def live_payments():
    return bool(getattr(settings, "OPENBANK_LIVE", False))


def set_status(obj, kind, new, actor, note=""):
    old = obj.status
    if old == new:
        return
    obj.status = new
    obj.save(update_fields=["status"])
    audit.record_status(kind, str(obj.public_id), old, new, actor, note)


# --------------------------------------------------------------------------- #
#  Sessions
# --------------------------------------------------------------------------- #

def open_session(client, data):
    """The bank vouches for a customer; we mint a short, opaque session. We never see a bank password, PIN or OTP."""
    from datetime import timedelta
    cust, created = Customer.objects.get_or_create(client=client, subject=data["subject"], defaults=dict(display_name=data["display_name"]))
    cust.display_name = data["display_name"]
    cust.email = data.get("email", "")
    cust.roles = data.get("roles", [])
    cust.entitlements = data.get("entitlements", [])
    cust.kyc_status = data.get("kyc_status", "unknown")
    cust.save()
    SessionToken.objects.filter(customer=cust, revoked=False).update(revoked=True)
    raw, digest = SessionToken.new()
    exp = timezone.now() + timedelta(minutes=SESSION_MINUTES)
    SessionToken.objects.create(token_hash=digest, customer=cust, expires_at=exp)
    audit.log(f"client:{client.name}", "session.open", str(cust.public_id))
    return cust, raw, exp


# --------------------------------------------------------------------------- #
#  Art, verification, valuation
# --------------------------------------------------------------------------- #

def register_art(cust, d):
    art = ArtRecord.objects.create(owner=cust, **{k: d.get(k, "") for k in ("title", "artist_name", "medium", "dimensions", "edition", "location", "identity_ref")},
                                   year=d.get("year"), evidence=d.get("evidence", []))
    audit.log(f"customer:{cust.public_id}", "art.register", str(art.public_id))
    return art


DEFAULT_CHECKLIST = ["provenance_documents", "artist_or_estate_confirmation", "condition_report", "physical_identity"]


def request_verification(cust, art, checklist):
    v = VerificationRequest.objects.create(art=art, requested_by=cust, checklist=checklist or DEFAULT_CHECKLIST)
    audit.log(f"customer:{cust.public_id}", "verification.request", str(v.public_id), art=str(art.public_id))
    return v


def record_verification(client, v, outcome, note):
    if v.outcome != VerificationRequest.Outcome.NOT_ASSESSED:
        raise ApiError("already_decided", "An outcome is already recorded. Request a new verification to change it.", 409)
    v.outcome, v.outcome_note, v.outcome_by, v.decided_at = outcome, note, f"client:{client.name}", timezone.now()
    v.save()
    audit.log(f"client:{client.name}", "verification.outcome", str(v.public_id), outcome=outcome)
    return v


def request_valuation(cust, art):
    v = Valuation.objects.create(art=art, requested_by=cust)
    audit.log(f"customer:{cust.public_id}", "valuation.request", str(v.public_id))
    return v


def attach_valuation(client, art, d):
    if d["value_low"] > d["value_high"]:
        raise ApiError("validation_error", "value_low cannot exceed value_high.", 422)
    v = Valuation.objects.filter(art=art, status=Valuation.Status.REQUESTED).order_by("id").first() or Valuation(art=art)
    for k in ("valuer_name", "valuer_credentials", "valued_on", "currency", "value_low", "value_high", "methodology", "assumptions", "limitations", "report_sha256"):
        setattr(v, k, d.get(k) or "" if k not in ("valued_on", "value_low", "value_high") else d.get(k))
    v.status, v.attached_by = Valuation.Status.REPORT_ATTACHED, f"client:{client.name}"
    v.save()
    audit.log(f"client:{client.name}", "valuation.attach", str(v.public_id), art=str(art.public_id))
    return v


# --------------------------------------------------------------------------- #
#  Financing
# --------------------------------------------------------------------------- #

def missing_for_application(art):
    miss = []
    if not art.verifications.filter(outcome=VerificationRequest.Outcome.CONFIRMED).exists():
        miss.append("verification_confirmed")
    if not art.valuations.filter(status=Valuation.Status.REPORT_ATTACHED).exists():
        miss.append("independent_valuation")
    return miss


@transaction.atomic
def submit_application(cust, art, d):
    miss = missing_for_application(art)
    if miss and getattr(settings, "OPENBANK_REQUIRE_COMPLETE_APPLICATION", True):
        raise ApiError("application_incomplete", "The bank expects a confirmed verification and an independent valuation first.", 422, {"missing": miss})
    val = art.valuations.filter(status=Valuation.Status.REPORT_ATTACHED).order_by("-id").first()
    snap = {
        "customer": {"id": str(cust.public_id), "name": cust.display_name, "kyc_status_asserted_by_bank": cust.kyc_status},
        "artwork": {"id": str(art.public_id), "title": art.title, "artist": art.artist_name, "year": art.year, "medium": art.medium,
                    "dimensions": art.dimensions, "edition": art.edition, "location": art.location, "evidence": art.evidence},
        "verification": [{"outcome": v.outcome, "by": v.outcome_by, "note": v.outcome_note} for v in art.verifications.all()],
        "valuation": val and {"valuer": val.valuer_name, "credentials": val.valuer_credentials, "on": val.valued_on, "currency": val.currency,
                              "low": val.value_low, "high": val.value_high, "report_sha256": val.report_sha256, "limitations": val.limitations},
        "request": {"amount": d["requested_amount"], "currency": d["currency"], "purpose": d.get("purpose", ""), "term_months": d.get("term_months")},
        "completeness_gaps": miss,
    }
    snap = json.loads(json.dumps(snap, default=str))
    app = FinanceApplication.objects.create(
        reference=_ref("CM-FA"), client=cust.client, customer=cust, art=art, requested_amount=d["requested_amount"], currency=d["currency"],
        purpose=d.get("purpose", ""), term_months=d.get("term_months"), snapshot=snap, snapshot_sha256=_sha(snap))
    audit.record_status("finance", str(app.public_id), "", "submitted", f"customer:{cust.public_id}")
    audit.log(f"customer:{cust.public_id}", "finance.submit", str(app.public_id), reference=app.reference)
    outbox.queue(cust.client, "finance_application", app.public_id,
                 {"reference": app.reference, "snapshot_sha256": app.snapshot_sha256, "application": snap}, f"finance_application:{app.public_id}")
    return app


APP_FLOW = {
    "submitted": {"acknowledged", "under_review", "info_requested", "approved", "declined", "withdrawn"},
    "acknowledged": {"under_review", "info_requested", "approved", "declined", "withdrawn"},
    "under_review": {"info_requested", "approved", "declined", "withdrawn"},
    "info_requested": {"under_review", "approved", "declined", "withdrawn"},
    "approved": {"disbursed", "withdrawn"},
    "declined": set(), "disbursed": set(), "withdrawn": set(),
}
# Only the bank may report these; the customer may only withdraw.
BANK_ONLY = {"acknowledged", "under_review", "info_requested", "approved", "declined", "disbursed"}


# --------------------------------------------------------------------------- #
#  Escrow
# --------------------------------------------------------------------------- #

def platform_fee_percent():
    """The platform's cut as a percent of the artwork price, from settings (OPENBANK_PLATFORM_FEE_PERCENT, default 0)."""
    try:
        pct = Decimal(str(getattr(settings, "OPENBANK_PLATFORM_FEE_PERCENT", "0")))
    except InvalidOperation:
        pct = Decimal(-1)
    if pct < 0 or pct > 50:
        raise ApiError("misconfigured", "The platform fee setting is not a percent between 0 and 50.", 503)
    return pct


def platform_fee_ref():
    return str(getattr(settings, "OPENBANK_PLATFORM_FEE_BENEFICIARY_REF", "CM-PLATFORM-FEE"))


def breakdown(price, delivery_cost=Decimal("0"), insurance_cost=Decimal("0"), fee_percent=None):
    """The whole money picture of a sale, in exact cents.

    The buyer pays price + delivery + insurance into escrow. On release the bank pays three groups, and they add up to exactly that:
    the seller side (price minus the platform's cut, shared by the allocations), the platform's cut, and the carrier (delivery + insurance).
    The cut applies to the artwork price only. Delivery and insurance pass through at cost."""
    price, delivery_cost, insurance_cost = (Decimal(x).quantize(CENT) for x in (price, delivery_cost, insurance_cost))
    pct = platform_fee_percent() if fee_percent is None else Decimal(fee_percent)
    fee = (price * pct / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
    seller_net = price - fee
    carrier = delivery_cost + insurance_cost
    total = price + carrier
    assert seller_net + fee + carrier == total
    f = lambda x: f"{x:.2f}"
    return {"artwork_price": f(price), "delivery_cost": f(delivery_cost), "insurance_cost": f(insurance_cost), "buyer_total": f(total),
            "platform_fee_percent": f"{pct.normalize():f}", "platform_fee": f(fee), "seller_side_total": f(seller_net), "carrier_total": f(carrier)}


@transaction.atomic
def create_escrow(cust, d):
    art = None
    if d.get("art_id"):
        art = ArtRecord.objects.filter(public_id=d["art_id"], owner__client=cust.client).first()
        if art is None:
            raise ApiError("not_found", "That artwork does not exist, or is not yours to see.", 404)
    dv = d.get("delivery")
    if dv and (dv["cost"] + dv.get("insurance_cost", Decimal("0"))) > 0 and not dv.get("beneficiary_ref"):
        raise ApiError("validation_error", "Delivery has a cost, so it needs the carrier's beneficiary reference.", 422, {"field": "delivery.beneficiary_ref"})
    pct = platform_fee_percent()
    fee = Decimal(breakdown(d["price"], fee_percent=pct)["platform_fee"])
    txn = EscrowTransaction.objects.create(reference=_ref("CM-ES"), client=cust.client, created_by=cust, art=art, price=d["price"],
                                           currency=d["currency"], simulated=not live_payments(), platform_fee_percent=pct, platform_fee=fee,
                                           fee_beneficiary_ref=platform_fee_ref() if fee > 0 else "")
    if dv:
        Delivery.objects.create(txn=txn, carrier=dv["carrier"], service=dv.get("service", ""), cost=dv["cost"],
                                insurance_cost=dv.get("insurance_cost", Decimal("0")), beneficiary_ref=dv.get("beneficiary_ref", ""),
                                rate_source=dv.get("rate_source", "manual"), rate_ref=dv.get("rate_ref", ""),
                                quote_doc_sha256=dv.get("quote_doc_sha256", ""), quote_doc_name=dv.get("quote_doc_name", ""), quote_valid_until=dv.get("quote_valid_until"))
        txn.refresh_from_db()
    sides = {}
    for p in d["parties"]:
        c = Customer.objects.filter(public_id=p["customer_id"], client=cust.client).first()
        if c is None:
            raise ApiError("unknown_party", "A party is not a customer of this bank channel.", 422, {"customer_id": str(p["customer_id"])})
        if c.pk in sides:
            raise ApiError("validation_error", "A customer can appear only once.", 422)
        sides[c.pk] = p["side"]
        EscrowParty.objects.create(txn=txn, customer=c, role=p["role"], side=p["side"])
    if cust.pk not in sides:
        raise ApiError("not_a_party", "You must be one of the parties to open a transaction.", 422)
    sv = set(sides.values())
    if "buyer" not in sv or "seller" not in sv:
        raise ApiError("validation_error", "A transaction needs a buyer and a seller.", 422)
    for c in d.get("conditions", []):
        EscrowCondition.objects.create(txn=txn, key=c["key"], description=c["description"])
    if dv and not txn.conditions.filter(key="delivered").exists():
        # Delivery is always a release condition: the seller side is not paid until the buyer confirms the artwork arrived.
        EscrowCondition.objects.create(txn=txn, key="delivered", description="Artwork delivered and received in the agreed condition")
    audit.record_status("escrow", str(txn.public_id), "", "created", f"customer:{cust.public_id}")
    audit.log(f"customer:{cust.public_id}", "escrow.create", str(txn.public_id), reference=txn.reference, simulated=txn.simulated, buyer_total=str(txn.buyer_total),
              delivery_rate_source=dv.get("rate_source", "manual") if dv else None)
    ReconciliationEntry.objects.create(client=cust.client, platform_ref=txn.reference, expected_amount=txn.buyer_total, currency=txn.currency,
                                       note="Awaiting cleared funds")
    return txn


def split_amounts(price, percents):
    """Exact cents that sum to the price. Largest-remainder, so USD 20,000 at 70/20/10 is 14,000 / 4,000 / 2,000 and an awkward split never loses a cent."""
    raw = [price * Decimal(p) / Decimal(100) for p in percents]
    floors = [r.quantize(CENT, rounding=ROUND_DOWN) for r in raw]
    short = int(((price - sum(floors)) / CENT).to_integral_value())
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - floors[i]), i))
    for i in order[:short]:
        floors[i] += CENT
    return floors


@transaction.atomic
def set_allocations(cust, txn, rows):
    txn = EscrowTransaction.objects.select_for_update().get(pk=txn.pk)
    if txn.status != EscrowTransaction.Status.CREATED:
        raise ApiError("wrong_state", "Allocations can only be set once, before the instruction goes to the bank.", 409)
    me = txn.parties.filter(customer=cust).first()
    if me is None or me.side != "seller":
        raise ApiError("forbidden", "Only the seller side sets how proceeds are split.", 403)
    if len({str(r["customer_id"]) for r in rows}) != len(rows):
        raise ApiError("validation_error", "Each beneficiary can appear once.", 422)
    use_pct = all(r.get("percent") is not None for r in rows)
    use_amt = all(r.get("amount") is not None for r in rows)
    if use_pct == use_amt:
        raise ApiError("validation_error", "Give every row a percent, or every row an amount. Not a mix.", 422)
    if use_pct:
        if sum(Decimal(r["percent"]) for r in rows) != Decimal(100):
            raise ApiError("allocation_total", "Percentages must add to exactly 100.", 422)
        amounts = split_amounts(txn.seller_net, [r["percent"] for r in rows])
    else:
        amounts = [Decimal(r["amount"]).quantize(CENT) for r in rows]
        if sum(amounts) != txn.seller_net:
            raise ApiError("allocation_total", "Amounts must add up to exactly the seller side's share (price minus the platform's cut).", 422,
                           {"expected": str(txn.seller_net), "price": str(txn.price), "platform_fee": str(txn.platform_fee), "sum": str(sum(amounts))})
    for r, amt in zip(rows, amounts):
        party = txn.parties.filter(customer__public_id=r["customer_id"]).first()
        if party is None or party.side == "buyer":
            raise ApiError("unknown_party", "Every beneficiary must be a seller-side or beneficiary party of this transaction.", 422)
        b = r["basis"]
        Allocation.objects.create(txn=txn, party=party, percent=r.get("percent"), amount=amt, beneficiary_ref=r["beneficiary_ref"],
                                  basis_type=b["type"], basis_reference=b["reference"], basis_sha256=b["sha256"])
    set_status(txn, "escrow", "allocated", f"customer:{cust.public_id}", "Split recorded")
    audit.log(f"customer:{cust.public_id}", "escrow.allocate", str(txn.public_id), rows=len(rows))
    queue_instruction(txn)
    return txn


def instruction_payload(txn):
    return {
        "reference": txn.reference, "price": str(txn.price), "currency": txn.currency, "simulated": txn.simulated,
        "parties": [{"role": p.role, "side": p.side, "customer": str(p.customer.public_id)} for p in txn.parties.select_related("customer")],
        "allocations": [{"customer": str(a.party.customer.public_id), "amount": str(a.amount), "percent": a.percent and str(a.percent),
                         "beneficiary_ref": a.beneficiary_ref, "basis": {"type": a.basis_type, "reference": a.basis_reference, "sha256": a.basis_sha256}}
                        for a in txn.allocations.select_related("party__customer")],
        "conditions": [c.key for c in txn.conditions.all()],
        "breakdown": breakdown(txn.price, getattr(getattr(txn, "delivery", None), "cost", 0), getattr(getattr(txn, "delivery", None), "insurance_cost", 0), txn.platform_fee_percent),
        "platform_fee": {"amount": str(txn.platform_fee), "beneficiary_ref": txn.fee_beneficiary_ref},
        "delivery": None if getattr(txn, "delivery", None) is None else {
            "carrier": txn.delivery.carrier, "service": txn.delivery.service, "amount": str(txn.delivery_total), "beneficiary_ref": txn.delivery.beneficiary_ref,
            "rate_source": txn.delivery.rate_source, "quote_number": txn.delivery.rate_ref if txn.delivery.rate_source == "specialist_quote" else "",
            "quote_doc_sha256": txn.delivery.quote_doc_sha256},
    }


def queue_instruction(txn):
    return outbox.queue(txn.client, "escrow_instruction", txn.public_id, instruction_payload(txn), f"escrow_instruction:{txn.public_id}")


def confirm_condition(cust, txn, key):
    if txn.parties.filter(customer=cust, side="buyer").first() is None:
        raise ApiError("forbidden", "Only the buyer confirms a condition has been met.", 403)
    c = txn.conditions.filter(key=key).first()
    if c is None:
        raise ApiError("not_found", "No such condition on this transaction.", 404)
    dv = getattr(txn, "delivery", None)
    if key == "delivered" and dv is not None and dv.status == Delivery.Status.QUOTED:
        raise ApiError("not_dispatched", "The seller has not marked the artwork as dispatched yet.", 409)
    if c.confirmed_at is None:
        c.confirmed_by, c.confirmed_at = cust, timezone.now()
        c.save()
        if key == "delivered" and dv is not None:
            dv.status, dv.delivered_at = Delivery.Status.DELIVERED, c.confirmed_at
            dv.save(update_fields=["status", "delivered_at"])
        audit.log(f"customer:{cust.public_id}", "escrow.condition", str(txn.public_id), key=key)
    return c


@transaction.atomic
def dispatch_delivery(cust, txn, tracking_ref):
    """The seller side says the artwork has left. Only possible once the bank holds the buyer's cleared funds."""
    txn = EscrowTransaction.objects.select_for_update().get(pk=txn.pk)
    me = txn.parties.filter(customer=cust).first()
    if me is None or me.side != "seller":
        raise ApiError("forbidden", "Only the seller side marks the artwork as dispatched.", 403)
    dv = getattr(txn, "delivery", None)
    if dv is None:
        raise ApiError("not_found", "This sale has no delivery arranged.", 404)
    if txn.status != EscrowTransaction.Status.FUNDS_CLEARED:
        raise ApiError("funds_not_cleared", "Do not ship before the bank confirms it holds the buyer's cleared funds.", 409, {"status": txn.status})
    if dv.status != Delivery.Status.QUOTED:
        raise ApiError("wrong_state", "This delivery was already dispatched.", 409)
    dv.tracking_ref, dv.status, dv.dispatched_at = tracking_ref, Delivery.Status.DISPATCHED, timezone.now()
    dv.save(update_fields=["tracking_ref", "status", "dispatched_at"])
    audit.log(f"customer:{cust.public_id}", "escrow.dispatched", str(txn.public_id), tracking_ref=tracking_ref)
    return txn


@transaction.atomic
def request_action(cust, txn, kind, reason="", refund_beneficiary_ref=""):
    txn = EscrowTransaction.objects.select_for_update().get(pk=txn.pk)
    if txn.parties.filter(customer=cust).first() is None:
        raise ApiError("forbidden", "You are not a party to this transaction.", 403)
    if txn.status != EscrowTransaction.Status.FUNDS_CLEARED:
        raise ApiError("funds_not_cleared", "The bank has not confirmed cleared funds, so nothing can be released or refunded yet.", 409, {"status": txn.status})
    if txn.actions.filter(status__in=["pending_approval", "approved", "submitted"]).exists():
        raise ApiError("action_in_flight", "Another release or refund is already in progress.", 409)
    if kind == "release":
        open_conditions = list(txn.conditions.filter(confirmed_at__isnull=True).values_list("key", flat=True))
        if open_conditions:
            raise ApiError("conditions_open", "Release conditions have not all been confirmed.", 409, {"open": open_conditions})
    else:
        if not refund_beneficiary_ref:
            raise ApiError("validation_error", "A refund needs the buyer's refund beneficiary reference.", 422)
    a = EscrowAction.objects.create(txn=txn, kind=kind, requested_by=cust, reason=reason[:300])
    if kind == "refund":
        a.reason = f"{reason[:240]}|refund_to={refund_beneficiary_ref}"
        a.save(update_fields=["reason"])
    audit.record_status("action", str(a.public_id), "", "pending_approval", f"customer:{cust.public_id}", kind)
    audit.log(f"customer:{cust.public_id}", f"escrow.{kind}_request", str(txn.public_id), action_id=str(a.public_id))
    return a


@transaction.atomic
def decide_action(cust, action, approve, note=""):
    action = EscrowAction.objects.select_for_update().select_related("txn").get(pk=action.pk)
    txn = action.txn
    if txn.parties.filter(customer=cust).first() is None:
        raise ApiError("forbidden", "You are not a party to this transaction.", 403)
    if action.status != EscrowAction.Status.PENDING_APPROVAL:
        raise ApiError("wrong_state", "This request is no longer waiting for approval.", 409)
    if action.requested_by_id == cust.pk:
        raise ApiError("maker_checker", "A second person must approve. You cannot approve your own request.", 403)
    action.approved_by, action.decided_at = cust, timezone.now()
    action.save(update_fields=["approved_by", "decided_at"])
    if not approve:
        set_status(action, "action", "rejected", f"customer:{cust.public_id}", note)
        audit.log(f"customer:{cust.public_id}", "escrow.action_rejected", str(txn.public_id), action_id=str(action.public_id))
        return action
    set_status(action, "action", "approved", f"customer:{cust.public_id}", note)
    audit.log(f"customer:{cust.public_id}", "escrow.action_approved", str(txn.public_id), action_id=str(action.public_id))
    set_status(txn, "escrow", "release_pending" if action.kind == "release" else "refund_pending", f"customer:{cust.public_id}")
    create_payments(action)
    return action


def create_payments(action):
    """One payment per allocation (release) or one to the buyer (refund). Idempotent: a second call finds the same rows."""
    txn = action.txn
    if action.kind == "release":
        lines = [(a, "proceeds", a.amount, a.beneficiary_ref, f"Escrow {txn.reference} seller proceeds") for a in txn.allocations.all()]
        if txn.platform_fee > 0:
            lines.append((None, "platform_fee", txn.platform_fee, txn.fee_beneficiary_ref, f"Escrow {txn.reference} platform fee"))
        if txn.delivery_total > 0:
            lines.append((None, "delivery", txn.delivery_total, txn.delivery.beneficiary_ref, f"Escrow {txn.reference} delivery and insurance"))
    else:
        ref = action.reason.rsplit("refund_to=", 1)[-1]
        first = txn.allocations.first()
        lines = [(first, "refund", txn.buyer_total, ref, f"Refund {txn.reference}")]
    out = []
    for alloc, purpose, amount, bref, narrative in lines:
        p, created = Payment.objects.get_or_create(action=action, allocation=alloc, purpose=purpose, defaults=dict(
            reference=_ref("CM-PM"), client=txn.client, amount=amount, currency=txn.currency, beneficiary_ref=bref,
            narrative=narrative[:140], simulated=not live_payments()))
        if created:
            ReconciliationEntry.objects.create(client=txn.client, platform_ref=p.reference, expected_amount=amount, currency=txn.currency,
                                               note=f"Awaiting settlement of {action.kind}")
        outbox.queue(txn.client, "payment", p.public_id,
                     {"reference": p.reference, "escrow": txn.reference, "amount": str(p.amount), "currency": p.currency,
                      "beneficiary_ref": p.beneficiary_ref, "narrative": p.narrative, "simulated": p.simulated}, f"payment:{p.reference}")
        out.append(p)
    return out


# --------------------------------------------------------------------------- #
#  Outbox acknowledgements
# --------------------------------------------------------------------------- #

def on_delivered(msg, result):
    if msg.kind == "finance_application":
        app = FinanceApplication.objects.get(public_id=msg.ref)
        app.bank_ref = result.bank_ref
        app.save(update_fields=["bank_ref"])
        if app.status == "submitted":
            set_status(app, "finance", "acknowledged", "system", "Bank acknowledged receipt")
    elif msg.kind == "escrow_instruction":
        txn = EscrowTransaction.objects.get(public_id=msg.ref)
        txn.bank_ref = result.bank_ref
        txn.save(update_fields=["bank_ref"])
        if txn.status == "allocated":
            set_status(txn, "escrow", "awaiting_funds", "system", "Instruction accepted by the bank")
    elif msg.kind == "payment":
        p = Payment.objects.get(public_id=msg.ref)
        p.bank_ref = result.bank_ref
        p.save(update_fields=["bank_ref"])
        if p.status == "created":
            set_status(p, "payment", "submitted", "system", "Sent to the bank")
        if p.action.status == "approved":
            set_status(p.action, "action", "submitted", "system", "Instructions sent to the bank")


# --------------------------------------------------------------------------- #
#  Bank events (webhooks)
# --------------------------------------------------------------------------- #

def _recon(client, ref, bank_ref, expected, actual, currency, expected_currency=None):
    ok = expected is not None and Decimal(str(actual)) == expected and currency == expected_currency
    state = "matched" if ok else ("unknown_reference" if expected is None else "amount_mismatch")
    entry = ReconciliationEntry.objects.filter(client=client, platform_ref=ref).order_by("id").first()
    if entry is None or (entry.bank_ref and entry.bank_ref != bank_ref):
        entry = ReconciliationEntry(client=client, platform_ref=ref)
    entry.bank_ref, entry.actual_amount, entry.state, entry.updated_at = bank_ref, Decimal(str(actual)), state, timezone.now()
    entry.note = "" if ok else "Bank amount or currency differs from what the platform expected." if expected is not None else "Bank reported a reference the platform does not know."
    if entry.expected_amount is None:
        entry.expected_amount = expected
    entry.currency = currency or entry.currency
    entry.save()
    return ok


@transaction.atomic
def apply_bank_event(client, ev):
    """Returns (result, note). result: applied | rejected | ignored. Never raises for a well-formed event, so the bank gets a clear answer."""
    t, d = ev["type"], ev.get("data", {})
    actor = f"client:{client.name}"
    if t == "application.status_changed":
        app = FinanceApplication.objects.select_for_update().filter(client=client, reference=d.get("reference")).first()
        new = d.get("status")
        if app is None:
            return "rejected", "Unknown application reference."
        if new not in BANK_ONLY or new not in APP_FLOW.get(app.status, set()):
            return "rejected", f"Cannot move from {app.status} to {new}."
        if d.get("bank_ref"):
            app.bank_ref = d["bank_ref"][:64]
            app.save(update_fields=["bank_ref"])
        set_status(app, "finance", new, actor, str(d.get("note", ""))[:200])
        audit.log(actor, "bank.application_status", str(app.public_id), status=new)
        return "applied", ""
    if t == "escrow.funds_cleared":
        txn = EscrowTransaction.objects.select_for_update().filter(client=client, reference=d.get("reference")).first()
        if txn is None:
            _recon(client, str(d.get("reference")), d.get("bank_ref", ""), None, d.get("amount", 0), d.get("currency", ""))
            return "rejected", "Unknown escrow reference."
        if txn.status != "awaiting_funds":
            return "rejected", f"Not expecting funds while {txn.status}."
        if not _recon(client, txn.reference, d.get("bank_ref", ""), txn.buyer_total, d.get("amount", 0), d.get("currency", ""), txn.currency):
            return "rejected", "Amount or currency does not match. Recorded for reconciliation; nothing changed."
        txn.funds_cleared_at = timezone.now()
        txn.save(update_fields=["funds_cleared_at"])
        set_status(txn, "escrow", "funds_cleared", actor, "Bank confirmed cleared funds")
        audit.log(actor, "bank.funds_cleared", str(txn.public_id))
        return "applied", ""
    if t in ("payment.settled", "payment.failed"):
        p = Payment.objects.select_for_update().select_related("action__txn").filter(client=client, reference=d.get("reference")).first()
        if p is None:
            _recon(client, str(d.get("reference")), d.get("bank_ref", ""), None, d.get("amount", 0), d.get("currency", ""))
            return "rejected", "Unknown payment reference."
        if p.status in ("settled", "failed"):
            return "ignored", "Already final."
        if t == "payment.failed":
            set_status(p, "payment", "failed", actor, str(d.get("reason", ""))[:200])
            set_status(p.action, "action", "failed", actor, "A payment failed at the bank")
            audit.log(actor, "bank.payment_failed", p.reference)
            return "applied", ""
        if not _recon(client, p.reference, d.get("bank_ref", p.bank_ref), p.amount, d.get("amount", 0), d.get("currency", ""), p.currency):
            return "rejected", "Amount or currency does not match. Recorded for reconciliation; nothing changed."
        set_status(p, "payment", "settled", actor)
        audit.log(actor, "bank.payment_settled", p.reference)
        action = p.action
        if not action.payments.exclude(status="settled").exists():
            set_status(action, "action", "executed", actor)
            set_status(action.txn, "escrow", "released" if action.kind == "release" else "refunded", actor)
        return "applied", ""
    return "ignored", "Event type not used by the platform."
