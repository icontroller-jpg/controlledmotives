"""Phase 3 rules. Pure functions and transitions; views stay thin.

Blindness: a participant sees the deal, the other parties' names and sides, and their OWN commission.
Only the lead sees every share. The platform records escrow state reported by a licensed partner; it
never holds, moves or releases money.
"""
import hashlib
import hmac
import os
import time
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal


from .models import Deal, DealEvent, DealParty, EscrowRecord, Holding, Movement, Passport, Shipment, ShipmentEvent

MAX_SHARE_BPS, MAX_TOTAL_BPS = 2500, 5000
MAX_PARTIES = 8
PASSPORT_WARN_DAYS = 60
TOLERANCE_SECONDS = 300


# ── money ────────────────────────────────────────────────────────────────

def commission(price, bps):
    return (Decimal(price) * Decimal(bps) / Decimal(10000)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def terms_hash(deal, party):
    """What a party agreed to. Any change to price, currency, work or their own share voids it."""
    raw = f'{deal.id}|{deal.price}|{deal.currency}|{deal.work_label}|{party.side}|{party.share_bps}'
    return hashlib.sha256(raw.encode()).hexdigest()


def acceptance_valid(deal, party):
    return bool(party.accepted_hash) and party.accepted_hash == terms_hash(deal, party)


# ── visibility ───────────────────────────────────────────────────────────

def seat_for(member, deal):
    """The member's seat on this deal, or None. Matches by email so adding someone never reveals
    whether they are a member; the seat attaches on first sight."""
    seat = deal.parties.filter(member=member).first()
    if seat:
        return seat
    seat = deal.parties.filter(member__isnull=True, email__iexact=member.email).first()
    if seat:
        seat.member = member
        seat.save(update_fields=['member'])
    return seat


def deals_for(member):
    DealParty.objects.filter(member__isnull=True, email__iexact=member.email).update(member=member)
    return (Deal.objects.filter(parties__member=member).distinct()
            .select_related('escrow').prefetch_related('parties'))


def log(deal, kind, note='', source='member'):
    DealEvent.objects.create(deal=deal, kind=kind, note=note[:300], source=source)


def escrow_for(deal):
    rec, _ = EscrowRecord.objects.get_or_create(deal=deal)
    return rec


def deal_view(deal, seat):
    """Serialise for one viewer. Never include another party's share or email."""
    lead = seat.is_lead
    out = {
        'id': str(deal.id), 'title': deal.title, 'work_label': deal.work_label,
        'currency': deal.currency, 'price': str(deal.price), 'status': deal.status,
        'status_label': deal.get_status_display(), 'is_lead': lead,
        'holding': str(deal.holding_id) if deal.holding_id else None,
        'parties': [], 'me': {
            'id': str(seat.id), 'side': seat.side, 'share_bps': seat.share_bps,
            'amount': str(commission(deal.price, seat.share_bps)), 'principal_name': seat.principal_name,
            'principal_disclosed': seat.principal_disclosed, 'accepted': acceptance_valid(deal, seat),
            'terms_changed': bool(seat.accepted_hash) and not acceptance_valid(deal, seat),
        },
    }
    confirmed = set(deal.confirmations.values_list('party_id', flat=True))
    for p in deal.parties.all():
        row = {'id': str(p.id), 'display_name': p.display_name, 'side': p.side, 'is_lead': p.is_lead,
               'accepted': acceptance_valid(deal, p), 'confirmed_delivery': p.id in confirmed}
        if lead:
            row.update({'email': p.email, 'share_bps': p.share_bps, 'principal_name': p.principal_name,
                        'principal_disclosed': p.principal_disclosed,
                        'amount': str(commission(deal.price, p.share_bps))})
        out['parties'].append(row)
    if lead:
        total = sum(p.share_bps for p in deal.parties.all())
        out['commission_total_bps'] = total
        out['commission_total'] = str(commission(deal.price, total))
    esc = getattr(deal, 'escrow', None)
    out['escrow'] = {'state': esc.state if esc else 'not_started',
                     'state_label': esc.get_state_display() if esc else 'Not started',
                     'provider': esc.provider if esc else '', 'provider_ref': esc.provider_ref if esc else ''}
    out['events'] = [{'kind': e.kind, 'note': e.note, 'source': e.source, 'at': e.at} for e in deal.events.all()]
    out['shipments'] = [shipment_row(s) for s in deal.shipments.all()]
    out['i_confirmed'] = seat.id in confirmed
    return out


# ── transitions ──────────────────────────────────────────────────────────

def check_agreed(deal):
    """Draft becomes agreed when every party has a valid acceptance with disclosure attested."""
    if deal.status not in ('draft', 'agreed'):
        return
    parties = list(DealParty.objects.filter(deal=deal))   # not the prefetch cache: acceptances just changed
    ok = len(parties) >= 2 and all(acceptance_valid(deal, p) and p.principal_disclosed for p in parties)
    sides = {p.side for p in parties}
    ok = ok and sides == {'seller', 'buyer'}
    new = 'agreed' if ok else 'draft'
    if new != deal.status:
        deal.status = new
        deal.save(update_fields=['status'])
        log(deal, 'terms_agreed' if ok else 'terms_reopened', source='system')


def terms_editable(deal):
    return deal.status in ('draft', 'agreed')


def request_release_if_ready(deal):
    esc = escrow_for(deal)
    if esc.state != 'funds_held':
        return False
    done = set(deal.confirmations.values_list('party__side', flat=True))
    if done >= {'seller', 'buyer'}:
        esc.state = 'release_requested'
        esc.save(update_fields=['state', 'updated_at'])
        log(deal, 'release_requested', 'Both sides confirmed delivery. The partner releases the funds.', 'system')
        return True
    return False


PARTNER_EVENTS = {
    # event: (allowed current states, new escrow state, new deal status)
    'funds_held': ({'instructed'}, 'funds_held', 'funded'),
    'released': ({'release_requested'}, 'released', 'settled'),
    'refunded': ({'funds_held', 'release_requested', 'disputed'}, 'refunded', 'cancelled'),
    'disputed': ({'funds_held', 'release_requested'}, 'disputed', 'disputed'),
}


def apply_partner_event(deal, event):
    """Returns True if applied, False if the transition is not allowed from the current state."""
    spec = PARTNER_EVENTS.get(event)
    if not spec:
        return False
    esc = escrow_for(deal)
    allowed, new_state, new_status = spec
    if esc.state not in allowed:
        log(deal, 'partner_event_rejected', f'{event} while {esc.state}', 'partner')
        return False
    esc.state = new_state
    esc.save(update_fields=['state', 'updated_at'])
    deal.status = new_status
    deal.save(update_fields=['status'])
    log(deal, f'escrow_{event}', source='partner')
    return True


# ── shipments ────────────────────────────────────────────────────────────

def shipment_row(s):
    return {'id': str(s.id), 'reference': s.reference, 'carrier': s.carrier, 'mode': s.mode,
            'mode_label': s.get_mode_display(), 'origin': s.origin, 'destination': s.destination,
            'expected_on': s.expected_on, 'status': s.status, 'status_label': s.get_status_display(),
            'deal': str(s.deal_id) if s.deal_id else None, 'holding': str(s.holding_id) if s.holding_id else None,
            'events': [{'status': e.status, 'note': e.note, 'source': e.source, 'at': e.at} for e in s.events.all()]}


def apply_shipment_event(s, status, note='', source='member'):
    """Record an event; on delivery, move the work in the vault and advance a linked deal."""
    if s.status == 'delivered':
        return False
    ShipmentEvent.objects.create(shipment=s, status=status, note=note[:300], source=source)
    s.status = status
    s.save(update_fields=['status'])
    deal = s.deal
    if deal and status in ('collected', 'in_transit', 'customs') and deal.status == 'funded':
        deal.status = 'in_transit'
        deal.save(update_fields=['status'])
        log(deal, 'shipment_' + status, s.reference, 'system')
    if status == 'delivered':
        h = s.holding
        if h and s.destination_location_id:
            old, new = h.location, s.destination_location
            if old != new:
                Movement.objects.create(holding=h, from_name=old.name if old else '', to_name=new.name,
                                        moved_on=date.today(), reason=f'Shipment {s.reference} delivered')
                h.location = new
                h.status = 'held'
                h.save(update_fields=['location', 'status'])
        if deal and deal.status in ('funded', 'in_transit'):
            deal.status = 'delivered'
            deal.save(update_fields=['status'])
            log(deal, 'delivered', s.reference, 'system')
    return True


# ── passports ────────────────────────────────────────────────────────────

def passport_current(p, today=None):
    today = today or date.today()
    return p.status == 'verified' and (p.expires_on is None or p.expires_on >= today)


def passport_status(p, today=None):
    today = today or date.today()
    if p.status == 'verified' and p.expires_on and p.expires_on < today:
        return 'expired'
    return p.status


def passport_public(p):
    """What a recipient may see: status and dates only. No documents are stored."""
    st = passport_status(p)
    return {'subject_name': p.subject_name, 'subject_type': p.subject_type, 'country': p.country,
            'status': st, 'status_label': dict(Passport.STATUS).get(st, st),
            'source': p.source, 'source_label': dict(Passport.SOURCES).get(p.source, ''),
            'provider': p.provider, 'verified_on': p.verified_on, 'expires_on': p.expires_on,
            'current': passport_current(p)}


# ── webhooks ─────────────────────────────────────────────────────────────

def webhook_secret(name):
    value = os.environ.get(f'DESK_WEBHOOK_SECRET_{name.upper()}', '')
    return value if len(value) >= 32 else ''


def sign(secret, body, ts=None):
    ts = str(int(ts if ts is not None else time.time()))
    mac = hmac.new(secret.encode(), ts.encode() + b'.' + body, hashlib.sha256).hexdigest()
    return f't={ts},v1={mac}'


def verify(secret, header, body):
    try:
        parts = dict(x.split('=', 1) for x in (header or '').split(','))
        ts, mac = int(parts['t']), parts['v1']
    except (ValueError, KeyError):
        return False
    if abs(time.time() - ts) > TOLERANCE_SECONDS:
        return False
    want = hmac.new(secret.encode(), str(ts).encode() + b'.' + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, mac)


# ── Today ────────────────────────────────────────────────────────────────

def _item(rank, kind, title, detail, link):
    return {'rank': rank, 'kind': kind, 'title': title, 'detail': detail, 'link': link, 'at': None}


def attention_for(member):
    items = []
    for d in deals_for(member):
        seat = next((p for p in d.parties.all() if p.member_id == member.id), None)
        if not seat or d.status in ('settled', 'cancelled'):
            continue
        link = f'/desk/deals/{d.id}'
        if d.status in ('draft', 'agreed') and not seat.is_lead and not acceptance_valid(d, seat):
            items.append(_item(2, 'deal', f'{d.title}: your acceptance is needed',
                               'Review the terms and attest that you have disclosed your commission to your principal.', link))
        elif d.status in ('funded', 'in_transit', 'delivered') and not d.confirmations.filter(party=seat).exists():
            items.append(_item(2, 'deal', f'{d.title}: confirm delivery when the work has arrived',
                               'Funds are released by the partner once both sides confirm.', link))
        if d.status == 'disputed':
            items.append(_item(1, 'deal', f'{d.title}: the partner has marked this disputed',
                               'Contact the escrow partner and your counsel.', link))
    soon = date.today() + timedelta(days=PASSPORT_WARN_DAYS)
    for p in member.passports.filter(status='verified', expires_on__isnull=False, expires_on__lte=soon):
        when = 'has expired' if p.expires_on < date.today() else f'expires {p.expires_on:%d %b %Y}'
        items.append(_item(3, 'passport', f'KYC passport for {p.subject_name} {when}',
                           'Ask the provider to renew it before it is needed on a deal.', '/desk/passports'))
    for s in member.shipments.filter(status='exception'):
        items.append(_item(1, 'shipment', f'Shipment {s.reference} has an exception', 'Check with the carrier.',
                           f'/desk/deals/{s.deal_id}' if s.deal_id else '/desk/deals'))
    return items