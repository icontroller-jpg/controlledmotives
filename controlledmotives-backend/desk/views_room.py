"""
Client-facing viewing room. The link token travels in a POST body (the
front-end keeps it in the URL fragment, so it is not sent in page requests or
Referer headers). After unlock, an opaque X-Room-Session header is required.
"""
from datetime import timedelta

from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response

from . import dossier, images
from .models import Engagement, NdaAcceptance, Recipient, ViewerSession, WorkImage
from .security import VIEWER_SESSION_HOURS, HeavyThrottle, OpenView, UnlockThrottle, new_secret, sha256
from .views_desk import pdf_response

MAX_ATTEMPTS = 5
BEAT_CAP = 15
BEAT_STALE = 30
CLOSED = 'This private room is not available. Please contact your advisor.'
WRONG = ('That passphrase was not accepted. After five failed attempts the link pauses for '
         '15 minutes.')


class RoomClosed(APIException):
    status_code, default_code = 401, 'room_closed'


def _usable(recipient):
    room = recipient.room
    return (not recipient.revoked_at and room.state == 'live' and room.owner.status == 'verified')


def _brand(room):
    o = room.owner
    return {'name': o.brand_name or o.firm, 'accent': o.brand_accent, 'contact': o.brand_contact}


class Unlock(OpenView):
    throttle_classes = [UnlockThrottle]

    def post(self, request):
        if not hasattr(request.data, 'get'):
            return Response({'detail': CLOSED}, status=404)
        token = str(request.data.get('token', ''))[:100]
        passphrase = str(request.data.get('passphrase', ''))[:100].strip().lower()
        device = str(request.data.get('device', ''))[:100]
        with transaction.atomic():
            r = Recipient.objects.select_for_update().filter(token_hash=sha256(token)).first()
            if not r or not _usable(r):
                return Response({'detail': CLOSED}, status=404)
            if r.locked_until and r.locked_until > timezone.now():
                return Response({'detail': WRONG}, status=403)
            if not check_password(passphrase, r.passphrase_hash):
                r.failed_attempts += 1
                if r.failed_attempts >= MAX_ATTEMPTS:
                    r.failed_attempts = 0
                    r.locked_until = timezone.now() + timedelta(minutes=15)
                r.save(update_fields=['failed_attempts', 'locked_until'])
                Engagement.objects.create(recipient=r, kind='bad_pass')
                return Response({'detail': WRONG}, status=403)
            r.failed_attempts, r.locked_until = 0, None
            r.save(update_fields=['failed_attempts', 'locked_until'])
            ViewerSession.objects.filter(recipient=r, expires_at__lt=timezone.now()).delete()
            secret = new_secret()
            accepted = r.acceptances.filter(text_sha256=sha256(r.room.nda_text)).exists()
            ViewerSession.objects.create(
                recipient=r, token_hash=sha256(secret), device_hash=sha256(f'{r.id}:{device}'),
                nda_accepted=False,
                expires_at=min(r.room.expires_at,
                               timezone.now() + timedelta(hours=VIEWER_SESSION_HOURS)))
            Engagement.objects.create(recipient=r, kind='open')
        # Terms are accepted again in each session: anyone holding the link and
        # passphrase must put their own name to them.
        return Response({'session': secret, 'brand': _brand(r.room), 'title': r.room.title,
                         'nda_text': r.room.nda_text, 'previously_accepted': accepted})


class ViewerView(OpenView):
    require_nda = True
    throttle_classes = [HeavyThrottle]

    def viewer(self, request):
        s = (ViewerSession.objects.select_related('recipient__room__owner')
             .filter(token_hash=sha256(request.headers.get('X-Room-Session', '')),
                     expires_at__gt=timezone.now()).first())
        if not s or not _usable(s.recipient):
            raise RoomClosed(CLOSED)
        if self.require_nda and not s.nda_accepted:
            raise PermissionDenied('Please accept the confidentiality terms first.')
        return s


class Accept(ViewerView):
    require_nda = False

    def post(self, request):
        s = self.viewer(request)
        if s.nda_accepted:
            return Response(status=204)
        name = str(request.data.get('full_name', '')).strip()[:120]
        if len(name) < 3 or request.data.get('agree') is not True:
            raise ValidationError('Type your full name and confirm that you agree.')
        NdaAcceptance.objects.create(recipient=s.recipient, typed_name=name,
                                     text_sha256=sha256(s.recipient.room.nda_text))
        s.nda_accepted = True
        s.save(update_fields=['nda_accepted'])
        Engagement.objects.create(recipient=s.recipient, kind='nda')
        return Response(status=204)


def _client_work(item):
    """Explicit allow-list. internal_notes and the inventory price can never leak from here."""
    w = item.work
    price = None
    if item.price_mode == 'shown':
        price = f'{item.price_currency} {item.price_amount:,.0f}'
    elif item.price_mode == 'on_request':
        price = 'Price on request'
    return {
        'item': item.id, 'artist_name': w.artist_name, 'title': w.title, 'year': w.year,
        'medium': w.medium, 'dimensions': w.dimensions, 'edition': w.edition, 'signature': w.signature,
        'description': w.description, 'provenance': w.provenance, 'exhibitions': w.exhibitions,
        'literature': w.literature, 'condition_summary': w.condition_summary,
        'condition_date': w.condition_date, 'condition_by': w.condition_by, 'price': price,
        'images': [{'id': str(i.id), 'width': i.width, 'height': i.height} for i in w.images.all()],
    }


class Content(ViewerView):
    def get(self, request):
        s = self.viewer(request)
        room = s.recipient.room
        items = room.items.select_related('work').prefetch_related('work__images')
        return Response({'brand': _brand(room), 'title': room.title, 'note': room.note,
                         'prepared_for': s.recipient.label, 'expires_at': room.expires_at,
                         'allow_dossier': room.allow_dossier,
                         'works': [_client_work(i) for i in items]})


class Image(ViewerView):
    def get(self, request, pk):
        s = self.viewer(request)
        image = get_object_or_404(WorkImage, pk=pk, work__room_items__room=s.recipient.room)
        mark = f'Private · {s.recipient.label}'
        return HttpResponse(images.render(image, 2000, watermark=mark), content_type='image/jpeg')


def _item(s, pk):
    try:
        return s.recipient.room.items.select_related('work').filter(pk=int(pk)).first()
    except (TypeError, ValueError, OverflowError):
        return None


class Beat(ViewerView):
    """
    The client reports which work is on screen. Time is measured by the server
    between beats and credited to the previously reported work.
    """

    def post(self, request):
        s = self.viewer(request)
        with transaction.atomic():
            s = ViewerSession.objects.select_for_update().get(pk=s.pk)
            now = timezone.now()
            if s.last_beat_at and s.last_beat_item_id:
                elapsed = (now - s.last_beat_at).total_seconds()
                if elapsed <= BEAT_STALE:
                    seconds = int(round(min(elapsed, BEAT_CAP)))
                    if seconds:
                        # One rolling row per session-minute keeps the table small.
                        row = Engagement.objects.filter(
                            recipient=s.recipient, kind='dwell', item_id=s.last_beat_item_id,
                            created_at__gt=now - timedelta(seconds=60)).first()
                        if row:
                            row.seconds += seconds
                            row.save(update_fields=['seconds'])
                        else:
                            Engagement.objects.create(recipient=s.recipient, kind='dwell',
                                                      item_id=s.last_beat_item_id, seconds=seconds)
            s.last_beat_at = now
            s.last_beat_item = _item(s, request.data.get('item')) if request.data.get('item') else None
            s.save(update_fields=['last_beat_at', 'last_beat_item'])
        return Response(status=204)


class Enquire(ViewerView):
    def post(self, request):
        s = self.viewer(request)
        item = _item(s, request.data.get('item'))
        if not item:
            raise ValidationError('Choose a work.')
        if s.recipient.events.filter(kind='enquiry',
                                     created_at__gt=timezone.now() - timedelta(hours=1)).count() >= 10:
            raise ValidationError('Your advisor has your messages and will be in touch.')
        Engagement.objects.create(recipient=s.recipient, kind='enquiry', item=item,
                                  message=str(request.data.get('message', '')).strip()[:500])
        return Response(status=204)


class Dossier(ViewerView):
    def post(self, request):
        s = self.viewer(request)
        room = s.recipient.room
        if not room.allow_dossier:
            raise PermissionDenied('Downloads are turned off for this room.')
        item = _item(s, request.data.get('item'))
        if not item:
            raise ValidationError('Choose a work.')
        if s.recipient.events.filter(kind='dossier',
                                     created_at__gt=timezone.now() - timedelta(hours=1)).count() >= 30:
            raise ValidationError('Download limit reached. Please try again later.')
        pdf = dossier.build(item.work, room.owner, s.recipient.label, _client_work(item)['price'])
        Engagement.objects.create(recipient=s.recipient, kind='dossier', item=item)
        return pdf_response(pdf, item.work)