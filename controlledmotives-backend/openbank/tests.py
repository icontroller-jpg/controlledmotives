import json
import uuid
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import get_resolver

from . import audit, outbox, services, signing
from .models import (ApiClient, AuditEvent, Customer, EscrowTransaction, FinanceApplication, ImmutableError, OutboxMessage,
                     Payment, ReconciliationEntry, StatusEvent)
from .openapi import build

BASE = "/api/v1"


@override_settings(ROOT_URLCONF="openbank.test_urls")
class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.keys = {}
        self.bank = self.make_client("nmb", "bank", ["identity:session", "finance:read", "escrow:read", "bank:payments", "bank:escrow", "bank:reconcile", "webhooks:send"])
        self.spec = self.make_client("valuer", "specialist", ["verification:record", "valuation:write"])
        self.other = self.make_client("otherbank", "bank", ["identity:session", "finance:read", "escrow:read", "webhooks:send"])

    def make_client(self, name, kind, scopes):
        priv, pub = signing.new_keypair()
        c = ApiClient.objects.create(name=name, kind=kind, key_id="k_" + name, public_key=pub, scopes=scopes)
        self.keys[name] = priv
        return c

    # signed server call
    def call(self, client, method, path, body=None, idem=None, **extra):
        raw = b"" if body is None else json.dumps(body).encode()
        full = f"{BASE}{path}"
        h = signing.sign_headers(self.keys[client.name], client.key_id, method, full, raw)
        hdr = {"HTTP_" + k.upper().replace("-", "_"): v for k, v in h.items()}
        if idem:
            hdr["HTTP_IDEMPOTENCY_KEY"] = idem
        hdr.update(extra)
        with self.captureOnCommitCallbacks(execute=True):   # TestCase never commits, so run the after-commit delivery explicitly
            return getattr(self.client, method.lower())(full, data=raw, content_type="application/json", **hdr)

    def cust_call(self, token, method, path, body=None, idem=None):
        hdr = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        if idem is not False:
            hdr["HTTP_IDEMPOTENCY_KEY"] = idem or uuid.uuid4().hex
        raw = b"" if body is None else json.dumps(body).encode()
        with self.captureOnCommitCallbacks(execute=True):
            return getattr(self.client, method.lower())(f"{BASE}{path}", data=raw, content_type="application/json", **hdr)

    def session(self, subject, name, ents=("art_register", "finance_apply", "escrow_party"), client=None, roles=("customer",)):
        client = client or self.bank
        r = self.call(client, "POST", "/auth/bank-session/", dict(subject=subject, display_name=name, roles=list(roles), entitlements=list(ents), kyc_status="verified"), idem=uuid.uuid4().hex)
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["access_token"], r.json()["customer"]["id"]

    def art(self, tok, verified=True, valued=True):
        r = self.cust_call(tok, "POST", "/artworks/", dict(title="Untitled No. 4", artist_name="A. Artist", year=2021, evidence=[dict(kind="invoice", filename="inv.pdf", sha256="a" * 64)]))
        self.assertEqual(r.status_code, 201, r.content)
        aid = r.json()["id"]
        if verified:
            v = self.cust_call(tok, "POST", f"/artworks/{aid}/verification/", {}).json()
            r = self.call(self.spec, "POST", f"/verifications/{v['id']}/outcome/", dict(outcome="confirmed", note="ok"), idem=uuid.uuid4().hex)
            self.assertEqual(r.status_code, 200, r.content)
        if valued:
            r = self.call(self.spec, "POST", "/valuations/", dict(art_id=aid, valuer_name="V Ltd", valuer_credentials="MRICS", valued_on="2026-11-01", currency="USD",
                                                                    value_low="18000.00", value_high="24000.00", report_sha256="b" * 64), idem=uuid.uuid4().hex)
            self.assertEqual(r.status_code, 201, r.content)
        return aid


class AuthAndSigning(Base):
    def test_unsigned_and_bad_signature_rejected(self):
        self.assertEqual(self.client.post(f"{BASE}/auth/bank-session/", data="{}", content_type="application/json").status_code, 401)
        raw = b"{}"
        h = signing.sign_headers(self.keys["nmb"], "k_nmb", "POST", f"{BASE}/auth/bank-session/", raw)
        h["X-CM-Signature"] = h["X-CM-Signature"][:-4] + "AAAA"
        r = self.client.post(f"{BASE}/auth/bank-session/", data=raw, content_type="application/json", **{"HTTP_" + k.upper().replace("-", "_"): v for k, v in h.items()})
        self.assertEqual(r.status_code, 401)

    def test_tampered_body_and_replayed_nonce(self):
        raw = b'{"subject":"s","display_name":"S"}'
        h = signing.sign_headers(self.keys["nmb"], "k_nmb", "POST", f"{BASE}/auth/bank-session/", raw)
        hdr = {"HTTP_" + k.upper().replace("-", "_"): v for k, v in h.items()}
        hdr["HTTP_IDEMPOTENCY_KEY"] = "key-12345678"
        self.assertEqual(self.client.post(f"{BASE}/auth/bank-session/", data=b'{"subject":"x","display_name":"S"}', content_type="application/json", **hdr).status_code, 401)
        ok = self.client.post(f"{BASE}/auth/bank-session/", data=raw, content_type="application/json", **hdr)
        self.assertEqual(ok.status_code, 201)
        again = self.client.post(f"{BASE}/auth/bank-session/", data=raw, content_type="application/json", **hdr)
        self.assertEqual(again.status_code, 401)
        self.assertEqual(again.json()["error"]["code"], "signature_replayed")

    def test_old_timestamp_rejected(self):
        raw = b"{}"
        h = signing.sign_headers(self.keys["nmb"], "k_nmb", "POST", f"{BASE}/auth/bank-session/", raw, now=1_000_000)
        r = self.client.post(f"{BASE}/auth/bank-session/", data=raw, content_type="application/json", **{"HTTP_" + k.upper().replace("-", "_"): v for k, v in h.items()})
        self.assertEqual(r.status_code, 401)

    def test_scope_is_enforced(self):
        r = self.call(self.spec, "POST", "/auth/bank-session/", dict(subject="s", display_name="S"), idem="key-12345678")
        self.assertEqual(r.status_code, 403)

    def test_inactive_client_rejected(self):
        self.bank.is_active = False
        self.bank.save()
        self.assertEqual(self.call(self.bank, "GET", "/bank/reconciliation/").status_code, 401)

    def test_customer_session_and_entitlements(self):
        tok, _ = self.session("c1", "Cust", ents=())
        self.assertEqual(self.cust_call(tok, "GET", "/customers/me/", idem=False).status_code, 200)
        e = self.cust_call(tok, "GET", "/customers/eligibility/", idem=False).json()
        self.assertEqual((e["art_register"], e["decided_by"]), (False, "bank"))
        self.assertEqual(self.cust_call(tok, "POST", "/artworks/", dict(title="t", artist_name="a")).status_code, 403)
        self.assertEqual(self.cust_call("cmb_nope", "GET", "/customers/me/", idem=False).status_code, 401)

    def test_new_session_revokes_old(self):
        t1, _ = self.session("c1", "Cust")
        t2, _ = self.session("c1", "Cust")
        self.assertEqual(self.cust_call(t1, "GET", "/customers/me/", idem=False).status_code, 401)
        self.assertEqual(self.cust_call(t2, "GET", "/customers/me/", idem=False).status_code, 200)

    def test_no_store_headers_and_error_shape(self):
        r = self.cust_call("cmb_x", "GET", "/customers/me/", idem=False)
        self.assertIn("no-store", r["Cache-Control"])
        self.assertEqual(set(r.json()["error"]) >= {"code", "message"}, True)


class Lists(Base):
    def test_customer_lists_only_their_own(self):
        a_t, _ = self.session("a", "A")
        b_t, _ = self.session("b", "B")
        self.art(a_t)
        self.art(b_t)
        mine = self.cust_call(a_t, "GET", "/artworks/", idem=False).json()["items"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["verification"][0]["outcome"], "confirmed")
        self.assertEqual(self.cust_call(a_t, "GET", "/finance/applications/", idem=False).json()["items"], [])
        self.assertEqual(self.cust_call(a_t, "GET", "/escrow/transactions/", idem=False).json()["items"], [])


class Idempotency(Base):
    def test_replay_returns_same_response_and_creates_once(self):
        tok, _ = self.session("c1", "Cust")
        body = dict(title="One", artist_name="A")
        r1 = self.cust_call(tok, "POST", "/artworks/", body, idem="same-key-1")
        r2 = self.cust_call(tok, "POST", "/artworks/", body, idem="same-key-1")
        self.assertEqual((r1.status_code, r2.status_code), (201, 201))
        self.assertEqual(r1.json()["id"], r2.json()["id"])
        self.assertEqual(r2["Idempotent-Replay"], "true")
        from .models import ArtRecord
        self.assertEqual(ArtRecord.objects.count(), 1)

    def test_same_key_different_body_conflicts(self):
        tok, _ = self.session("c1", "Cust")
        self.cust_call(tok, "POST", "/artworks/", dict(title="One", artist_name="A"), idem="same-key-2")
        r = self.cust_call(tok, "POST", "/artworks/", dict(title="Two", artist_name="A"), idem="same-key-2")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "idempotency_key_reuse"))

    def test_key_required_and_failed_request_can_retry(self):
        tok, _ = self.session("c1", "Cust")
        self.assertEqual(self.cust_call(tok, "POST", "/artworks/", dict(title="x", artist_name="y"), idem=False).json()["error"]["code"], "idempotency_key_required")
        bad = self.cust_call(tok, "POST", "/artworks/", dict(title="x"), idem="retry-key-1")
        self.assertEqual(bad.status_code, 422)
        good = self.cust_call(tok, "POST", "/artworks/", dict(title="x", artist_name="y"), idem="retry-key-1")
        self.assertEqual(good.status_code, 201)


class Financing(Base):
    def test_full_flow_bank_decides(self):
        tok, cid = self.session("c1", "Collector")
        aid = self.art(tok)
        r = self.cust_call(tok, "POST", "/finance/applications/", dict(art_id=aid, requested_amount="10000", currency="USD", purpose="Working capital", term_months=12))
        self.assertEqual(r.status_code, 201, r.content)
        app = r.json()
        self.assertTrue(app["reference"].startswith("CM-FA-"))
        # sandbox adapter acknowledged on commit
        got = self.cust_call(tok, "GET", f"/finance/applications/{app['id']}/", idem=False).json()
        self.assertEqual(got["status"], "acknowledged")
        self.assertTrue(got["bank_ref"].startswith("SBX-APP-"))
        self.assertIn("bank", got["notice"])
        # only the bank can move it on
        ev = lambda i, st: self.call(self.bank, "POST", "/webhooks/nmb/", dict(id=i, type="application.status_changed", data=dict(reference=app["reference"], status=st)), idem=None)
        self.assertEqual(ev("e1", "approved").status_code, 200)
        self.assertEqual(ev("e2", "under_review").status_code, 422)   # approved -> under_review is not allowed
        bank_view = self.call(self.bank, "GET", f"/finance/applications/{app['id']}/").json()
        self.assertEqual(bank_view["status"], "approved")
        self.assertEqual(bank_view["snapshot"]["valuation"]["low"], "18000.00")
        self.assertEqual(len(bank_view["snapshot_sha256"]), 64)

    def test_incomplete_application_lists_gaps(self):
        tok, _ = self.session("c1", "Collector")
        aid = self.art(tok, verified=False, valued=False)
        r = self.cust_call(tok, "POST", "/finance/applications/", dict(art_id=aid, requested_amount="100", currency="USD"))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(sorted(r.json()["error"]["details"]["missing"]), ["independent_valuation", "verification_confirmed"])
        with override_settings(OPENBANK_REQUIRE_COMPLETE_APPLICATION=False):
            self.assertEqual(self.cust_call(tok, "POST", "/finance/applications/", dict(art_id=aid, requested_amount="100", currency="USD")).status_code, 201)

    def test_tenant_isolation(self):
        tok, _ = self.session("c1", "Collector")
        aid = self.art(tok)
        app = self.cust_call(tok, "POST", "/finance/applications/", dict(art_id=aid, requested_amount="100", currency="USD")).json()
        self.assertEqual(self.call(self.other, "GET", f"/finance/applications/{app['id']}/").status_code, 404)
        self.assertEqual(self.call(self.other, "GET", f"/artworks/{aid}/").status_code, 404)
        tok2, _ = self.session("c2", "Someone else")
        self.assertEqual(self.cust_call(tok2, "GET", f"/finance/applications/{app['id']}/", idem=False).status_code, 404)
        self.assertEqual(self.cust_call(tok2, "GET", f"/artworks/{aid}/", idem=False).status_code, 404)

    def test_verification_outcome_only_once_and_scope(self):
        tok, _ = self.session("c1", "Collector")
        aid = self.art(tok, verified=False, valued=False)
        v = self.cust_call(tok, "POST", f"/artworks/{aid}/verification/", {}).json()
        self.assertEqual(self.call(self.bank, "POST", f"/verifications/{v['id']}/outcome/", dict(outcome="confirmed"), idem="k-12345678").status_code, 403)
        self.assertEqual(self.call(self.spec, "POST", f"/verifications/{v['id']}/outcome/", dict(outcome="confirmed"), idem="k-12345679").status_code, 200)
        self.assertEqual(self.call(self.spec, "POST", f"/verifications/{v['id']}/outcome/", dict(outcome="not_confirmed"), idem="k-12345670").status_code, 409)


class Escrow(Base):
    def setUp(self):
        super().setUp()
        self.buyer_t, self.buyer = self.session("buy", "Buyer", roles=("customer",))
        self.gal_t, self.gal = self.session("gal", "Gallery", roles=("gallery",))
        self.art_t, self.artist = self.session("art", "Artist", roles=("artist",))
        self.adv_t, self.adv = self.session("adv", "Advisor", roles=("advisor",))

    def open(self, price="20000.00"):
        r = self.cust_call(self.gal_t, "POST", "/escrow/transactions/", dict(price=price, currency="USD", parties=[
            dict(customer_id=self.buyer, role="buyer", side="buyer"), dict(customer_id=self.gal, role="gallery", side="seller"),
            dict(customer_id=self.artist, role="artist", side="beneficiary"), dict(customer_id=self.adv, role="advisor", side="beneficiary")],
            conditions=[dict(key="delivered", description="Artwork delivered and condition checked")]))
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def basis(self, n):
        return dict(type="commission_agreement", reference=f"CA-{n}", sha256=str(n) * 64)

    def split(self, txn, pct=(70, 20, 10)):
        rows = [dict(customer_id=c, percent=p, beneficiary_ref=f"ben-{i}", basis=self.basis(i + 1)) for i, (c, p) in enumerate(zip((self.gal, self.artist, self.adv), pct))]
        return self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/allocations/", dict(allocations=rows))

    def fund(self, txn, amount="20000.00", cur="USD", eid=None):
        return self.call(self.bank, "POST", "/webhooks/nmb/", dict(id=eid or uuid.uuid4().hex, type="escrow.funds_cleared", data=dict(reference=txn["reference"], amount=amount, currency=cur, bank_ref="B1")))

    def test_usd_20000_split_70_20_10(self):
        txn = self.open()
        r = self.split(txn)
        self.assertEqual(r.status_code, 201, r.content)
        amounts = {a["customer_id"]: a["amount"] for a in r.json()["allocations"]}
        self.assertEqual((amounts[self.gal], amounts[self.artist], amounts[self.adv]), ("14000.00", "4000.00", "2000.00"))
        st = self.cust_call(self.buyer_t, "GET", f"/escrow/transactions/{txn['id']}/status/", idem=False).json()
        self.assertEqual(st["status"], "awaiting_funds")
        self.assertTrue(st["simulated"])

    def test_awkward_split_never_loses_a_cent(self):
        for price in ("100.01", "0.05", "19999.99"):
            self.assertEqual(sum(services.split_amounts(Decimal(price), [Decimal("33.333"), Decimal("33.333"), Decimal("33.334")])), Decimal(price))

    def test_split_validation(self):
        txn = self.open()
        self.assertEqual(self.split(txn, (70, 20, 20)).json()["error"]["code"], "allocation_total")
        rows = [dict(customer_id=self.gal, amount="19999.00", beneficiary_ref="ben-1", basis=self.basis(1))]
        self.assertEqual(self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/allocations/", dict(allocations=rows)).json()["error"]["code"], "allocation_total")
        rows = [dict(customer_id=self.buyer, percent=100, beneficiary_ref="ben-1", basis=self.basis(1))]
        self.assertEqual(self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/allocations/", dict(allocations=rows)).status_code, 422)
        # only the seller side may split
        rows = [dict(customer_id=self.gal, percent=100, beneficiary_ref="ben-1", basis=self.basis(1))]
        self.assertEqual(self.cust_call(self.buyer_t, "POST", f"/escrow/transactions/{txn['id']}/allocations/", dict(allocations=rows)).status_code, 403)
        # an account number is not an acceptable beneficiary reference
        rows = [dict(customer_id=self.gal, percent=100, beneficiary_ref="12 3456 7890", basis=self.basis(1))]
        self.assertEqual(self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/allocations/", dict(allocations=rows)).status_code, 422)

    def test_nothing_moves_before_cleared_funds(self):
        txn = self.open()
        self.split(txn)
        r = self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/release-request/", {})
        self.assertEqual(r.json()["error"]["code"], "funds_not_cleared")

    def test_wrong_amount_does_not_clear_funds_and_is_reconciled(self):
        txn = self.open()
        self.split(txn)
        self.assertEqual(self.fund(txn, "19000.00").status_code, 422)
        self.assertEqual(self.fund(txn, cur="ZWG").status_code, 422)
        self.assertEqual(EscrowTransaction.objects.get(reference=txn["reference"]).status, "awaiting_funds")
        rec = self.call(self.bank, "GET", "/bank/reconciliation/?state=amount_mismatch").json()["entries"]
        self.assertEqual(rec[0]["platform_ref"], txn["reference"])

    def test_release_needs_conditions_and_second_approver(self):
        txn = self.open()
        self.split(txn)
        self.assertEqual(self.fund(txn).status_code, 200)
        rel = f"/escrow/transactions/{txn['id']}/release-request/"
        self.assertEqual(self.cust_call(self.gal_t, "POST", rel, {}).json()["error"]["code"], "conditions_open")
        self.assertEqual(self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/conditions/delivered/confirm/").status_code, 403)  # seller can't self-confirm
        self.assertEqual(self.cust_call(self.buyer_t, "POST", f"/escrow/transactions/{txn['id']}/conditions/delivered/confirm/").status_code, 200)
        a = self.cust_call(self.gal_t, "POST", rel, dict(reason="Delivered"))
        self.assertEqual(a.status_code, 201, a.content)
        aid = a.json()["id"]
        self.assertEqual(self.cust_call(self.gal_t, "POST", f"/escrow/actions/{aid}/decision/", dict(decision="approve")).json()["error"]["code"], "maker_checker")
        self.assertEqual(self.cust_call(self.gal_t, "POST", rel, {}).json()["error"]["code"], "action_in_flight")
        # an outsider can't see it
        out_t, _ = self.session("out", "Outsider")
        self.assertEqual(self.cust_call(out_t, "POST", f"/escrow/actions/{aid}/decision/", dict(decision="approve")).status_code, 403)
        ok = self.cust_call(self.buyer_t, "POST", f"/escrow/actions/{aid}/decision/", dict(decision="approve"))
        self.assertEqual(ok.status_code, 200, ok.content)
        pays = Payment.objects.filter(action__public_id=aid)
        self.assertEqual(sorted(str(p.amount) for p in pays), ["14000.00", "2000.00", "4000.00"])
        self.assertTrue(all(p.simulated and p.status == "submitted" and p.bank_ref.startswith("SBX-PAY-") for p in pays))
        # bank settles each; only then is the sale released
        for i, p in enumerate(pays):
            self.assertEqual(EscrowTransaction.objects.get(reference=txn["reference"]).status, "release_pending")
            r = self.call(self.bank, "POST", "/webhooks/nmb/", dict(id=f"s{i}", type="payment.settled", data=dict(reference=p.reference, amount=str(p.amount), currency="USD", bank_ref=p.bank_ref)))
            self.assertEqual(r.status_code, 200, r.content)
        st = self.call(self.bank, "GET", f"/escrow/transactions/{txn['id']}/status/").json()
        self.assertEqual(st["status"], "released")
        self.assertEqual(st["actions"][0]["status"], "executed")
        self.assertEqual(ReconciliationEntry.objects.filter(state="matched").count(), 4)  # funds + 3 payments

    def test_reject_leaves_funds_untouched_and_refund_path(self):
        txn = self.open()
        self.split(txn)
        self.fund(txn)
        r = self.cust_call(self.buyer_t, "POST", f"/escrow/transactions/{txn['id']}/refund-request/", dict(reason="Not as described"))
        self.assertEqual(r.status_code, 422)  # needs refund beneficiary
        r = self.cust_call(self.buyer_t, "POST", f"/escrow/transactions/{txn['id']}/refund-request/", dict(reason="Not as described", refund_beneficiary_ref="buyer-refund-1"))
        aid = r.json()["id"]
        no = self.cust_call(self.gal_t, "POST", f"/escrow/actions/{aid}/decision/", dict(decision="reject"))
        self.assertEqual(no.json()["status"], "rejected")
        self.assertEqual(Payment.objects.count(), 0)
        r = self.cust_call(self.buyer_t, "POST", f"/escrow/transactions/{txn['id']}/refund-request/", dict(reason="Again", refund_beneficiary_ref="buyer-refund-1"))
        aid = r.json()["id"]
        self.cust_call(self.gal_t, "POST", f"/escrow/actions/{aid}/decision/", dict(decision="approve"))
        p = Payment.objects.get()
        self.assertEqual((str(p.amount), p.beneficiary_ref), ("20000.00", "buyer-refund-1"))
        self.call(self.bank, "POST", "/webhooks/nmb/", dict(id="r1", type="payment.settled", data=dict(reference=p.reference, amount="20000.00", currency="USD")))
        self.assertEqual(EscrowTransaction.objects.get(reference=txn["reference"]).status, "refunded")

    def test_webhook_duplicate_is_acknowledged_once_and_rejected_can_retry(self):
        txn = self.open()
        self.split(txn)
        ev = dict(id="dup-1", type="escrow.funds_cleared", data=dict(reference=txn["reference"], amount="20000.00", currency="USD"))
        self.assertEqual(self.call(self.bank, "POST", "/webhooks/nmb/", ev).json()["result"], "applied")
        self.assertEqual(self.call(self.bank, "POST", "/webhooks/nmb/", ev).json()["result"], "duplicate")
        self.assertEqual(StatusEvent.objects.filter(kind="escrow", to_status="funds_cleared").count(), 1)
        # an event that arrived too early is rejected, then accepted on retry
        t2 = self.open()
        e2 = dict(id="early-1", type="escrow.funds_cleared", data=dict(reference=t2["reference"], amount="20000.00", currency="USD"))
        self.assertEqual(self.call(self.bank, "POST", "/webhooks/nmb/", e2).status_code, 422)
        self.split(t2)
        self.assertEqual(self.call(self.bank, "POST", "/webhooks/nmb/", e2).json()["result"], "applied")

    def test_events_from_other_bank_cannot_touch_my_transactions(self):
        txn = self.open()
        self.split(txn)
        r = self.call(self.other, "POST", "/webhooks/nmb/", dict(id="x1", type="escrow.funds_cleared", data=dict(reference=txn["reference"], amount="20000.00", currency="USD")))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(EscrowTransaction.objects.get(reference=txn["reference"]).status, "awaiting_funds")

    def test_unknown_payment_reference_lands_in_reconciliation(self):
        r = self.call(self.bank, "POST", "/webhooks/nmb/", dict(id="u1", type="payment.settled", data=dict(reference="CM-PM-NOPE", amount="5.00", currency="USD", bank_ref="Z")))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(ReconciliationEntry.objects.get(platform_ref="CM-PM-NOPE").state, "unknown_reference")

    def test_non_party_cannot_read_transaction(self):
        txn = self.open()
        out_t, _ = self.session("out", "Outsider")
        self.assertEqual(self.cust_call(out_t, "GET", f"/escrow/transactions/{txn['id']}/status/", idem=False).status_code, 404)
        self.assertEqual(self.call(self.other, "GET", f"/escrow/transactions/{txn['id']}/status/").status_code, 404)

    def test_live_mode_off_means_money_messages_go_to_sandbox_even_if_nmb_configured(self):
        with override_settings(OPENBANK_ADAPTER="openbank.adapters.nmb.NmbAdapter"):
            txn = self.open()
            self.split(txn)
            self.assertEqual(EscrowTransaction.objects.get(reference=txn["reference"]).status, "awaiting_funds")

    def test_unconfigured_nmb_adapter_fails_closed_not_silent(self):
        with override_settings(OPENBANK_ADAPTER="openbank.adapters.nmb.NmbAdapter", OPENBANK_LIVE=True):
            txn = self.open()
            self.split(txn)
            self.assertEqual(EscrowTransaction.objects.get(reference=txn["reference"]).status, "allocated")
            self.assertEqual(OutboxMessage.objects.get(kind="escrow_instruction").status, "dead")

    def test_retryable_failure_then_success(self):
        from .adapters.base import RetryableError
        from .adapters.sandbox import SandboxAdapter
        calls = []

        class Flaky(SandboxAdapter):
            def deliver(self, kind, payload, dedupe):
                calls.append(dedupe)
                if len(calls) == 1:
                    raise RetryableError("timeout")
                return super().deliver(kind, payload, dedupe)
        from unittest import mock
        with mock.patch("openbank.outbox.get_adapter", lambda k: Flaky()):
            txn = self.open()
            self.split(txn)
            m = OutboxMessage.objects.get(kind="escrow_instruction")
            self.assertEqual((m.status, m.attempts), ("pending", 1))
            OutboxMessage.objects.update(next_attempt_at=m.created_at)
            outbox.deliver_due()
            m.refresh_from_db()
            self.assertEqual(m.status, "sent")
            self.assertEqual(len(set(calls)), 1)  # the same dedupe key both times
            outbox.deliver(m.pk)  # a sent message is never sent again
            self.assertEqual(len(calls), 2)


    # ---- delivery and the platform's cut ---------------------------------------------------------------------------------

    def open_with_delivery(self, price="20000.00", cost="450.00", ins="120.00", ref="carrier-1"):
        d = dict(carrier="Fine Art Couriers", service="crated", cost=cost, insurance_cost=ins)
        if ref:
            d["beneficiary_ref"] = ref
        r = self.cust_call(self.gal_t, "POST", "/escrow/transactions/", dict(price=price, currency="USD", delivery=d, parties=[
            dict(customer_id=self.buyer, role="buyer", side="buyer"), dict(customer_id=self.gal, role="gallery", side="seller"),
            dict(customer_id=self.artist, role="artist", side="beneficiary"), dict(customer_id=self.adv, role="advisor", side="beneficiary")]))
        return r

    @override_settings(OPENBANK_PLATFORM_FEE_PERCENT="10")
    def test_breakdown_buyer_pays_on_top_and_cut_is_on_price_only(self):
        b = services.breakdown(Decimal("20000.00"), Decimal("450.00"), Decimal("120.00"))
        self.assertEqual((b["platform_fee"], b["seller_side_total"], b["carrier_total"], b["buyer_total"]), ("2000.00", "18000.00", "570.00", "20570.00"))
        q = self.cust_call(self.gal_t, "GET", "/escrow/quote/?price=20000.00&delivery_cost=450.00&insurance_cost=120.00", idem=False)
        self.assertEqual(q.status_code, 200, q.content)
        self.assertEqual(q.json(), b)
        # an awkward price never loses a cent: the three groups always add up to what the buyer pays
        for price in ("100.01", "0.05", "19999.99", "333.33"):
            x = services.breakdown(Decimal(price), Decimal("12.34"), Decimal("0.99"))
            self.assertEqual(Decimal(x["seller_side_total"]) + Decimal(x["platform_fee"]) + Decimal(x["carrier_total"]), Decimal(x["buyer_total"]))

    @override_settings(OPENBANK_PLATFORM_FEE_PERCENT="10")
    def test_full_sale_with_delivery_and_cut(self):
        r = self.open_with_delivery()
        self.assertEqual(r.status_code, 201, r.content)
        txn = r.json()
        self.assertEqual(txn["breakdown"]["buyer_total"], "20570.00")
        self.assertEqual([c["key"] for c in txn["conditions"]], ["delivered"])  # delivery is always a release condition
        # the seller side shares price minus the cut: 18,000 at 70/20/10
        self.assertEqual(self.split(txn, (70, 20, 10)).status_code, 201)
        amounts = sorted(str(a.amount) for a in EscrowTransaction.objects.get(reference=txn["reference"]).allocations.all())
        self.assertEqual(amounts, ["12600.00", "1800.00", "3600.00"])
        # splitting the full price instead is refused
        # the bank must clear the buyer's TOTAL, not just the price
        self.assertEqual(self.fund(txn, "20000.00").status_code, 422)
        self.assertEqual(self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/dispatch/", dict(tracking_ref="TRK-1")).json()["error"]["code"], "funds_not_cleared")
        self.assertEqual(self.fund(txn, "20570.00").status_code, 200)
        # buyer cannot confirm receipt before the seller dispatches; only the seller dispatches
        conf = f"/escrow/transactions/{txn['id']}/conditions/delivered/confirm/"
        self.assertEqual(self.cust_call(self.buyer_t, "POST", conf).json()["error"]["code"], "not_dispatched")
        self.assertEqual(self.cust_call(self.buyer_t, "POST", f"/escrow/transactions/{txn['id']}/dispatch/", dict(tracking_ref="TRK-1")).status_code, 403)
        d = self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/dispatch/", dict(tracking_ref="TRK-1"))
        self.assertEqual(d.status_code, 200, d.content)
        self.assertEqual((d.json()["delivery"]["status"], d.json()["delivery"]["tracking_ref"]), ("dispatched", "TRK-1"))
        self.assertEqual(self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/dispatch/", dict(tracking_ref="TRK-2")).json()["error"]["code"], "wrong_state")
        self.assertEqual(self.cust_call(self.buyer_t, "POST", conf).status_code, 200)
        self.assertEqual(self.cust_call(self.buyer_t, "GET", f"/escrow/transactions/{txn['id']}/status/", idem=False).json()["delivery"]["status"], "delivered")
        a = self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/release-request/", dict(reason="Delivered")).json()
        self.assertEqual(self.cust_call(self.buyer_t, "POST", f"/escrow/actions/{a['id']}/decision/", dict(decision="approve")).status_code, 200)
        pays = list(Payment.objects.filter(action__public_id=a["id"]))
        by_purpose = {}
        for p in pays:
            by_purpose.setdefault(p.purpose, []).append((str(p.amount), p.beneficiary_ref))
        self.assertEqual(sorted(x[0] for x in by_purpose["proceeds"]), ["12600.00", "1800.00", "3600.00"])
        self.assertEqual(by_purpose["platform_fee"], [("2000.00", "CM-PLATFORM-FEE")])
        self.assertEqual(by_purpose["delivery"], [("570.00", "carrier-1")])
        self.assertEqual(sum(p.amount for p in pays), Decimal("20570.00"))   # everything the buyer paid is accounted for, to the cent
        for i, p in enumerate(pays):
            self.call(self.bank, "POST", "/webhooks/nmb/", dict(id=f"x{i}", type="payment.settled", data=dict(reference=p.reference, amount=str(p.amount), currency="USD", bank_ref=p.bank_ref)))
        self.assertEqual(EscrowTransaction.objects.get(reference=txn["reference"]).status, "released")

    @override_settings(OPENBANK_PLATFORM_FEE_PERCENT="10")
    def test_allocations_must_total_the_seller_share_not_the_price(self):
        txn = self.open_with_delivery().json()
        rows = [dict(customer_id=self.gal, amount="20000.00", beneficiary_ref="ben-1", basis=self.basis(1))]
        e = self.cust_call(self.gal_t, "POST", f"/escrow/transactions/{txn['id']}/allocations/", dict(allocations=rows)).json()["error"]
        self.assertEqual(e["code"], "allocation_total")
        self.assertEqual(e["details"]["expected"], "18000.00")

    @override_settings(OPENBANK_PLATFORM_FEE_PERCENT="10")
    def test_refund_returns_everything_the_buyer_paid(self):
        txn = self.open_with_delivery().json()
        self.split(txn)
        self.fund(txn, "20570.00")
        a = self.cust_call(self.buyer_t, "POST", f"/escrow/transactions/{txn['id']}/refund-request/", dict(reason="Withdrawn", refund_beneficiary_ref="buyer-refund-1")).json()
        self.cust_call(self.gal_t, "POST", f"/escrow/actions/{a['id']}/decision/", dict(decision="approve"))
        p = Payment.objects.get(action__public_id=a["id"])
        self.assertEqual((p.purpose, str(p.amount)), ("refund", "20570.00"))

    def test_delivery_with_a_cost_needs_a_carrier_reference_and_zero_cost_does_not(self):
        r = self.open_with_delivery(ref=None)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.open_with_delivery(cost="0.00", ins="0.00", ref=None).status_code, 201)

    def test_no_cut_and_no_delivery_behaves_as_before(self):
        txn = self.open()
        self.assertEqual(txn["breakdown"]["buyer_total"], "20000.00")
        self.assertEqual((txn["breakdown"]["platform_fee"], txn["delivery"]), ("0.00", None))

    @override_settings(OPENBANK_PLATFORM_FEE_PERCENT="not-a-number")
    def test_bad_fee_setting_fails_closed(self):
        self.assertEqual(self.cust_call(self.gal_t, "GET", "/escrow/quote/?price=100.00", idem=False).status_code, 503)


    # ---- delivery rate lookup (India and Canada) -------------------------------------------------------------------------

    RATE_Q = "origin_country=IN&origin_postal=400001&destination_country=CA&destination_postal=M5V%202T6&weight_kg=8&length_cm=80&width_cm=60&height_cm=15&declared_value=20000&currency=USD"

    def test_rates_estimate_for_india_to_canada(self):
        r = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{self.RATE_Q}", idem=False)
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual([o["service"] for o in j["options"]], ["standard", "express"])
        std = j["options"][0]
        # 80x60x15 cm is 14.4 kg volumetric, so charged at 14.5 kg: 60 + 14 x 14.5 = 263 USD
        self.assertEqual((std["price"], std["currency"], std["kind"]), ("263.00", "USD", "estimate"))
        self.assertEqual(std["insurance_cost"], "200.00")          # 1% of the declared 20,000
        self.assertEqual(std["total"], "463.00")
        self.assertTrue(std["quote_ref"].startswith("est-"))
        self.assertIn("not carrier prices", j["disclaimer"])
        self.assertEqual(j["providers"][0]["ok"], True)

    def test_rates_in_local_currencies_and_canada_domestic(self):
        q = self.RATE_Q.replace("origin_country=IN&origin_postal=400001", "origin_country=CA&origin_postal=K1A0B1").replace("currency=USD", "currency=CAD")
        j = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{q}", idem=False).json()
        # CA to CA 20 + 4 x 14.5 = 78 USD, x 1.37
        self.assertEqual(j["options"][0]["price"], "106.86")
        q = self.RATE_Q.replace("destination_country=CA&destination_postal=M5V%202T6", "destination_country=IN&destination_postal=110001").replace("currency=USD", "currency=INR")
        j = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{q}", idem=False).json()
        self.assertEqual(j["options"][0]["currency"], "INR")       # India to India: 12 + 2.5 x 14.5 = 48.25 USD, x 84
        self.assertEqual(j["options"][0]["price"], "4053.00")

    def test_rates_validate_countries_postcodes_and_sizes(self):
        bad = self.RATE_Q.replace("origin_country=IN", "origin_country=US")
        self.assertEqual(self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{bad}", idem=False).status_code, 422)
        bad = self.RATE_Q.replace("400001", "ABC")
        e = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{bad}", idem=False)
        self.assertEqual(e.status_code, 422)
        self.assertIn("origin_postal", json.dumps(e.json()))
        bad = self.RATE_Q.replace("M5V%202T6", "12345")
        self.assertEqual(self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{bad}", idem=False).status_code, 422)
        # a crated work is too big for parcel services: no API rate, a clear note
        big = self.RATE_Q.replace("length_cm=80", "length_cm=200")
        j = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{big}", idem=False).json()
        self.assertEqual((j["options"], j["needs_specialist_quote"]), ([], True))
        self.assertIn("specialist", j["note"])
        heavy = self.RATE_Q.replace("weight_kg=8", "weight_kg=90")
        self.assertTrue(self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{heavy}", idem=False).json()["needs_specialist_quote"])

    def test_unknown_currency_is_reported_not_guessed(self):
        j = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{self.RATE_Q.replace('currency=USD', 'currency=ZWG')}", idem=False).json()
        self.assertEqual(j["options"], [])
        self.assertFalse(j["providers"][0]["ok"])
        self.assertIn("exchange rate", j["providers"][0]["message"])

    @override_settings(OPENBANK_RATE_PROVIDERS=["estimate", "dhl_express", "canada_post"])
    def test_live_carrier_slots_fail_closed_and_do_not_hide_the_estimate(self):
        j = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{self.RATE_Q}", idem=False).json()
        by = {p["provider"]: p for p in j["providers"]}
        self.assertTrue(by["estimate"]["ok"])
        self.assertFalse(by["dhl_express"]["ok"])
        self.assertIn("OPENBANK_DHL_EXPRESS_ACCOUNT", by["dhl_express"]["message"])
        self.assertEqual({o["provider"] for o in j["options"]}, {"estimate"})

    @override_settings(OPENBANK_RATE_PROVIDERS=["dhl_express"], OPENBANK_DHL_EXPRESS_API_KEY="k", OPENBANK_DHL_EXPRESS_API_SECRET="s", OPENBANK_DHL_EXPRESS_ACCOUNT="a")
    def test_live_slot_with_keys_still_refuses_until_its_adapter_is_written(self):
        j = self.cust_call(self.gal_t, "GET", f"/escrow/rates/?{self.RATE_Q}", idem=False).json()
        self.assertEqual(j["options"], [])
        self.assertIn("has not been written", j["providers"][0]["message"])

    def test_rates_need_a_customer_session_with_escrow_entitlement(self):
        self.assertEqual(self.client.get(f"{BASE}/escrow/rates/?{self.RATE_Q}").status_code, 401)
        nope, _ = self.session("noescrow", "No Escrow", ents=("art_register",))
        self.assertEqual(self.cust_call(nope, "GET", f"/escrow/rates/?{self.RATE_Q}", idem=False).status_code, 403)

    def test_sale_records_where_the_delivery_cost_came_from(self):
        d = dict(carrier="Fine Art Couriers", service="standard", cost="263.00", insurance_cost="200.00", beneficiary_ref="carrier-1", rate_source="estimate", rate_ref="est-abc123")
        body = dict(price="20000.00", currency="USD", delivery=d, parties=[dict(customer_id=self.buyer, role="buyer", side="buyer"), dict(customer_id=self.gal, role="gallery", side="seller")])
        r = self.cust_call(self.gal_t, "POST", "/escrow/transactions/", body)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()["delivery"]["rate_source"], r.json()["delivery"]["rate_ref"]), ("estimate", "est-abc123"))
        d.pop("rate_ref")
        self.assertEqual(self.cust_call(self.gal_t, "POST", "/escrow/transactions/", {**body, "delivery": d}).status_code, 422)  # a looked-up cost must name its lookup
        d.update(rate_source="manual")
        r = self.cust_call(self.gal_t, "POST", "/escrow/transactions/", {**body, "delivery": d})
        self.assertEqual(r.json()["delivery"]["rate_source"], "manual")


    def test_specialist_quote_for_works_too_big_for_parcels(self):
        sha = "a" * 64
        d = dict(carrier="Crate and Co Fine Art", service="Crated, white glove", cost="1850.00", insurance_cost="400.00", beneficiary_ref="carrier-9",
                 rate_source="specialist_quote", rate_ref="Q-2026-0117", quote_doc_sha256=sha, quote_doc_name="quote-0117.pdf", quote_valid_until="2099-01-31")
        body = dict(price="20000.00", currency="USD", delivery=d, parties=[dict(customer_id=self.buyer, role="buyer", side="buyer"), dict(customer_id=self.gal, role="gallery", side="seller")])
        r = self.cust_call(self.gal_t, "POST", "/escrow/transactions/", body)
        self.assertEqual(r.status_code, 201, r.content)
        j = r.json()
        self.assertEqual((j["delivery"]["rate_source"], j["delivery"]["rate_ref"], j["delivery"]["quote_doc_sha256"], j["delivery"]["quote_valid_until"]),
                         ("specialist_quote", "Q-2026-0117", sha, "2099-01-31"))
        self.assertEqual(j["breakdown"]["buyer_total"], "22250.00")
        instr = services.instruction_payload(EscrowTransaction.objects.get(reference=j["reference"]))   # what the bank is sent once the split is recorded
        self.assertEqual((instr["delivery"]["rate_source"], instr["delivery"]["quote_number"], instr["delivery"]["quote_doc_sha256"]), ("specialist_quote", "Q-2026-0117", sha))
        # the quote must be attached, numbered and still valid
        for bad in (dict(quote_doc_sha256=None), dict(rate_ref=""), dict(quote_valid_until=None), dict(quote_valid_until="2020-01-01"), dict(quote_doc_sha256="XYZ")):
            dd = {k: v for k, v in {**d, **bad}.items() if v is not None}
            self.assertEqual(self.cust_call(self.gal_t, "POST", "/escrow/transactions/", {**body, "delivery": dd}).status_code, 422, bad)
        # a quote document does not belong with any other source
        dd = {**d, "rate_source": "manual"}
        self.assertEqual(self.cust_call(self.gal_t, "POST", "/escrow/transactions/", {**body, "delivery": dd}).status_code, 422)


class AuditAndContract(Base):
    def test_audit_chain_detects_tampering(self):
        tok, _ = self.session("c1", "Cust")
        self.art(tok)
        ok, n = audit.verify_chain()
        self.assertTrue(ok)
        self.assertGreater(n, 3)
        with self.assertRaises(ImmutableError):
            ev = AuditEvent.objects.first()
            ev.actor = "someone else"
            ev.save()
        AuditEvent.objects.filter(seq=2).update(action="edited")   # bypassing the model, as a database admin could
        self.assertEqual(audit.verify_chain(), (False, 2))

    def test_status_events_append_only(self):
        tok, _ = self.session("c1", "Cust")
        aid = self.art(tok)
        self.cust_call(tok, "POST", "/finance/applications/", dict(art_id=aid, requested_amount="5", currency="USD"))
        e = StatusEvent.objects.first()
        with self.assertRaises(ImmutableError):
            e.delete()

    def test_no_secrets_in_audit(self):
        tok, _ = self.session("c1", "Cust")
        blob = json.dumps(list(AuditEvent.objects.values_list("detail", flat=True)))
        self.assertNotIn("cmb_", blob)

    def test_openapi_matches_urls(self):
        import re
        spec = build()
        documented = {re.sub(r"\{[^}]+\}", "X", p) for p in spec["paths"]}
        actual = set()
        for pat in get_resolver("openbank.urls").url_patterns:
            actual.add(re.sub(r"<[^>]+>", "X", str(pat.pattern)).rstrip("/") + "/" if not str(pat.pattern).endswith(".json") else "/" + str(pat.pattern))
        documented = {d if d.endswith(".json") else d.rstrip("/") + "/" for d in documented}
        actual = {a.lstrip("/") for a in actual}
        documented = {d.lstrip("/") for d in documented}
        self.assertEqual(documented, actual)

    def test_openapi_served_publicly_and_mutating_ops_require_idempotency(self):
        r = self.client.get(f"{BASE}/openapi.json")
        self.assertEqual(r.status_code, 200)
        spec = r.json()
        for path, ops in spec["paths"].items():
            if path.startswith(("/webhooks", "/openapi", "/sandbox")):
                continue
            if "post" in ops:
                self.assertTrue(any(p.get("$ref", "").endswith("IdempotencyKey") for p in ops["post"].get("parameters", [])), path)


class DemoMode(Base):
    P = f"{BASE}/sandbox/demo-session/"

    def demo(self, persona="gallery"):
        r = self.client.post(self.P, data=json.dumps({"persona": persona}), content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def act(self, tok, **body):
        return self.cust_call(tok, "POST", "/sandbox/demo-bank/", body, idem=False)

    def test_off_by_default_and_never_when_live(self):
        self.assertEqual(self.client.post(self.P, data="{}", content_type="application/json").status_code, 404)
        with override_settings(OPENBANK_SANDBOX_DEMO=True, OPENBANK_LIVE=True):
            self.assertEqual(self.client.post(self.P, data="{}", content_type="application/json").status_code, 404)

    @override_settings(OPENBANK_SANDBOX_DEMO=True)
    def test_whole_journey_with_the_demo_bank(self):
        g = self.demo("gallery")
        self.assertEqual({p["persona"] for p in g["people"]}, {"gallery", "buyer", "artist"})
        gt = g["access_token"]
        me = self.cust_call(gt, "GET", "/customers/me/", idem=False)
        self.assertTrue(me.json().get("sandbox_demo"), me.content)
        aid = self.cust_call(gt, "POST", "/artworks/", dict(title="Demo piece", artist_name="A")).json()["id"]
        self.assertEqual(self.act(gt, action="verify", id=aid).status_code, 409)   # not requested yet
        self.cust_call(gt, "POST", f"/artworks/{aid}/verification/", {})
        self.assertEqual(self.act(gt, action="verify", id=aid).status_code, 200)
        self.assertEqual(self.act(gt, action="value", id=aid).status_code, 200)
        app = self.cust_call(gt, "POST", "/finance/applications/", dict(art_id=aid, requested_amount="5000", currency="USD")).json()
        self.assertEqual(self.act(gt, action="application", id=app["id"], status="approved").status_code, 200)
        self.assertEqual(self.cust_call(gt, "GET", f"/finance/applications/{app['id']}/", idem=False).json()["status"], "approved")
        # escrow
        ppl = {p["persona"]: p["id"] for p in g["people"]}
        txn = self.cust_call(gt, "POST", "/escrow/transactions/", dict(price="1000.00", currency="USD", parties=[
            dict(customer_id=ppl["gallery"], role="gallery", side="seller"), dict(customer_id=ppl["buyer"], role="buyer", side="buyer")])).json()
        rows = [dict(customer_id=ppl["gallery"], percent=100, beneficiary_ref="demo-payee-1", basis=dict(type="invoice", reference="INV-1", sha256="e" * 64))]
        self.cust_call(gt, "POST", f"/escrow/transactions/{txn['id']}/allocations/", dict(allocations=rows))
        self.assertEqual(self.act(gt, action="funds", id=txn["id"]).status_code, 200)
        a = self.cust_call(gt, "POST", f"/escrow/transactions/{txn['id']}/release-request/", {}).json()
        bt = self.demo("buyer")["access_token"]
        self.assertEqual(self.cust_call(bt, "POST", f"/escrow/actions/{a['id']}/decision/", dict(decision="approve")).status_code, 200)
        self.assertEqual(self.act(bt, action="settle", id=txn["id"]).status_code, 200)
        self.assertEqual(self.cust_call(bt, "GET", f"/escrow/transactions/{txn['id']}/status/", idem=False).json()["status"], "released")

    @override_settings(OPENBANK_SANDBOX_DEMO=True)
    def test_real_customers_cannot_use_the_demo_bank_and_demo_client_cannot_sign(self):
        tok, _ = self.session("real", "Real customer")
        aid = self.cust_call(tok, "POST", "/artworks/", dict(title="x", artist_name="y")).json()["id"]
        self.assertEqual(self.act(tok, action="verify", id=aid).status_code, 404)
        self.demo()
        from .models import ApiClient as AC
        self.assertEqual(AC.objects.get(name="demo-bank").scopes, [])


    @override_settings(OPENBANK_SANDBOX_DEMO=True)
    def test_sandbox_client_self_registration_then_signed_call(self):
        priv, pub = signing.new_keypair()
        bad = self.client.post(f"{BASE}/sandbox/register-client/", data=json.dumps({"public_key": "nope"}), content_type="application/json")
        self.assertEqual(bad.status_code, 422)
        r = self.client.post(f"{BASE}/sandbox/register-client/", data=json.dumps({"public_key": pub}), content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        c = ApiClient.objects.get(key_id=r.json()["key_id"])
        self.keys[c.name] = priv
        self.assertEqual(self.call(c, "GET", "/bank/reconciliation/").status_code, 200)

    def test_self_registration_is_off_by_default(self):
        priv, pub = signing.new_keypair()
        self.assertEqual(self.client.post(f"{BASE}/sandbox/register-client/", data=json.dumps({"public_key": pub}), content_type="application/json").status_code, 404)


class Cors(Base):
    def test_browser_preflight_allows_our_headers(self):
        from django.conf import settings
        if "corsheaders" not in settings.INSTALLED_APPS:
            self.skipTest("django-cors-headers not installed")
        origin = (list(getattr(settings, "CORS_ALLOWED_ORIGINS", [])) or ["http://localhost:5173"])[0]
        r = self.client.options(f"{BASE}/auth/bank-session/", HTTP_ORIGIN=origin, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
                                HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,idempotency-key,x-cm-key-id,x-cm-timestamp,x-cm-nonce,x-cm-signature")
        self.assertEqual(r.status_code, 200)
        allowed = r["Access-Control-Allow-Headers"].lower()
        for h in ("idempotency-key", "x-cm-key-id", "x-cm-signature", "x-cm-nonce", "x-cm-timestamp"):
            self.assertIn(h, allowed)
