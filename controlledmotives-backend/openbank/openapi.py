"""
Hand-built OpenAPI 3.0 contract (no extra packages). openbank/tests.py checks it against urls.py, so a new endpoint
cannot ship undocumented and a documented one cannot be missing.
"""
from .models import SCOPES

ERR = {"description": "Error", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}}
IDEM = {"$ref": "#/components/parameters/IdempotencyKey"}
ID = lambda n: {"name": n, "in": "path", "required": True, "schema": {"type": "string", "format": "uuid"}}


def op(summary, who, scope=None, body=None, idem=False, ok="200", params=None, tag="general"):
    o = {"summary": summary, "tags": [tag], "description": who + (f" Scope: `{scope}`." if scope else ""),
         "responses": {ok: {"description": "Success", "content": {"application/json": {"schema": {"type": "object"}}}},
                       "401": ERR, "403": ERR, "404": ERR, "409": ERR, "422": ERR, "429": ERR}}
    if body:
        o["requestBody"] = {"required": True, "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{body}"}}}}
    ps = list(params or []) + ([IDEM] if idem else [])
    if ps:
        o["parameters"] = ps
    o["security"] = [{"ClientSignature": []}] if who.startswith("Signed") else [{"CustomerSession": []}] if who.startswith("Customer") else \
        [{"ClientSignature": []}, {"CustomerSession": []}]
    return o


def build():
    P = {
        "/auth/bank-session/": {"post": op("Exchange a bank-authorised assertion for a short customer session", "Signed bank server call.", "identity:session", "BankSession", True, "201", tag="identity")},
        "/customers/me/": {"get": op("The signed-in customer", "Customer session.", tag="identity")},
        "/customers/eligibility/": {"get": op("What the bank has enabled for this customer", "Customer session. Flags are the bank's decision.", tag="identity")},
        "/artworks/": {"get": op("List my artworks", "Customer session with `art_register`.", tag="art"), "post": op("Register an artwork", "Customer session with `art_register`.", None, "Artwork", True, "201", tag="art")},
        "/artworks/{id}/": {"get": op("Read an artwork", "Owner, or a bank server call with `finance:read`.", params=[ID("id")], tag="art")},
        "/artworks/{id}/verification/": {"post": op("Request verification", "Customer session with `art_register`.", None, "VerificationRequest", True, "201", [ID("id")], "art")},
        "/verifications/{id}/outcome/": {"post": op("Record a verification outcome (addition)", "Signed specialist or bank server call.", "verification:record", "VerificationOutcome", True, "200", [ID("id")], "art")},
        "/valuations/": {"post": op("Request a valuation (customer) or attach a report (specialist)", "Customer session, or signed call with `valuation:write`.", None, "Valuation", True, "201", tag="art")},
        "/finance/applications/": {"get": op("List my applications", "Customer session with `finance_apply`.", tag="finance"), "post": op("Submit a financing application to the bank", "Customer session with `finance_apply`. The bank decides.", None, "Application", True, "201", tag="finance")},
        "/finance/applications/{id}/": {"get": op("Application status", "Owner, or bank server call with `finance:read`.", params=[ID("id")], tag="finance")},
        "/escrow/transactions/": {"get": op("List transactions I am a party to", "Customer session with `escrow_party`.", tag="escrow"), "post": op("Open an escrow-supported sale", "Customer session with `escrow_party`.", None, "EscrowTransaction", True, "201", tag="escrow")},
        "/escrow/quote/": {"get": op("Preview the money picture of a sale", "Customer session with `escrow_party`. Changes nothing. Artwork price, delivery, insurance, the platform's cut (of the artwork price only), the buyer's total and what each group receives.", None, None, False, "200",
                                     [{"name": n, "in": "query", "required": n == "price", "schema": {"type": "string"}, "description": "Decimal with 2 places"} for n in ("price", "delivery_cost", "insurance_cost")], "escrow")},
        "/escrow/rates/": {"get": op("Look up delivery rates (India and Canada)", "Customer session with `escrow_party`. A lookup only: nothing is booked. Parcel services; crated or white-glove fine-art freight is not quoted, so oversize works return `needs_specialist_quote`. Options of kind `estimate` are not carrier prices.", None, None, False, "200",
                                     [{"name": n, "in": "query", "required": n not in ("declared_value",), "schema": {"type": "string"}} for n in ("origin_country", "origin_postal", "destination_country", "destination_postal", "weight_kg", "length_cm", "width_cm", "height_cm", "declared_value", "currency")], "escrow")},
        "/escrow/tax/": {"get": op("Estimate the taxes a sale will meet", "Customer session with `escrow_party`. Changes nothing. By route (India to India, India to Canada, Canada to Canada, Canada to India) and by state or province: GST, customs duty, GST/HST/PST/QST, withholding, what a registered buyer or seller recovers, and ways to lower the cost. A planning estimate; every line says how sure it is. Add `compare=true` for every state or province, cheapest first.", None, None, False, "200",
                                  [{"name": n, "in": "query", "required": n in ("price", "origin_country", "origin_region", "destination_country", "destination_region"), "schema": {"type": "string"}} for n in ("price", "origin_country", "origin_region", "destination_country", "destination_region", "category", "price_includes_tax", "seller_registered", "buyer_registered", "advisor_percent", "advisor_paid_by", "delivery_cost", "insurance_cost", "compare")], "escrow")},
        "/escrow/tax/regions/": {"get": op("States, union territories and provinces the tax estimate knows", "Customer session with `escrow_party`.", None, None, False, "200", tag="escrow")},
        "/escrow/transactions/{id}/dispatch/": {"post": op("Seller marks the artwork as dispatched", "Seller-side customer. Only after the bank confirms cleared funds. The buyer then confirms receipt (the `delivered` condition).", None, "Dispatch", True, "200", [ID("id")], "escrow")},
        "/escrow/transactions/{id}/allocations/": {"post": op("Record the proceeds split", "Seller-side customer. Percentages must total 100 or amounts the price, in exact cents.", None, "Allocations", True, "201", [ID("id")], "escrow")},
        "/escrow/transactions/{id}/release-request/": {"post": op("Request release", "Party. Needs cleared funds and every condition confirmed. A second person must approve.", None, "ActionRequest", True, "201", [ID("id")], "escrow")},
        "/escrow/transactions/{id}/refund-request/": {"post": op("Request refund", "Party. Needs cleared funds. A second person must approve.", None, "ActionRequest", True, "201", [ID("id")], "escrow")},
        "/escrow/transactions/{id}/status/": {"get": op("Transaction status and history", "Party, or bank server call with `escrow:read`.", params=[ID("id")], tag="escrow")},
        "/escrow/transactions/{id}/conditions/{key}/confirm/": {"post": op("Buyer confirms a release condition (addition)", "Buyer-side customer.", None, None, True, "200", [ID("id"), {"name": "key", "in": "path", "required": True, "schema": {"type": "string"}}], "escrow")},
        "/escrow/actions/{id}/decision/": {"post": op("Approve or reject a release/refund (maker-checker, addition)", "A different party from the requester.", None, "Decision", True, "200", [ID("id")], "escrow")},
        "/bank/payments/": {"post": op("Dispatch payment instructions for an approved action", "Signed server call. Simulated unless live payments are enabled.", "bank:payments", "BankPayment", True, "201", tag="bank")},
        "/bank/payments/{id}/": {"get": op("Payment status", "Signed server call.", "bank:payments", params=[ID("id")], tag="bank")},
        "/bank/escrow-instructions/": {"post": op("(Re)queue the structured escrow instruction", "Signed server call.", "bank:escrow", "BankEscrow", True, "201", tag="bank")},
        "/bank/reconciliation/": {"get": op("Reconciliation entries", "Signed server call. Optional `state` filter.", "bank:reconcile",
                                            params=[{"name": "state", "in": "query", "schema": {"type": "string"}}], tag="bank")},
        "/webhooks/nmb/": {"post": op("Signed bank events", "Signed bank server call. Repeats of an event id are acknowledged, not re-applied.", "webhooks:send", "Webhook", False, "200", tag="bank")},
        "/sandbox/demo-session/": {"post": {**op("Sandbox demo: sign in as a demo person (404 unless OPENBANK_SANDBOX_DEMO)", "No credentials. Development servers only.", None, None, False, "201", tag="sandbox"), "security": []}},
        "/sandbox/demo-bank/": {"post": op("Sandbox demo: act as the bank for demo records (404 unless OPENBANK_SANDBOX_DEMO)", "Demo customer session. Development servers only.", None, None, False, "200", tag="sandbox")},
        "/sandbox/register-client/": {"post": {**op("Sandbox: register a throwaway client from a browser-made public key (404 unless OPENBANK_SANDBOX_DEMO)", "No credentials. Development servers only.", None, None, False, "201", tag="sandbox"), "security": []}},
        "/openapi.json": {"get": {"summary": "This contract", "tags": ["general"], "security": [], "responses": {"200": {"description": "OpenAPI document"}}}},
    }
    obj = lambda **p: {"type": "object", "properties": p}
    S = lambda t="string", **k: {"type": t, **k}
    ccy = S(pattern="^[A-Z]{3}$")
    money = S(description="Decimal with 2 places, as a string")
    sha = S(pattern="^[0-9a-f]{64}$")
    schemas = {
        "Error": obj(error=obj(code=S(), message=S(), details={})),
        "BankSession": {**obj(subject=S(), display_name=S(), email=S(), roles={"type": "array", "items": S()}, entitlements={"type": "array", "items": S(enum=["art_register", "finance_apply", "escrow_party"])}, kyc_status=S()), "required": ["subject", "display_name"]},
        "Artwork": {**obj(title=S(), artist_name=S(), medium=S(), year=S("integer"), dimensions=S(), edition=S(), location=S(), identity_ref=S(),
                          evidence={"type": "array", "items": obj(kind=S(), filename=S(), sha256=sha, size=S("integer"))}), "required": ["title", "artist_name"]},
        "VerificationRequest": obj(checklist={"type": "array", "items": S()}),
        "VerificationOutcome": {**obj(outcome=S(enum=["confirmed", "not_confirmed", "inconclusive"]), note=S()), "required": ["outcome"]},
        "Valuation": {**obj(art_id=S(format="uuid"), valuer_name=S(), valuer_credentials=S(), valued_on=S(format="date"), currency=ccy, value_low=money,
                            value_high=money, methodology=S(), assumptions=S(), limitations=S(), report_sha256=sha), "required": ["art_id"]},
        "Application": {**obj(art_id=S(format="uuid"), requested_amount=money, currency=ccy, purpose=S(), term_months=S("integer")), "required": ["art_id", "requested_amount", "currency"]},
        "Dispatch": {**obj(tracking_ref=S()), "required": ["tracking_ref"]},
        "EscrowTransaction": {**obj(price=money, currency=ccy, art_id=S(format="uuid"),
                                    delivery=obj(carrier=S(), service=S(), cost=money, insurance_cost=money, beneficiary_ref=S(description="Opaque bank-validated reference for the carrier"),
                                                 rate_source=S(enum=["manual", "estimate", "carrier_quote", "specialist_quote"]), rate_ref=S(description="Reference from /escrow/rates/, or the specialist's quote number. Recorded as stated, not verified"),
                                                 quote_doc_sha256=S(description="specialist_quote only: SHA-256 of the written quote. The document itself is never sent or stored"), quote_doc_name=S(), quote_valid_until=S(format="date")),
                                    parties={"type": "array", "items": obj(customer_id=S(format="uuid"), role=S(), side=S(enum=["buyer", "seller", "beneficiary"]))},
                                    conditions={"type": "array", "items": obj(key=S(), description=S())}), "required": ["price", "currency", "parties"]},
        "Allocations": {**obj(allocations={"type": "array", "items": obj(
            customer_id=S(format="uuid"), percent=S("number"), amount=money, beneficiary_ref=S(description="Opaque bank-validated reference, never an account number"),
            basis=obj(type=S(), reference=S(), sha256=sha))}), "required": ["allocations"]},
        "ActionRequest": obj(reason=S(), refund_beneficiary_ref=S()),
        "Decision": {**obj(decision=S(enum=["approve", "reject"]), note=S()), "required": ["decision"]},
        "BankPayment": {**obj(action_id=S(format="uuid")), "required": ["action_id"]},
        "BankEscrow": {**obj(transaction_id=S(format="uuid")), "required": ["transaction_id"]},
        "Webhook": {**obj(id=S(), type=S(enum=["application.status_changed", "escrow.funds_cleared", "payment.settled", "payment.failed"]), data={"type": "object"}), "required": ["id", "type", "data"]},
    }
    return {
        "openapi": "3.0.3",
        "info": {"title": "Controlled Motives Open API", "version": "1.0.0",
                 "description": "Art-backed financing and escrow-supported sales. The bank decides credit, holds funds and executes payments; "
                                "Controlled Motives supplies verified artwork data and workflow. Payments are simulated until a live arrangement is approved."},
        "servers": [{"url": "/api/v1"}],
        "paths": P,
        "components": {
            "securitySchemes": {
                "ClientSignature": {"type": "apiKey", "in": "header", "name": "X-CM-Signature",
                                    "description": "Ed25519 over `timestamp\\nnonce\\nMETHOD\\npath?query\\nsha256(body)`. Also send X-CM-Key-Id, X-CM-Timestamp (UTC seconds, +/-300s) and X-CM-Nonce (single use)."},
                "CustomerSession": {"type": "http", "scheme": "bearer", "description": "Short-lived token from /auth/bank-session/."}},
            "parameters": {"IdempotencyKey": {"name": "Idempotency-Key", "in": "header", "required": True, "schema": {"type": "string", "minLength": 8, "maxLength": 80},
                                               "description": "Retry with the same key and body to get the first response again (header Idempotent-Replay: true)."}},
            "schemas": schemas},
        "x-scopes": SCOPES,
    }