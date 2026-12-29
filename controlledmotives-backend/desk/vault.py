"""Phase 2 logic. Nothing here clears anyone: it surfaces candidates for a human to judge."""
import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher

from django.db.models import Q

from .models import CheckRun, Holding, SanctionsEntry
from .serializers import unaccounted_years

NAZI_FROM, NAZI_TO = 1933, 1945
REVIEW_DAYS = 365 * 3          # common insurer cycle; an advisor prompt, not a rule
STRONG, POSSIBLE = 0.92, 0.80
GENERIC_HOLDERS = {'the artist', 'artist', 'private collection', 'unknown', 'anonymous', 'by descent',
                   'the artists estate', 'estate of the artist'}

TITLE_CHECKLIST = [
    ('chain', 'Chain of ownership documented back to the artist or first sale'),
    ('invoices', 'Bills of sale or invoices seen for each transfer'),
    ('export', 'Export and import records seen where the work crossed borders'),
    ('authority', 'Seller’s authority to sell confirmed'),
    ('claims', 'Seller asked in writing about known claims, liens or disputes'),
]


def provenance_report(year, provenance):
    """Arithmetic on advisor-entered dates. Flags gaps overlapping 1933-1945 for works made before 1946."""
    gaps = unaccounted_years(year, provenance)
    for g in gaps:
        g['nazi_era'] = bool((year is None or year <= NAZI_TO)
                             and g['from_year'] <= NAZI_TO and g['to_year'] >= NAZI_FROM)
    return gaps


# ── Names ──────────────────────────────────────────────────────────────────

def name_key(name):
    plain = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode() or (name or '')
    return ' '.join(sorted(re.sub(r'[^\w\s]', ' ', plain.casefold()).split()))


def score(a, b):
    """Order-insensitive similarity of two name_keys, 0-1."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ta, tb = a.split(), b.split()
    if len(ta) < 2 or len(tb) < 2:
        return 0.0                      # one-word names only match exactly
    best = SequenceMatcher(None, a, b).ratio()
    small, big = (set(ta), set(tb)) if len(ta) <= len(tb) else (set(tb), set(ta))
    if small <= big:
        best = max(best, 0.88)          # "John Smith" inside "John Michael Smith"
    return best


def screen_names(names):
    detail = []
    for raw in names:
        raw = (raw or '').strip()
        key = name_key(raw)
        if not key or raw.casefold() in GENERIC_HOLDERS:
            continue
        tokens = [t for t in key.split() if len(t) >= 3]
        q = Q(name_key=key)
        for t in tokens:
            q |= Q(name_key__contains=t)
        matches = []
        for e in SanctionsEntry.objects.filter(q)[:600]:
            s = score(key, e.name_key)
            if s >= POSSIBLE:
                matches.append({'name': e.name, 'source': e.source, 'ref': e.ref, 'score': round(s, 2)})
        matches.sort(key=lambda m: -m['score'])
        detail.append({'name': raw, 'matches': matches[:5]})
    return detail


def sanctions_result(detail):
    top = max((m['score'] for d in detail for m in d['matches']), default=0)
    return 'hit' if top >= STRONG else 'review' if top >= POSSIBLE else 'no_flags'


def list_status():
    from django.db.models import Count, Max
    rows = SanctionsEntry.objects.values('source').annotate(n=Count('id'), d=Max('list_date'))
    return [{'source': r['source'], 'entries': r['n'], 'list_date': r['d'].isoformat()} for r in rows]


# ── Numbers ────────────────────────────────────────────────────────────────

def latest(valuations, kind):
    pool = [v for v in valuations if v.kind == kind]
    return max(pool, key=lambda v: (v.as_of, v.id), default=None)


def insurance_status(valuations, today=None):
    today = today or date.today()
    v = latest(valuations, 'insurance')
    if not v:
        return 'missing'
    return 'review_due' if (today - v.as_of).days > REVIEW_DAYS else 'current'


def add_money(bucket, currency, amount):
    bucket[currency] = bucket.get(currency, Decimal('0')) + Decimal(amount)


def totals(holdings):
    """Per currency only. There is no FX conversion, so currencies are never added together."""
    cost, insured, market = {}, {}, {}
    by_loc = {}
    for h in holdings:
        if h.status == 'sold':
            continue
        vals = list(h.valuations.all())
        if h.cost_basis is not None:
            add_money(cost, h.cost_currency, h.cost_basis)
        ins, mkt = latest(vals, 'insurance'), latest(vals, 'market')
        if ins:
            add_money(insured, ins.currency, ins.amount)
        if mkt:
            add_money(market, mkt.currency, mkt.amount)
        slot = by_loc.setdefault(h.location_id, {'count': 0, 'insured': {}})
        slot['count'] += 1
        if ins:
            add_money(slot['insured'], ins.currency, ins.amount)
    fmt = lambda d: {k: str(v) for k, v in d.items()}  # noqa: E731
    return {'cost': fmt(cost), 'insured': fmt(insured), 'market': fmt(market),
            'by_location': {str(k) if k else '': {'count': v['count'], 'insured': fmt(v['insured'])}
                            for k, v in by_loc.items()}}


def attention_for(member):
    out = []
    holdings = (Holding.objects.filter(collection__owner=member, archived=False).exclude(status='sold')
                .prefetch_related('valuations', 'checks'))
    stale = missing = 0
    for h in holdings:
        for c in h.checks.all():
            if c.is_open and c.result in ('hit', 'review'):
                out.append({'rank': 1 if c.result == 'hit' else 2, 'kind': 'check',
                            'title': f'{c.get_kind_display()}: {c.get_result_display().lower()} on {h.artist_name}',
                            'detail': 'Record your decision on the work’s due-diligence panel.',
                            'link': f'/desk/vault/holdings/{h.id}', 'at': c.run_at})
        s = insurance_status(list(h.valuations.all()))
        stale += s == 'review_due'
        missing += s == 'missing'
    if stale:
        out.append({'rank': 4, 'kind': 'valuation', 'title': f'{stale} insurance valuation{"s" if stale > 1 else ""} over three years old',
                    'detail': 'Ask the insurer or appraiser whether a refresh is due.', 'link': '/desk/vault', 'at': None})
    if missing:
        out.append({'rank': 5, 'kind': 'valuation', 'title': f'{missing} work{"s" if missing > 1 else ""} with no insurance valuation',
                    'detail': 'Record the value your insurer holds on file.', 'link': '/desk/vault', 'at': None})
    return out