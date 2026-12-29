# openbank: bank-facing Open API (escrow + art financing)

Base path `/api/v1/`. Contract: `GET /api/v1/openapi.json` (or `python manage.py openbank_openapi`).

## What it is / is not
* The bank decides credit, holds funds and executes payments. This API records workflow, sends the bank structured
  instructions, and records what the bank reports back (signed webhooks). Nothing here approves a loan or moves money.
* Payments are **simulated** (SandboxAdapter) until `OPENBANK_LIVE = True`, which must stay off until the bank and its
  counsel approve a live arrangement. `openbank/adapters/nmb.py` is a stub that refuses to send: NMB's interface
  documentation is needed to complete it.
* No passwords, PINs or OTPs are ever requested or stored. Beneficiaries are opaque references the bank validates.

## Callers
| Caller | Auth |
|---|---|
| Bank / specialist / platform servers | Ed25519-signed requests: `X-CM-Key-Id`, `X-CM-Timestamp` (+/-300 s), `X-CM-Nonce` (single use), `X-CM-Signature` over `timestamp\nnonce\nMETHOD\npath?query\nsha256(body)` |
| Bank customers | `Bearer cmb_...` (15 min) obtained by the bank server via `POST /auth/bank-session/` |

All POSTs need `Idempotency-Key` (same key + same body = same answer, `Idempotent-Replay: true`).
Errors are always `{"error": {"code", "message", "details"}}`.

## Escrow flow
open (parties, conditions) -> seller records split (percent total 100, or amounts = price, exact cents) -> instruction to bank ->
bank webhook `escrow.funds_cleared` (amount/currency must match) -> buyer confirms conditions -> release request ->
**a different party approves** -> payment per allocation -> bank webhooks `payment.settled` -> `released`.
USD 20,000 at 70/20/10 = 14,000 / 4,000 / 2,000.

## Setup
1. `INSTALLED_APPS += ['openbank']`; root urls: `path('api/v1/', include('openbank.urls'))`
2. `python manage.py migrate`
3. Settings (all optional): `OPENBANK_ADAPTER` (default sandbox), `OPENBANK_LIVE` (default False),
   `OPENBANK_REQUIRE_COMPLETE_APPLICATION` (default True)
4. Register callers (we keep only public keys):
   `python manage.py openbank_client nmb --kind bank --scopes identity:session,finance:read,escrow:read,bank:payments,bank:escrow,bank:reconcile,webhooks:send --public-key <b64>`
   Sandbox only: `--generate-sandbox-keypair`.
5. Cron every minute: `python manage.py openbank_deliver`. Daily: `python manage.py openbank_audit_verify`.
6. Pretend to be the bank in sandbox: `python manage.py openbank_sandbox_event nmb funds_cleared CM-ES-XXXX --amount 20000 --currency USD`

## Reference client (Python)
```python
import json, requests
from openbank.signing import sign_headers
body = json.dumps({...}).encode(); path = "/api/v1/auth/bank-session/"
h = sign_headers(PRIVATE_B64, KEY_ID, "POST", path, body)
requests.post(BASE + path, data=body, headers={**h, "Content-Type": "application/json", "Idempotency-Key": "..."})
```

## Delivery and the platform's cut (escrow sales)
* The buyer pays **price + delivery + insurance** into escrow. The cut applies to the artwork price only; delivery and insurance pass through at cost.
* On release the bank pays three groups that add up, to the cent, to what the buyer paid: the seller side (price minus the cut, shared by the allocations),
  the platform (`platform_fee`), and the carrier (`delivery`). Each is its own payment line (`purpose`).
* Settings: `OPENBANK_PLATFORM_FEE_PERCENT` (default `"0"`, 0 to 50, a commercial decision) and `OPENBANK_PLATFORM_FEE_BENEFICIARY_REF`
  (default `CM-PLATFORM-FEE`, an opaque reference the bank validates). The rate is frozen on each sale when it is opened.
* `POST /escrow/transactions/` accepts `delivery: {carrier, service, cost, insurance_cost, beneficiary_ref}`. Delivery adds a `delivered` release condition.
* `GET /escrow/quote/?price=&delivery_cost=&insurance_cost=` previews the breakdown. `POST /escrow/transactions/{id}/dispatch/` (seller, only after cleared funds)
  records the tracking reference; the buyer then confirms receipt. The bank must clear the buyer's **total**, and a refund returns the total.

## Delivery rate lookup (India and Canada)
`GET /escrow/rates/?origin_country=IN&origin_postal=400001&destination_country=CA&destination_postal=M5V 2T6&weight_kg=8&length_cm=80&width_cm=60&height_cm=15&declared_value=20000&currency=USD`
returns options from every provider in `OPENBANK_RATE_PROVIDERS` (default `["estimate"]`). It books nothing.
* `estimate` is offline, uses placeholder lane rates and exchange rates (`OPENBANK_ESTIMATE_LANES`, `OPENBANK_ESTIMATE_FX`) and is labelled as not a carrier price.
* DHL Express, Canada Post, Purolator and Shiprocket are listed but **fail closed**: each names the settings it needs, and the live call is still to be written
  in `openbank/rates.py` from the carrier's own API documentation, once you hold an account.
* Parcel limits (70 kg, 150 cm longest side, 300 cm length plus girth): bigger works get `needs_specialist_quote`. Crated or white-glove freight is entered by hand.
* The delivery on a sale records `rate_source` (`manual`, `estimate`, `carrier_quote`, `specialist_quote`) and `rate_ref`, as stated. It is not verified against the carrier.
* **Specialist quote** (crated, white glove, oversize): `rate_source: "specialist_quote"` needs `rate_ref` (the quote number), `quote_doc_sha256` (SHA-256 of the written quote,
  computed in the browser) and `quote_valid_until` (not in the past). `quote_doc_name` is optional. The document itself is never sent or stored. The bank's escrow instruction
  carries the source, the quote number and the fingerprint, so the bank can ask for the document and compare.
