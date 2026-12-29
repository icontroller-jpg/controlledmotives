"""Phase 3 endpoints: deals, escrow instructions, passports, shipments.
Lookups go through the member's own seat (deals) or ownership (passports, shipments)."""
import secrets
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from . import deals as D
from .models import (Deal, DealParty, Holding, Location, Passport, PassportAccess, PassportShare,
                     ReleaseConfirmation, Shipment)
from .security import DeskView, audit

MAX_DEALS, MAX_SHIPMENTS_PER_DEAL, MAX_PASSPORTS, MAX_SHARES = 100, 10, 50, 10


def _text(data, key, limit, required=True):
    v = data.get(key, '')
    if not isinstance(v, str):
        raise ValidationError({key: 'Enter text.'})
    v = v.strip()
    if required and not v:
        raise ValidationError({key: 'This is required.'})
    if len(v) > limit:
        raise ValidationError({key: f'Keep this under {limit} characters.'})
    return v


def _body(request):
    if not isinstance(request.data, dict) and not hasattr(request.data, 'get'):
        raise ValidationError('Send a JSON object.')
    return request.data


def _price(value):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError({'price': 'Enter a number.'})
    if not d.is_finite() or d <= 0 or d >= Decimal('1e12'):
        raise ValidationError({'price': 'Enter a positive amount.'})
    return d.quantize(Decimal('0.01'))


def _currency(value):
    v = (value or '').strip().upper()
    if len(v) != 3 or not v.isalpha():
        raise ValidationError({'currency': 'Use a 3-letter code such as USD.'})
    return v


def _bps(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValidationError({'share_bps': 'Enter whole basis points, for example 250 for 2.5%.'})
    if not 0 <= n <= D.MAX_SHARE_BPS:
        raise ValidationError({'share_bps': f'Between 0 and {D.MAX_SHARE_BPS} basis points.'})
    return n


def _deal(request, pk):
    deal = get_object_or_404(Deal.objects.select_related('escrow').prefetch_related('parties', 'shipments'), pk=pk)
    seat = D.seat_for(request.user, deal)
    if not seat:
        raise NotFound()
    return deal, seat


def _lead_deal(request, pk):
    deal, seat = _deal(request, pk)
    if not seat.is_lead:
        raise NotFound()
    return deal, seat


def _fresh(request, pk):
    deal, seat = _deal(request, pk)
    return D.deal_view(deal, seat)


def _check_total(deal, extra_bps=0, exclude=None):
    total = sum(p.share_bps for p in deal.parties.all() if p.id != exclude) + extra_bps
    if total > D.MAX_TOTAL_BPS:
        raise ValidationError({'share_bps': 'Total commissions cannot exceed 50% of the price.'})


# ── deals ────────────────────────────────────────────────────────────────

class Deals(DeskView):
    def get(self, request):
        out = []
        for d in D.deals_for(request.user):
            seat = next(p for p in d.parties.all() if p.member_id == request.user.id)
            v = D.deal_view(d, seat)
            out.append({k: v[k] for k in ('id', 'title', 'work_label', 'currency', 'price', 'status', 'status_label', 'is_lead')})
        return Response(out)

    @transaction.atomic
    def post(self, request):
        b = _body(request)
        if request.user.deals_led.count() >= MAX_DEALS:
            raise ValidationError('You have reached the limit of deals.')
        holding = None
        if b.get('holding'):
            holding = get_object_or_404(Holding, pk=b['holding'], collection__owner=request.user, archived=False)
        work_label = _text(b, 'work_label', 300, required=not holding) or (
            f'{holding.artist_name}, {holding.title}' + (f', {holding.year}' if holding.year else ''))
        deal = Deal.objects.create(lead=request.user, title=_text(b, 'title', 200), work_label=work_label,
                                   holding=holding, currency=_currency(b.get('currency')), price=_price(b.get('price')))
        side = b.get('side') if b.get('side') in ('seller', 'buyer') else 'seller'
        DealParty.objects.create(deal=deal, email=request.user.email, member=request.user, is_lead=True,
                                 display_name=request.user.firm or request.user.full_name, side=side,
                                 principal_name=_text(b, 'principal_name', 160, required=False))
        D.log(deal, 'created')
        audit(request.user, 'deal.created', deal.id)
        return Response(_fresh(request, deal.id), status=201)


class DealDetail(DeskView):
    def get(self, request, pk):
        return Response(_fresh(request, pk))

    @transaction.atomic
    def patch(self, request, pk):
        deal, _ = _lead_deal(request, pk)
        if not D.terms_editable(deal):
            raise ValidationError('Terms are locked once funds are being arranged.')
        b = _body(request)
        for key, limit in (('title', 200), ('work_label', 300)):
            if key in b:
                setattr(deal, key, _text(b, key, limit))
        if 'price' in b:
            deal.price = _price(b['price'])
        if 'currency' in b:
            deal.currency = _currency(b['currency'])
        deal.save()
        D.log(deal, 'terms_edited')
        D.check_agreed(deal)
        return Response(_fresh(request, pk))


class Parties(DeskView):
    @transaction.atomic
    def post(self, request, pk):
        deal, _ = _lead_deal(request, pk)
        if not D.terms_editable(deal):
            raise ValidationError('Terms are locked once funds are being arranged.')
        b = _body(request)
        if deal.parties.count() >= D.MAX_PARTIES:
            raise ValidationError('This deal has reached its participant limit.')
        email = _text(b, 'email', 254).lower()
        if '@' not in email or deal.parties.filter(email__iexact=email).exists():
            raise ValidationError({'email': 'Enter an email address that is not already on this deal.'})
        side = b.get('side')
        if side not in ('seller', 'buyer'):
            raise ValidationError({'side': 'Choose seller side or buyer side.'})
        bps = _bps(b.get('share_bps', 0))
        _check_total(deal, bps)
        DealParty.objects.create(deal=deal, email=email, display_name=_text(b, 'display_name', 120), side=side,
                                 share_bps=bps, principal_name=_text(b, 'principal_name', 160, required=False))
        D.log(deal, 'participant_added')
        D.check_agreed(deal)
        # Same response whether or not the address belongs to a member.
        return Response(_fresh(request, pk), status=201)


class PartyDetail(DeskView):
    def _party(self, request, pk):
        party = get_object_or_404(DealParty.objects.select_related('deal'), pk=pk)
        deal, _ = _lead_deal(request, party.deal_id)
        return deal, party

    @transaction.atomic
    def patch(self, request, pk):
        deal, party = self._party(request, pk)
        if not D.terms_editable(deal):
            raise ValidationError('Terms are locked once funds are being arranged.')
        b = _body(request)
        if 'share_bps' in b:
            bps = _bps(b['share_bps'])
            _check_total(deal, bps, exclude=party.id)
            party.share_bps = bps
        if 'side' in b and not party.is_lead and b['side'] in ('seller', 'buyer'):
            party.side = b['side']
        if 'principal_name' in b:
            party.principal_name = _text(b, 'principal_name', 160, required=False)
        party.save()
        D.log(deal, 'terms_edited')
        D.check_agreed(deal)
        return Response(_fresh(request, deal.id))

    @transaction.atomic
    def delete(self, request, pk):
        deal, party = self._party(request, pk)
        if party.is_lead or not D.terms_editable(deal):
            raise ValidationError('This participant cannot be removed.')
        party.delete()
        D.log(deal, 'participant_removed')
        D.check_agreed(deal)
        return Response(_fresh(request, deal.id))


class Accept(DeskView):
    @transaction.atomic
    def post(self, request, pk):
        deal, seat = _deal(request, pk)
        if not D.terms_editable(deal):
            raise ValidationError('These terms are no longer open for acceptance.')
        b = _body(request)
        if b.get('principal_disclosed') is not True:
            raise ValidationError({'principal_disclosed': 'Confirm that you have disclosed your commission to the person you act for.'})
        typed = _text(b, 'typed_name', 120)
        if typed.lower() != request.user.full_name.lower():
            raise ValidationError({'typed_name': 'Type your full name exactly as on your membership.'})
        seat.principal_disclosed = True
        seat.typed_name = typed
        seat.accepted_hash = D.terms_hash(deal, seat)
        seat.accepted_at = timezone.now()
        seat.save()
        D.log(deal, 'accepted', seat.display_name)
        audit(request.user, 'deal.accepted', deal.id)
        D.check_agreed(deal)
        return Response(_fresh(request, pk))


class Cancel(DeskView):
    @transaction.atomic
    def post(self, request, pk):
        deal, _ = _lead_deal(request, pk)
        if deal.status not in ('draft', 'agreed', 'funding'):
            raise ValidationError('Once funds are held, only the escrow partner can refund or release them.')
        deal.status = 'cancelled'
        deal.save(update_fields=['status'])
        D.log(deal, 'cancelled')
        return Response(_fresh(request, pk))


class Escrow(DeskView):
    """Records that the escrow partner has been instructed. No money moves through this platform."""
    @transaction.atomic
    def post(self, request, pk):
        deal, _ = _lead_deal(request, pk)
        if deal.status != 'agreed':
            raise ValidationError('Every participant must accept the terms first.')
        b = _body(request)
        esc = D.escrow_for(deal)
        esc.provider = _text(b, 'provider', 80)
        esc.provider_ref = _text(b, 'provider_ref', 80)
        esc.state = 'instructed'
        esc.save()
        deal.status = 'funding'
        deal.save(update_fields=['status'])
        D.log(deal, 'partner_instructed', esc.provider)
        audit(request.user, 'deal.escrow_instructed', deal.id)
        return Response(_fresh(request, pk))


class ConfirmDelivery(DeskView):
    @transaction.atomic
    def post(self, request, pk):
        deal, seat = _deal(request, pk)
        if deal.status not in ('funded', 'in_transit', 'delivered'):
            raise ValidationError('Delivery can be confirmed once the partner holds the funds.')
        ReleaseConfirmation.objects.get_or_create(deal=deal, party=seat)
        D.log(deal, 'delivery_confirmed', f'{seat.get_side_display()}')
        D.request_release_if_ready(deal)
        return Response(_fresh(request, pk))


# ── shipments ────────────────────────────────────────────────────────────

class Shipments(DeskView):
    def get(self, request):
        return Response([D.shipment_row(s) for s in request.user.shipments.all()[:200]])

    @transaction.atomic
    def post(self, request):
        b = _body(request)
        deal = holding = dest = None
        if b.get('deal'):
            deal, _ = _lead_deal(request, b['deal'])
            if deal.shipments.count() >= MAX_SHIPMENTS_PER_DEAL:
                raise ValidationError('This deal has reached its shipment limit.')
        if b.get('holding'):
            holding = get_object_or_404(Holding, pk=b['holding'], collection__owner=request.user, archived=False)
        if b.get('destination_location'):
            dest = get_object_or_404(Location, pk=b['destination_location'], collection__owner=request.user)
        if request.user.shipments.count() >= 500:
            raise ValidationError('You have reached the shipment limit.')
        expected = None
        if b.get('expected_on'):
            try:
                expected = date.fromisoformat(str(b['expected_on']))
            except ValueError:
                raise ValidationError({'expected_on': 'Enter a date.'})
        mode = b.get('mode', 'road')
        if mode not in dict(Shipment.MODES):
            raise ValidationError({'mode': 'Choose air, road, sea or hand carry.'})
        s = Shipment.objects.create(
            owner=request.user, deal=deal, holding=holding, destination_location=dest, mode=mode,
            reference='SH-' + secrets.token_hex(4).upper(), carrier=_text(b, 'carrier', 120, required=False),
            origin=_text(b, 'origin', 200), destination=_text(b, 'destination', 200) if not dest else (_text(b, 'destination', 200, required=False) or dest.name),
            expected_on=expected)
        audit(request.user, 'shipment.created', s.id)
        return Response(D.shipment_row(s), status=201)


class ShipmentEventPost(DeskView):
    @transaction.atomic
    def post(self, request, pk):
        s = get_object_or_404(Shipment, pk=pk, owner=request.user)
        b = _body(request)
        status = b.get('status')
        if status not in dict(Shipment.STATUS) or status == 'planned':
            raise ValidationError({'status': 'Choose a shipment status.'})
        if not D.apply_shipment_event(s, status, _text(b, 'note', 300, required=False), 'member'):
            raise ValidationError('This shipment is already delivered.')
        return Response(D.shipment_row(s))


# ── passports ────────────────────────────────────────────────────────────

def passport_row(p):
    return {**D.passport_public(p), 'id': str(p.id), 'provider_ref': p.provider_ref,
            'shares': [{'id': str(sh.id), 'to_email': sh.to_email, 'expires_at': sh.expires_at,
                        'active': sh.revoked_at is None and sh.expires_at > timezone.now(),
                        'views': sh.accesses.count()} for sh in p.shares.all()]}


def _parse_day(b, key):
    if not b.get(key):
        return None
    try:
        return date.fromisoformat(str(b[key]))
    except ValueError:
        raise ValidationError({key: 'Enter a date.'})


class Passports(DeskView):
    def get(self, request):
        return Response([passport_row(p) for p in request.user.passports.prefetch_related('shares__accesses')])

    def post(self, request):
        b = _body(request)
        if request.user.passports.count() >= MAX_PASSPORTS:
            raise ValidationError('You have reached the limit of passports.')
        if b.get('subject_type') not in ('individual', 'entity'):
            raise ValidationError({'subject_type': 'Choose individual or entity.'})
        p = Passport.objects.create(owner=request.user, subject_name=_text(b, 'subject_name', 160),
                                    subject_type=b['subject_type'], country=_text(b, 'country', 80, required=False))
        audit(request.user, 'passport.created', p.id)
        return Response(passport_row(p), status=201)


class PassportDetail(DeskView):
    def _get(self, request, pk):
        return get_object_or_404(Passport, pk=pk, owner=request.user)

    def patch(self, request, pk):
        """The advisor can record a verification the provider completed. It is labelled as the advisor's
        own record; only the provider's signed webhook marks it as reported by the provider."""
        p = self._get(request, pk)
        b = _body(request)
        if 'provider' in b or 'provider_ref' in b:
            p.provider = _text(b, 'provider', 80, required=False)
            p.provider_ref = _text(b, 'provider_ref', 80, required=False)
            if p.status == 'not_started' and p.provider_ref:
                p.status = 'in_review'
        if 'status' in b:
            if b['status'] not in ('in_review', 'verified', 'rejected'):
                raise ValidationError({'status': 'Choose in review, verified or rejected.'})
            if b['status'] == 'verified':
                if not (p.provider and p.provider_ref):
                    raise ValidationError('Record the provider and its reference before marking this verified.')
                verified = _parse_day(b, 'verified_on')
                if not verified or verified > date.today():
                    raise ValidationError({'verified_on': 'Enter the date the provider completed verification.'})
                p.verified_on, p.expires_on = verified, _parse_day(b, 'expires_on')
                if p.expires_on and p.expires_on <= verified:
                    raise ValidationError({'expires_on': 'Expiry must be after verification.'})
            p.status, p.source = b['status'], 'advisor'
        p.save()
        return Response(passport_row(p))

    def delete(self, request, pk):
        self._get(request, pk).delete()
        return Response(status=204)


class PassportShares(DeskView):
    def post(self, request, pk):
        p = get_object_or_404(Passport, pk=pk, owner=request.user)
        b = _body(request)
        if p.shares.count() >= MAX_SHARES:
            raise ValidationError('This passport has reached its share limit.')
        email = _text(b, 'to_email', 254).lower()
        if '@' not in email or email == request.user.email.lower():
            raise ValidationError({'to_email': 'Enter the recipient’s email.'})
        try:
            days = int(b.get('days', 14))
        except (TypeError, ValueError):
            raise ValidationError({'days': 'Enter a number of days.'})
        if not 1 <= days <= 30:
            raise ValidationError({'days': 'Between 1 and 30 days.'})
        PassportShare.objects.create(passport=p, to_email=email, expires_at=timezone.now() + timedelta(days=days))
        audit(request.user, 'passport.shared', p.id)
        return Response(passport_row(p), status=201)


class PassportShareRevoke(DeskView):
    def delete(self, request, pk):
        sh = get_object_or_404(PassportShare, pk=pk, passport__owner=request.user)
        if not sh.revoked_at:
            sh.revoked_at = timezone.now()
            sh.save(update_fields=['revoked_at'])
        return Response(status=204)


class SharedWithMe(DeskView):
    def get(self, request):
        now = timezone.now()
        rows = PassportShare.objects.filter(to_email__iexact=request.user.email, revoked_at__isnull=True,
                                            expires_at__gt=now).select_related('passport__owner')
        return Response([{'id': str(sh.id), 'from': sh.passport.owner.firm, 'subject_name': sh.passport.subject_name,
                          'expires_at': sh.expires_at} for sh in rows])


class SharedPassport(DeskView):
    def get(self, request, pk):
        sh = get_object_or_404(PassportShare.objects.select_related('passport__owner'), pk=pk,
                               to_email__iexact=request.user.email, revoked_at__isnull=True,
                               expires_at__gt=timezone.now())
        PassportAccess.objects.create(share=sh)
        return Response({**D.passport_public(sh.passport), 'from': sh.passport.owner.firm,
                         'shared_until': sh.expires_at,
                         'note': 'This is a status record. No identity documents are held here, and it is not a '
                                 'clearance. Rely on your own checks or the provider’s.'})