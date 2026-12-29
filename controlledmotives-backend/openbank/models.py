"""
openbank/models.py

Records for the bank-facing API (art-backed financing and escrow-supported sales).

Principles taken from the partnership proposal:
  * The bank decides. Credit decisions, fund custody and payment execution happen in the bank's systems. Nothing here
    approves credit, holds money, or executes a payment: we record workflow, send instructions through a bank adapter,
    and record what the bank reports back.
  * History is append-only (StatusEvent, AuditEvent). Corrections are new rows.
  * Money is Decimal with an ISO currency code. Percentages are converted to exact amounts that sum to the price.
"""
import hashlib
import secrets
import uuid
from decimal import Decimal

from django.db import models
from django.utils import timezone


def _uuid():
    return uuid.uuid4()


class ImmutableError(Exception):
    """Raised when code tries to edit or delete an append-only record."""


class AppendOnly(models.Model):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableError(f"{self.__class__.__name__} rows cannot be edited.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableError(f"{self.__class__.__name__} rows cannot be deleted.")


# --------------------------------------------------------------------------- #
#  Who is calling
# --------------------------------------------------------------------------- #

SCOPES = {
    "identity:session":   "Exchange a bank-authorised assertion for a short customer session.",
    "finance:read":       "Read financing applications submitted to this bank.",
    "escrow:read":        "Read escrow transactions for this bank's customers.",
    "bank:payments":      "Submit / read payment instructions for approved escrow actions.",
    "bank:escrow":        "Submit structured escrow instructions to the bank.",
    "bank:reconcile":     "Read and exchange reconciliation entries.",
    "webhooks:send":      "Send signed bank events (decisions, funds cleared, executions).",
    "verification:record": "Record the outcome of an artwork verification (specialist or bank).",
    "valuation:write":    "Attach an independent valuation report to an artwork.",
}


class ApiClient(models.Model):
    """A server-to-server caller: the bank, an independent specialist, or our own platform back end."""
    class Kind(models.TextChoices):
        BANK = "bank", "Bank"
        SPECIALIST = "specialist", "Independent specialist"
        PLATFORM = "platform", "Controlled Motives platform"

    id = models.UUIDField(primary_key=True, default=_uuid, editable=False)
    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.BANK)
    key_id = models.CharField(max_length=24, unique=True, help_text="Sent in X-CM-Key-Id.")
    public_key = models.CharField(max_length=64, help_text="Ed25519 public key, base64 (32 bytes). We never hold the private key.")
    scopes = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    last_used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} ({self.kind})"

    def has_scope(self, scope):
        return scope in (self.scopes or [])


class Customer(models.Model):
    """A person or firm whom the bank has authenticated. We hold only what the bank's assertion says."""
    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    client = models.ForeignKey(ApiClient, on_delete=models.PROTECT, related_name="customers")
    subject = models.CharField(max_length=128, help_text="The bank's own opaque id for this customer.")
    display_name = models.CharField(max_length=160)
    email = models.EmailField(blank=True, default="")
    roles = models.JSONField(default=list, help_text="customer, gallery, advisor, artist ...")
    entitlements = models.JSONField(default=list, help_text="art_register, finance_apply, escrow_party. Set by the bank.")
    kyc_status = models.CharField(max_length=24, default="unknown", help_text="As asserted by the bank. We do no KYC.")
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["client", "subject"], name="ob_one_customer_per_subject")]

    def __str__(self):
        return f"{self.display_name} @ {self.client.name}"


class SessionToken(models.Model):
    token_hash = models.CharField(max_length=64, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="sessions")
    expires_at = models.DateTimeField()
    revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    @staticmethod
    def new():
        raw = "cmb_" + secrets.token_urlsafe(32)
        return raw, hashlib.sha256(raw.encode()).hexdigest()


class RequestNonce(models.Model):
    client = models.ForeignKey(ApiClient, on_delete=models.CASCADE, related_name="+")
    nonce = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["client", "nonce"], name="ob_unique_nonce")]


class IdempotencyRecord(models.Model):
    principal = models.CharField(max_length=64)
    key = models.CharField(max_length=80)
    method_path = models.CharField(max_length=200)
    request_hash = models.CharField(max_length=64)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    response_body = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["principal", "key"], name="ob_unique_idempotency")]


# --------------------------------------------------------------------------- #
#  Tamper-evident audit trail
# --------------------------------------------------------------------------- #

class AuditHead(models.Model):
    """One row. Locked while an audit event is appended so the chain has no forks."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    last_seq = models.PositiveIntegerField(default=0)
    last_hash = models.CharField(max_length=64, default="")


class AuditEvent(AppendOnly):
    seq = models.PositiveIntegerField(unique=True)
    at = models.DateTimeField(default=timezone.now)
    actor = models.CharField(max_length=80)
    action = models.CharField(max_length=60, db_index=True)
    ref = models.CharField(max_length=80, blank=True, default="", db_index=True)
    detail = models.JSONField(default=dict, blank=True)
    prev_hash = models.CharField(max_length=64, blank=True, default="")
    hash = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["seq"]


class StatusEvent(AppendOnly):
    """Every status change of an application, escrow transaction, action or payment."""
    kind = models.CharField(max_length=16, db_index=True)   # finance | escrow | action | payment
    ref = models.CharField(max_length=40, db_index=True)    # public id of the thing
    from_status = models.CharField(max_length=24, blank=True, default="")
    to_status = models.CharField(max_length=24)
    actor = models.CharField(max_length=80)
    note = models.CharField(max_length=255, blank=True, default="")
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]


# --------------------------------------------------------------------------- #
#  Art
# --------------------------------------------------------------------------- #

class ArtRecord(models.Model):
    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    owner = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="artworks")
    title = models.CharField(max_length=200)
    artist_name = models.CharField(max_length=160)
    medium = models.CharField(max_length=160, blank=True, default="")
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    dimensions = models.CharField(max_length=80, blank=True, default="")
    edition = models.CharField(max_length=60, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    identity_ref = models.CharField(max_length=64, blank=True, default="", help_text="Optional artwork_intelligence identity id.")
    evidence = models.JSONField(default=list, help_text="[{kind, filename, sha256, size}] supplied by the customer.")
    created_at = models.DateTimeField(default=timezone.now, editable=False)


class VerificationRequest(models.Model):
    class Outcome(models.TextChoices):
        NOT_ASSESSED = "not_assessed", "Not assessed"
        CONFIRMED = "confirmed", "Confirmed"
        NOT_CONFIRMED = "not_confirmed", "Not confirmed"
        INCONCLUSIVE = "inconclusive", "Inconclusive"

    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    art = models.ForeignKey(ArtRecord, on_delete=models.PROTECT, related_name="verifications")
    requested_by = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="+")
    checklist = models.JSONField(default=list)
    outcome = models.CharField(max_length=14, choices=Outcome.choices, default=Outcome.NOT_ASSESSED)
    outcome_by = models.CharField(max_length=80, blank=True, default="")
    outcome_note = models.CharField(max_length=500, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)


class Valuation(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        REPORT_ATTACHED = "report_attached", "Report attached"

    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    art = models.ForeignKey(ArtRecord, on_delete=models.PROTECT, related_name="valuations")
    requested_by = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.REQUESTED)
    valuer_name = models.CharField(max_length=160, blank=True, default="")
    valuer_credentials = models.CharField(max_length=255, blank=True, default="")
    valued_on = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    value_low = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    value_high = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    methodology = models.TextField(blank=True, default="")
    assumptions = models.TextField(blank=True, default="")
    limitations = models.TextField(blank=True, default="")
    report_sha256 = models.CharField(max_length=64, blank=True, default="")
    attached_by = models.CharField(max_length=80, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, editable=False)


# --------------------------------------------------------------------------- #
#  Financing
# --------------------------------------------------------------------------- #

class FinanceApplication(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        ACKNOWLEDGED = "acknowledged", "Acknowledged by bank"
        UNDER_REVIEW = "under_review", "Under review"
        INFO_REQUESTED = "info_requested", "More information requested"
        APPROVED = "approved", "Approved by bank"
        DECLINED = "declined", "Declined by bank"
        DISBURSED = "disbursed", "Disbursed by bank"
        WITHDRAWN = "withdrawn", "Withdrawn by customer"

    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    reference = models.CharField(max_length=24, unique=True, help_text="Immutable submission reference.")
    client = models.ForeignKey(ApiClient, on_delete=models.PROTECT, related_name="+")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="applications")
    art = models.ForeignKey(ArtRecord, on_delete=models.PROTECT, related_name="applications")
    requested_amount = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3)
    purpose = models.CharField(max_length=300, blank=True, default="")
    term_months = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    bank_ref = models.CharField(max_length=64, blank=True, default="")
    snapshot = models.JSONField(help_text="What was submitted, frozen at submission.")
    snapshot_sha256 = models.CharField(max_length=64)
    submitted_at = models.DateTimeField(default=timezone.now, editable=False)


# --------------------------------------------------------------------------- #
#  Escrow-supported sales
# --------------------------------------------------------------------------- #

class EscrowTransaction(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", "Created"
        ALLOCATED = "allocated", "Allocations recorded"
        AWAITING_FUNDS = "awaiting_funds", "Awaiting buyer funds at the bank"
        FUNDS_CLEARED = "funds_cleared", "Cleared funds confirmed by the bank"
        RELEASE_PENDING = "release_pending", "Release in progress"
        REFUND_PENDING = "refund_pending", "Refund in progress"
        RELEASED = "released", "Released by the bank"
        REFUNDED = "refunded", "Refunded by the bank"
        CANCELLED = "cancelled", "Cancelled"

    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    reference = models.CharField(max_length=24, unique=True)
    client = models.ForeignKey(ApiClient, on_delete=models.PROTECT, related_name="+")
    created_by = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="+")
    art = models.ForeignKey(ArtRecord, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    price = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.CREATED, db_index=True)
    bank_ref = models.CharField(max_length=64, blank=True, default="")
    simulated = models.BooleanField(default=True, help_text="True until a legally approved live arrangement is switched on.")
    funds_cleared_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    # The platform's cut, fixed when the sale is opened so a later change of rate never alters a sale in flight.
    # It is taken from the artwork price only. Delivery and insurance pass through at cost.
    platform_fee_percent = models.DecimalField(max_digits=6, decimal_places=3, default=0)
    platform_fee = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    fee_beneficiary_ref = models.CharField(max_length=64, blank=True, default="")

    @property
    def delivery_total(self):
        d = getattr(self, "delivery", None)
        return (d.cost + d.insurance_cost) if d is not None else Decimal("0.00")

    @property
    def buyer_total(self):
        """What the buyer pays into escrow: artwork price plus delivery and insurance."""
        return self.price + self.delivery_total

    @property
    def seller_net(self):
        """What is shared between the seller side after the platform's cut. Allocations must add up to this."""
        return self.price - self.platform_fee


class Delivery(models.Model):
    """Delivery of the artwork, paid by the buyer on top of the price and released to the carrier with the sale."""
    class Status(models.TextChoices):
        QUOTED = "quoted", "Arranged, waiting for dispatch"
        DISPATCHED = "dispatched", "Dispatched by the seller"
        DELIVERED = "delivered", "Receipt confirmed by the buyer"

    txn = models.OneToOneField(EscrowTransaction, on_delete=models.CASCADE, related_name="delivery")
    carrier = models.CharField(max_length=60)
    service = models.CharField(max_length=60, blank=True, default="")
    cost = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    insurance_cost = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    beneficiary_ref = models.CharField(max_length=64, blank=True, default="", help_text="Opaque reference the bank validates for the carrier / insurer.")
    tracking_ref = models.CharField(max_length=80, blank=True, default="")
    rate_source = models.CharField(max_length=20, default="manual", help_text="Where the cost came from: manual, estimate, carrier_quote or specialist_quote. Recorded as stated, not verified.")
    rate_ref = models.CharField(max_length=80, blank=True, default="", help_text="The rate lookup reference, or the specialist's quote number, the cost was taken from.")
    # A specialist fine-art shipper's written quote (crating, white glove). Only its fingerprint is kept, never the document.
    quote_doc_sha256 = models.CharField(max_length=64, blank=True, default="")
    quote_doc_name = models.CharField(max_length=120, blank=True, default="")
    quote_valid_until = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.QUOTED)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)


class EscrowParty(models.Model):
    class Side(models.TextChoices):
        BUYER = "buyer", "Buyer"
        SELLER = "seller", "Seller"
        BENEFICIARY = "beneficiary", "Beneficiary only"

    txn = models.ForeignKey(EscrowTransaction, on_delete=models.CASCADE, related_name="parties")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="+")
    role = models.CharField(max_length=24, help_text="gallery, artist, advisor, buyer, seller ...")
    side = models.CharField(max_length=12, choices=Side.choices)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["txn", "customer"], name="ob_one_party_row")]


class Allocation(models.Model):
    txn = models.ForeignKey(EscrowTransaction, on_delete=models.CASCADE, related_name="allocations")
    party = models.ForeignKey(EscrowParty, on_delete=models.PROTECT, related_name="allocations")
    percent = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    beneficiary_ref = models.CharField(max_length=64, help_text="Opaque reference the bank validates. Never a raw account number.")
    basis_type = models.CharField(max_length=30)
    basis_reference = models.CharField(max_length=80)
    basis_sha256 = models.CharField(max_length=64)


class EscrowCondition(models.Model):
    txn = models.ForeignKey(EscrowTransaction, on_delete=models.CASCADE, related_name="conditions")
    key = models.CharField(max_length=40)
    description = models.CharField(max_length=300)
    confirmed_by = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["txn", "key"], name="ob_one_condition_key")]


class EscrowAction(models.Model):
    """A release or refund request. Needs a second party's approval (maker-checker) before it goes to the bank."""
    class Kind(models.TextChoices):
        RELEASE = "release", "Release"
        REFUND = "refund", "Refund"

    class Status(models.TextChoices):
        PENDING_APPROVAL = "pending_approval", "Waiting for second approval"
        APPROVED = "approved", "Approved, queued for the bank"
        SUBMITTED = "submitted", "Submitted to the bank"
        EXECUTED = "executed", "Executed by the bank"
        REJECTED = "rejected", "Rejected"
        FAILED = "failed", "Failed at the bank"

    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    txn = models.ForeignKey(EscrowTransaction, on_delete=models.CASCADE, related_name="actions")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    status = models.CharField(max_length=18, choices=Status.choices, default=Status.PENDING_APPROVAL)
    reason = models.CharField(max_length=300, blank=True, default="")
    requested_by = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    bank_ref = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    decided_at = models.DateTimeField(null=True, blank=True)


class Payment(models.Model):
    """One payment instruction for one allocation of an approved action. The bank validates and executes it."""
    class Status(models.TextChoices):
        CREATED = "created", "Created"
        SUBMITTED = "submitted", "Submitted to the bank"
        SETTLED = "settled", "Settled by the bank"
        FAILED = "failed", "Failed at the bank"

    public_id = models.UUIDField(default=_uuid, unique=True, editable=False)
    reference = models.CharField(max_length=32, unique=True)
    client = models.ForeignKey(ApiClient, on_delete=models.PROTECT, related_name="+")
    action = models.ForeignKey(EscrowAction, on_delete=models.PROTECT, related_name="payments")
    allocation = models.ForeignKey(Allocation, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    purpose = models.CharField(max_length=20, default="proceeds", help_text="proceeds, platform_fee, delivery or refund")
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3)
    beneficiary_ref = models.CharField(max_length=64)
    narrative = models.CharField(max_length=140, blank=True, default="")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CREATED, db_index=True)
    simulated = models.BooleanField(default=True)
    bank_ref = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["action", "allocation", "purpose"], name="ob_one_payment_per_line"),
            models.UniqueConstraint(fields=["action", "purpose"], condition=models.Q(allocation__isnull=True), name="ob_one_unallocated_payment_per_purpose"),
        ]


# --------------------------------------------------------------------------- #
#  Bank events, outbound delivery, reconciliation
# --------------------------------------------------------------------------- #

class WebhookEvent(models.Model):
    client = models.ForeignKey(ApiClient, on_delete=models.PROTECT, related_name="+")
    event_id = models.CharField(max_length=80)
    type = models.CharField(max_length=60)
    payload = models.JSONField()
    result = models.CharField(max_length=24, default="received")   # applied | rejected | ignored
    note = models.CharField(max_length=255, blank=True, default="")
    received_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["client", "event_id"], name="ob_unique_event")]


class OutboxMessage(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        DEAD = "dead", "Gave up"

    client = models.ForeignKey(ApiClient, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=24)        # finance_application | escrow_instruction | payment
    ref = models.CharField(max_length=40)         # public id of the thing
    payload = models.JSONField()
    dedupe_key = models.CharField(max_length=120, unique=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=300, blank=True, default="")
    next_attempt_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    sent_at = models.DateTimeField(null=True, blank=True)


class ReconciliationEntry(models.Model):
    class State(models.TextChoices):
        AWAITING = "awaiting", "Awaiting bank confirmation"
        MATCHED = "matched", "Matched"
        AMOUNT_MISMATCH = "amount_mismatch", "Amount or currency differs"
        UNKNOWN_REFERENCE = "unknown_reference", "Bank line with no platform record"

    client = models.ForeignKey(ApiClient, on_delete=models.PROTECT, related_name="+")
    platform_ref = models.CharField(max_length=40, db_index=True)
    bank_ref = models.CharField(max_length=64, blank=True, default="")
    expected_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    actual_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    state = models.CharField(max_length=20, choices=State.choices, default=State.AWAITING, db_index=True)
    note = models.CharField(max_length=255, blank=True, default="")
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["client", "platform_ref", "bank_ref"], name="ob_unique_recon")]
