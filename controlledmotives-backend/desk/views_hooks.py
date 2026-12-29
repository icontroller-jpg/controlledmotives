"""Signed webhooks from the escrow partner, the KYC provider and carriers. Each source has its own secret
(DESK_WEBHOOK_SECRET_ESCROW / _KYC / _LOGISTICS, 32+ characters). Unconfigured sources return 503."""
import json
from datetime import date

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from . import deals as D
from .models import Deal, EscrowRecord, Passport, Shipment, WebhookEvent
from .security import OpenView

MAX_BODY = 16 * 1024


class HookThrottle(AnonRateThrottle):
    rate = '120/min'


class Reject(APIException):
    def __init__(self, code, detail):
        self.status_code = code
        super().__init__(detail)


class Hook(OpenView):
    source = ''
    throttle_classes = [HookThrottle]

    def post(self, request):
        secret = D.webhook_secret(self.source)
        if not secret:
            raise Reject(503, 'This webhook is not configured.')
        body = request.body
        if len(body) > MAX_BODY:
            raise Reject(413, 'Too large.')
        if not D.verify(secret, request.headers.get('X-Desk-Signature', ''), body):
            raise Reject(401, 'Bad signature.')
        try:
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError
            event_id = str(data['event_id'])[:80]
        except (ValueError, KeyError):
            raise Reject(400, 'Malformed event.')
        try:
            with transaction.atomic():
                WebhookEvent.objects.create(source=self.source, event_id=event_id)
                return self.handle(data)
        except IntegrityError:
            return Response({'ok': True, 'duplicate': True})

    def handle(self, data):
        raise NotImplementedError


class EscrowHook(Hook):
    source = 'escrow'

    def handle(self, data):
        rec = get_object_or_404(EscrowRecord.objects.select_related('deal'),
                                provider_ref=str(data.get('provider_ref', ''))[:80], deal_id=data.get('deal_id'))
        if not D.apply_partner_event(rec.deal, str(data.get('event', ''))):
            raise Reject(409, 'That event is not valid from the current state.')
        return Response({'ok': True})


class KycHook(Hook):
    source = 'kyc'

    def handle(self, data):
        p = get_object_or_404(Passport, provider_ref=str(data.get('provider_ref', ''))[:80])
        status = data.get('status')
        if status not in ('in_review', 'verified', 'rejected'):
            raise Reject(400, 'Unknown status.')
        if status == 'verified':
            try:
                p.verified_on = date.fromisoformat(str(data['verified_on']))
                p.expires_on = date.fromisoformat(str(data['expires_on'])) if data.get('expires_on') else None
            except (KeyError, ValueError):
                raise Reject(400, 'verified_on is required.')
        p.status, p.source = status, 'provider'
        p.save()
        return Response({'ok': True})


class LogisticsHook(Hook):
    source = 'logistics'

    def handle(self, data):
        s = get_object_or_404(Shipment.objects.select_related('deal', 'holding', 'destination_location'),
                              reference=str(data.get('reference', ''))[:20])
        status = data.get('status')
        if status not in dict(Shipment.STATUS) or status == 'planned':
            raise Reject(400, 'Unknown status.')
        if not D.apply_shipment_event(s, status, str(data.get('note', ''))[:300], 'carrier'):
            raise Reject(409, 'This shipment is already delivered.')
        return Response({'ok': True})