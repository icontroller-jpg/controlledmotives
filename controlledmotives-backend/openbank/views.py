from django.db import transaction
from rest_framework import status as http
from rest_framework.response import Response

from . import audit, outbox, services
from . import serializers as ser
from .auth import needs_customer, needs_scope
from .base import OpenbankView
from .errors import ApiError
from .models import (ArtRecord, EscrowAction, EscrowTransaction, FinanceApplication, Payment, ReconciliationEntry,
                     VerificationRequest, Valuation, WebhookEvent)


def parse(cls, request, **ctx):
    s = cls(data=request.data, context=ctx)
    s.is_valid(raise_exception=True)
    return s.validated_data


def _get(model, request, pk, **flt):
    obj = model.objects.filter(public_id=pk, **flt).first()
    if obj is None:
        raise ApiError("not_found", "That record does not exist, or is not yours to see.", 404)
    return obj


def _is_bank(request, scope):
    p = request.user
    return p.kind == "client" and p.client.has_scope(scope)


# ---- identity --------------------------------------------------------------

class BankSession(OpenbankView):
    permission_classes = [needs_scope("identity:session")]

    def post(self, request):
        d = parse(ser.BankSessionIn, request)
        cust, raw, exp = services.open_session(request.user.client, d)
        return Response({"access_token": raw, "token_type": "Bearer", "expires_at": exp,
                         "customer": {"id": str(cust.public_id), "name": cust.display_name, "roles": cust.roles, "entitlements": cust.entitlements}},
                        status=http.HTTP_201_CREATED)


class Me(OpenbankView):
    permission_classes = [needs_customer()]

    def get(self, request):
        from .demo import is_demo_customer
        c = request.user.customer
        return Response({"id": str(c.public_id), "name": c.display_name, "email": c.email, "roles": c.roles, "kyc_status": c.kyc_status,
                         "sandbox_demo": is_demo_customer(c)})


class Eligibility(OpenbankView):
    """What the bank has enabled for this customer. We do not decide eligibility; we relay the bank's flags."""
    permission_classes = [needs_customer()]

    def get(self, request):
        c = request.user.customer
        ent = c.entitlements or []
        return Response({"art_register": "art_register" in ent, "finance_apply": "finance_apply" in ent, "escrow_party": "escrow_party" in ent,
                         "kyc_status": c.kyc_status, "decided_by": "bank"})


# ---- art -------------------------------------------------------------------

class ArtCreate(OpenbankView):
    permission_classes = [needs_customer("art_register")]

    def get(self, request):
        qs = ArtRecord.objects.filter(owner=request.user.customer).prefetch_related("verifications", "valuations").order_by("-id")[:200]
        return Response({"items": [ser.art_out(a) for a in qs]})

    def post(self, request):
        def work():
            d = parse(ser.ArtIn, request)
            a = services.register_art(request.user.customer, d)
            return Response(ser.art_out(a), status=201)
        return self.idempotent(request, work)


class ArtDetail(OpenbankView):
    def get(self, request, pk):
        p = request.user
        if p.kind == "customer":
            a = _get(ArtRecord, request, pk, owner=p.customer)
        elif p.client.has_scope("finance:read"):
            a = _get(ArtRecord, request, pk, owner__client=p.client)
        else:
            raise ApiError("forbidden", "This credential cannot read artworks.", 403)
        return Response(ser.art_out(a))


class ArtVerification(OpenbankView):
    permission_classes = [needs_customer("art_register")]

    def post(self, request, pk):
        def work():
            a = _get(ArtRecord, request, pk, owner=request.user.customer)
            d = parse(ser.VerificationIn, request)
            return Response(ser.verification_out(services.request_verification(request.user.customer, a, d.get("checklist"))), status=201)
        return self.idempotent(request, work)


class VerificationOutcome(OpenbankView):
    """Addition to Appendix A: how an independent specialist or the bank records the result."""
    permission_classes = [needs_scope("verification:record")]

    def post(self, request, pk):
        def work():
            v = _get(VerificationRequest, request, pk)
            d = parse(ser.VerificationOutcomeIn, request)
            return Response(ser.verification_out(services.record_verification(request.user.client, v, d["outcome"], d.get("note", ""))))
        return self.idempotent(request, work)


class ValuationCreate(OpenbankView):
    def post(self, request):
        p = request.user

        def work():
            if p.kind == "customer":
                d = parse(ser.ValuationIn, request, report=False)
                a = _get(ArtRecord, request, d["art_id"], owner=p.customer)
                return Response(ser.valuation_out(services.request_valuation(p.customer, a)), status=201)
            if not p.client.has_scope("valuation:write"):
                raise ApiError("forbidden", "This credential lacks the 'valuation:write' scope.", 403)
            d = parse(ser.ValuationIn, request, report=True)
            a = _get(ArtRecord, request, d["art_id"])
            return Response(ser.valuation_out(services.attach_valuation(p.client, a, d)), status=201)
        return self.idempotent(request, work)


# ---- financing -------------------------------------------------------------

class ApplicationCreate(OpenbankView):
    permission_classes = [needs_customer("finance_apply")]

    def get(self, request):
        qs = FinanceApplication.objects.filter(customer=request.user.customer).select_related("art").order_by("-id")[:200]
        return Response({"items": [ser.application_out(a) for a in qs]})

    def post(self, request):
        def work():
            d = parse(ser.ApplicationIn, request)
            a = _get(ArtRecord, request, d["art_id"], owner=request.user.customer)
            return Response(ser.application_out(services.submit_application(request.user.customer, a, d)), status=201)
        return self.idempotent(request, work)


class ApplicationDetail(OpenbankView):
    def get(self, request, pk):
        p = request.user
        if p.kind == "customer":
            app = _get(FinanceApplication, request, pk, customer=p.customer)
        elif p.client.has_scope("finance:read"):
            app = _get(FinanceApplication, request, pk, client=p.client)
        else:
            raise ApiError("forbidden", "This credential cannot read applications.", 403)
        out = ser.application_out(app)
        if p.kind == "client":
            out["snapshot"] = app.snapshot
        return Response(out)


# ---- escrow ----------------------------------------------------------------

def _txn_for(request, pk):
    p = request.user
    if p.kind == "customer":
        t = _get(EscrowTransaction, request, pk, client=p.client)
        if not t.parties.filter(customer=p.customer).exists():
            raise ApiError("not_found", "That record does not exist, or is not yours to see.", 404)
        return t
    if p.client.has_scope("escrow:read"):
        return _get(EscrowTransaction, request, pk, client=p.client)
    raise ApiError("forbidden", "This credential cannot read escrow transactions.", 403)


class EscrowCreate(OpenbankView):
    permission_classes = [needs_customer("escrow_party")]

    def get(self, request):
        qs = EscrowTransaction.objects.filter(parties__customer=request.user.customer).select_related("art").order_by("-id")[:200]
        return Response({"items": [ser.txn_out(t) for t in qs]})

    def post(self, request):
        def work():
            d = parse(ser.EscrowIn, request)
            return Response(ser.txn_out(services.create_escrow(request.user.customer, d)), status=201)
        return self.idempotent(request, work)


class EscrowQuote(OpenbankView):
    """Preview the money picture of a sale before opening it. Same arithmetic as the real thing; changes nothing."""
    permission_classes = [needs_customer("escrow_party")]

    def get(self, request):
        s = ser.QuoteIn(data=request.query_params)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        return Response(services.breakdown(d["price"], d["delivery_cost"], d["insurance_cost"]))


class EscrowRates(OpenbankView):
    """Look up delivery rates for India and Canada. A lookup only: nothing is booked and nothing is recorded."""
    permission_classes = [needs_customer("escrow_party")]

    def get(self, request):
        from . import rates
        s = ser.RatesIn(data=request.query_params)
        s.is_valid(raise_exception=True)
        return Response(rates.lookup(dict(s.validated_data)))


class EscrowDispatch(OpenbankView):
    permission_classes = [needs_customer("escrow_party")]

    def post(self, request, pk):
        def work():
            t = _txn_for(request, pk)
            d = parse(ser.DispatchIn, request)
            return Response(ser.txn_out(services.dispatch_delivery(request.user.customer, t, d["tracking_ref"])))
        return self.idempotent(request, work)


class EscrowAllocations(OpenbankView):
    permission_classes = [needs_customer("escrow_party")]

    def post(self, request, pk):
        def work():
            t = _txn_for(request, pk)
            d = parse(ser.AllocationsIn, request)
            return Response(ser.txn_out(services.set_allocations(request.user.customer, t, d["allocations"])), status=201)
        return self.idempotent(request, work)


class EscrowStatus(OpenbankView):
    def get(self, request, pk):
        return Response(ser.txn_out(_txn_for(request, pk)))


class ConditionConfirm(OpenbankView):
    permission_classes = [needs_customer("escrow_party")]

    def post(self, request, pk, key):
        def work():
            services.confirm_condition(request.user.customer, _txn_for(request, pk), key)
            return Response(ser.txn_out(_txn_for(request, pk)))
        return self.idempotent(request, work)


class _ActionRequest(OpenbankView):
    permission_classes = [needs_customer("escrow_party")]
    kind = None

    def post(self, request, pk):
        def work():
            t = _txn_for(request, pk)
            d = parse(ser.ActionIn, request)
            a = services.request_action(request.user.customer, t, self.kind, d.get("reason", ""), d.get("refund_beneficiary_ref", ""))
            return Response(ser.action_out(a), status=201)
        return self.idempotent(request, work)


class ReleaseRequest(_ActionRequest):
    kind = "release"


class RefundRequest(_ActionRequest):
    kind = "refund"


class ActionDecision(OpenbankView):
    """Addition to Appendix A: the second person's approve / reject (maker-checker)."""
    permission_classes = [needs_customer("escrow_party")]

    def post(self, request, pk):
        def work():
            a = _get(EscrowAction, request, pk, txn__client=request.user.client)
            d = parse(ser.DecisionIn, request)
            a = services.decide_action(request.user.customer, a, d["decision"] == "approve", d.get("note", ""))
            return Response(ser.action_out(a))
        return self.idempotent(request, work)


# ---- bank-side -------------------------------------------------------------

class BankPaymentCreate(OpenbankView):
    """(Re)dispatch payment instructions for an approved action. Normally automatic on approval; this is the manual, idempotent path."""
    permission_classes = [needs_scope("bank:payments")]

    def post(self, request):
        def work():
            d = parse(ser.BankPaymentIn, request)
            a = _get(EscrowAction, request, d["action_id"], txn__client=request.user.client)
            if a.status not in ("approved", "submitted"):
                raise ApiError("wrong_state", "Only an approved action can be sent to the bank.", 409, {"status": a.status})
            pays = services.create_payments(a)
            return Response({"payments": [ser.payment_out(p) for p in pays]}, status=201)
        return self.idempotent(request, work)


class BankPaymentDetail(OpenbankView):
    permission_classes = [needs_scope("bank:payments")]

    def get(self, request, pk):
        return Response(ser.payment_out(_get(Payment, request, pk, client=request.user.client)))


class BankEscrowInstruction(OpenbankView):
    """(Re)queue the structured escrow instruction for an allocated transaction. Idempotent."""
    permission_classes = [needs_scope("bank:escrow")]

    def post(self, request):
        def work():
            d = parse(ser.BankEscrowIn, request)
            t = _get(EscrowTransaction, request, d["transaction_id"], client=request.user.client)
            if t.status == "created":
                raise ApiError("wrong_state", "No allocations have been recorded yet.", 409)
            m = services.queue_instruction(t)
            return Response({"reference": t.reference, "message_status": m.status, "instruction": services.instruction_payload(t)}, status=201)
        return self.idempotent(request, work)


class BankReconciliation(OpenbankView):
    permission_classes = [needs_scope("bank:reconcile")]

    def get(self, request):
        qs = ReconciliationEntry.objects.filter(client=request.user.client).order_by("-updated_at")
        st = request.query_params.get("state")
        if st:
            qs = qs.filter(state=st)
        return Response({"entries": [ser.recon_out(r) for r in qs[:500]]})


class NmbWebhook(OpenbankView):
    """Signed events from the bank. A repeated event id is acknowledged and not applied twice."""
    permission_classes = [needs_scope("webhooks:send")]

    def post(self, request):
        ev = parse(ser.WebhookIn, request)
        client = request.user.client
        rec, created = WebhookEvent.objects.get_or_create(client=client, event_id=ev["id"], defaults=dict(type=ev["type"], payload=request.data))
        if not created and rec.result != "rejected":
            return Response({"result": "duplicate"}, status=200)  # a rejected event may be retried once the platform has caught up
        result, note = services.apply_bank_event(client, ev)
        rec.result, rec.note = result, note[:255]
        rec.save(update_fields=["result", "note"])
        audit.log(f"client:{client.name}", "webhook", ev["id"], type=ev["type"], result=result)
        return Response({"result": result, "note": note}, status=200 if result != "rejected" else 422)


class OpenApiDoc(OpenbankView):
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        from .openapi import build
        return Response(build())
