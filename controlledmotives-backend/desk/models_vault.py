"""Phase 2: collection vault and due-diligence records. Everything is owner-scoped via Collection.owner."""
import uuid

from django.db import models

CURRENCY_LEN = 3


class Collection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey('desk.Member', on_delete=models.CASCADE, related_name='collections')
    name = models.CharField(max_length=160)
    principal = models.CharField(max_length=160, blank=True, help_text='Whose collection this is, e.g. a family or trust.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']


class Location(models.Model):
    KINDS = [('residence', 'Residence'), ('museum_loan', 'Museum loan'), ('freeport', 'Freeport'),
             ('storage', 'Storage'), ('studio', 'Studio'), ('other', 'Other')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name='locations')
    kind = models.CharField(max_length=12, choices=KINDS)
    name = models.CharField(max_length=160)
    city = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=120, blank=True)
    custodian = models.CharField(max_length=160, blank=True)
    note = models.CharField(max_length=500, blank=True)
    archived = models.BooleanField(default=False)

    class Meta:
        ordering = ['name']


class Holding(models.Model):
    STATUS = [('held', 'Held'), ('on_loan', 'On loan'), ('in_transit', 'In transit'), ('sold', 'Sold')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name='holdings')
    location = models.ForeignKey(Location, null=True, blank=True, on_delete=models.SET_NULL, related_name='holdings')
    artist_name = models.CharField(max_length=160)
    title = models.CharField(max_length=240)
    year = models.PositiveIntegerField(null=True, blank=True)
    medium = models.CharField(max_length=240, blank=True)
    dimensions = models.CharField(max_length=160, blank=True)
    edition = models.CharField(max_length=120, blank=True)
    provenance = models.JSONField(default=list, blank=True)
    acquired_on = models.DateField(null=True, blank=True)
    acquired_from = models.CharField(max_length=240, blank=True)
    cost_basis = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    cost_currency = models.CharField(max_length=3, default='USD')
    status = models.CharField(max_length=10, choices=STATUS, default='held')
    notes = models.TextField(blank=True)
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['artist_name', 'title']


class Valuation(models.Model):
    KINDS = [('insurance', 'Insurance'), ('market', 'Market'), ('appraisal', 'Appraisal'),
             ('auction_estimate', 'Auction estimate')]
    holding = models.ForeignKey(Holding, on_delete=models.CASCADE, related_name='valuations')
    kind = models.CharField(max_length=16, choices=KINDS)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default='USD')
    as_of = models.DateField()
    appraiser = models.CharField(max_length=160, blank=True)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-as_of', '-id']


class LogEntry(models.Model):
    KINDS = [('inspection', 'Condition inspection'), ('restoration', 'Restoration'), ('damage', 'Damage or incident'),
             ('conservation_note', 'Conservation note')]
    holding = models.ForeignKey(Holding, on_delete=models.CASCADE, related_name='log')
    kind = models.CharField(max_length=18, choices=KINDS)
    on = models.DateField()
    by = models.CharField(max_length=160, blank=True)
    summary = models.TextField()
    cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='USD')

    class Meta:
        ordering = ['-on', '-id']


class Movement(models.Model):
    """Chain of custody inside the collection. Names are snapshots so history survives renames."""
    holding = models.ForeignKey(Holding, on_delete=models.CASCADE, related_name='movements')
    from_name = models.CharField(max_length=200, blank=True)
    to_name = models.CharField(max_length=200, blank=True)
    moved_on = models.DateField()
    reason = models.CharField(max_length=300, blank=True)
    expected_return = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-moved_on', '-id']


class CheckRun(models.Model):
    KINDS = [('provenance', 'Provenance gaps'), ('sanctions', 'Sanctions name screening'),
             ('alr', 'Art Loss Register search (recorded)'), ('title', 'Title review checklist')]
    RESULTS = [('no_flags', 'No flags'), ('review', 'Needs review'), ('hit', 'Strong candidate match'),
               ('pending', 'Pending')]
    holding = models.ForeignKey(Holding, on_delete=models.CASCADE, related_name='checks')
    kind = models.CharField(max_length=12, choices=KINDS)
    result = models.CharField(max_length=10, choices=RESULTS)
    summary = models.TextField()
    detail = models.JSONField(default=dict, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    run_by = models.ForeignKey('desk.Member', null=True, on_delete=models.SET_NULL)
    run_at = models.DateTimeField(auto_now_add=True)
    disposition = models.CharField(max_length=12, blank=True,
                                   choices=[('cleared', 'Reviewed, cleared'), ('escalated', 'Escalated'),
                                            ('confirmed', 'Confirmed as a match')])
    disposition_note = models.TextField(blank=True)
    disposed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-run_at', '-id']

    @property
    def is_open(self):
        return self.result in ('hit', 'review', 'pending') and self.disposition in ('', 'escalated')


class SanctionsEntry(models.Model):
    """Reference data loaded by the operator (manage.py desk_import_sanctions). Shared, read-only to members."""
    source = models.CharField(max_length=40, db_index=True)
    ref = models.CharField(max_length=60, blank=True)
    name = models.CharField(max_length=300)
    name_key = models.CharField(max_length=300, db_index=True)
    list_date = models.DateField()


class AnchorBatch(models.Model):
    """One Merkle root covering many sealed records, published together so the cost is shared."""
    STATES = [('prepared', 'Prepared'), ('published', 'Published')]
    root = models.CharField(max_length=64, unique=True)
    leaf_count = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=STATES, default='prepared')
    chain_id = models.PositiveBigIntegerField(null=True, blank=True)
    contract = models.CharField(max_length=42, blank=True)
    tx_hash = models.CharField(max_length=66, blank=True)
    block_number = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)


class Anchor(models.Model):
    """A sealed record. The snapshot and salt are private to the owner; only the batch root is ever published."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey('desk.Member', on_delete=models.CASCADE, related_name='anchors')
    holding = models.ForeignKey(Holding, on_delete=models.CASCADE, related_name='anchors')
    snapshot = models.TextField()
    salt = models.CharField(max_length=32)
    leaf = models.CharField(max_length=64, db_index=True)
    batch = models.ForeignKey(AnchorBatch, null=True, blank=True, on_delete=models.PROTECT, related_name='anchors')
    proof = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']