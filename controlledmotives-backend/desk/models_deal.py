"""Phase 3: deals, blind commission splits, escrow state, KYC passports, shipments.

The platform never holds money and never verifies identity. Escrow state and KYC status are
recorded from a licensed partner's signed webhooks (or, for KYC, an advisor's own record, which is
labelled as such).
"""
import uuid

from django.db import models


class Deal(models.Model):
    STATUS = [('draft', 'Draft'), ('agreed', 'Terms agreed'), ('funding', 'Awaiting funds'),
              ('funded', 'Funds held by partner'), ('in_transit', 'In transit'), ('delivered', 'Delivered'),
              ('settled', 'Settled'), ('cancelled', 'Cancelled'), ('disputed', 'Disputed')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lead = models.ForeignKey('desk.Member', on_delete=models.CASCADE, related_name='deals_led')
    title = models.CharField(max_length=200)
    work_label = models.CharField(max_length=300, help_text='Artist, title, year as it appears on the contract.')
    holding = models.ForeignKey('desk.Holding', null=True, blank=True, on_delete=models.SET_NULL, related_name='deals')
    currency = models.CharField(max_length=3)
    price = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class DealParty(models.Model):
    SIDES = [('seller', 'Seller side'), ('buyer', 'Buyer side')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='parties')
    email = models.EmailField()
    member = models.ForeignKey('desk.Member', null=True, blank=True, on_delete=models.SET_NULL, related_name='deal_seats')
    display_name = models.CharField(max_length=120)
    side = models.CharField(max_length=6, choices=SIDES)
    is_lead = models.BooleanField(default=False)
    principal_name = models.CharField(max_length=160, blank=True, help_text='Who this intermediary acts for.')
    share_bps = models.PositiveIntegerField(default=0, help_text='Commission in basis points of price. Private to the lead and this party.')
    principal_disclosed = models.BooleanField(default=False)
    typed_name = models.CharField(max_length=120, blank=True)
    accepted_hash = models.CharField(max_length=64, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [('deal', 'email')]
        ordering = ['-is_lead', 'side', 'display_name']


class EscrowRecord(models.Model):
    STATE = [('not_started', 'Not started'), ('instructed', 'Partner instructed'), ('funds_held', 'Funds held by partner'),
             ('release_requested', 'Release requested'), ('released', 'Released by partner'),
             ('refunded', 'Refunded by partner'), ('disputed', 'Disputed')]
    deal = models.OneToOneField(Deal, on_delete=models.CASCADE, related_name='escrow')
    provider = models.CharField(max_length=80, blank=True)
    provider_ref = models.CharField(max_length=80, blank=True, db_index=True)
    state = models.CharField(max_length=18, choices=STATE, default='not_started')
    updated_at = models.DateTimeField(auto_now=True)


class DealEvent(models.Model):
    id = models.BigAutoField(primary_key=True)
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='events')
    kind = models.CharField(max_length=40)
    note = models.CharField(max_length=300, blank=True)
    source = models.CharField(max_length=10, default='member')   # member | partner | system
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['at', 'id']


class ReleaseConfirmation(models.Model):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name='confirmations')
    party = models.ForeignKey(DealParty, on_delete=models.CASCADE)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('deal', 'party')]


class WebhookEvent(models.Model):
    """Idempotency: a partner retry with the same event id is accepted once."""
    source = models.CharField(max_length=12)
    event_id = models.CharField(max_length=80)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('source', 'event_id')]


class Passport(models.Model):
    STATUS = [('not_started', 'Not started'), ('in_review', 'In review at provider'), ('verified', 'Verified by provider'),
              ('rejected', 'Rejected by provider'), ('expired', 'Expired')]
    SOURCES = [('', 'None'), ('advisor', 'Recorded by the advisor'), ('provider', 'Reported by the provider')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey('desk.Member', on_delete=models.CASCADE, related_name='passports')
    subject_name = models.CharField(max_length=160)
    subject_type = models.CharField(max_length=10, choices=[('individual', 'Individual'), ('entity', 'Entity')])
    country = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=12, choices=STATUS, default='not_started')
    source = models.CharField(max_length=8, choices=SOURCES, blank=True)
    provider = models.CharField(max_length=80, blank=True)
    provider_ref = models.CharField(max_length=80, blank=True, db_index=True)
    verified_on = models.DateField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['subject_name']


class PassportShare(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    passport = models.ForeignKey(Passport, on_delete=models.CASCADE, related_name='shares')
    to_email = models.EmailField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PassportAccess(models.Model):
    share = models.ForeignKey(PassportShare, on_delete=models.CASCADE, related_name='accesses')
    at = models.DateTimeField(auto_now_add=True)


class Shipment(models.Model):
    STATUS = [('planned', 'Planned'), ('collected', 'Collected'), ('in_transit', 'In transit'),
              ('customs', 'In customs'), ('delivered', 'Delivered'), ('exception', 'Exception')]
    MODES = [('air', 'Air'), ('road', 'Road'), ('sea', 'Sea'), ('hand_carry', 'Hand carry')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey('desk.Member', on_delete=models.CASCADE, related_name='shipments')
    deal = models.ForeignKey(Deal, null=True, blank=True, on_delete=models.SET_NULL, related_name='shipments')
    holding = models.ForeignKey('desk.Holding', null=True, blank=True, on_delete=models.SET_NULL, related_name='shipments')
    destination_location = models.ForeignKey('desk.Location', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reference = models.CharField(max_length=20, unique=True)
    carrier = models.CharField(max_length=120, blank=True)
    mode = models.CharField(max_length=10, choices=MODES, default='road')
    origin = models.CharField(max_length=200)
    destination = models.CharField(max_length=200)
    expected_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default='planned')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ShipmentEvent(models.Model):
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name='events')
    status = models.CharField(max_length=10)
    note = models.CharField(max_length=300, blank=True)
    source = models.CharField(max_length=10, default='member')
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['at', 'id']