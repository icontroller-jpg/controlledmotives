"""Advisor-facing endpoints. Every object lookup is scoped to request.user."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from . import deals, dossier, images, vault
from .models import (Engagement, Invitation, Member, Recipient, RoomItem, ViewingRoom, WhisperIntro,
                     Work, WorkImage)
from .security import (AuthThrottle, DeskView, IsMember, OpenView, audit, issue_member_session,
                       link_token, new_passphrase, new_secret, sha256)
from .serializers import MemberSerializer, RedeemSerializer, RoomCreateSerializer, WorkSerializer
from .storage import private_storage
from .views_whisper import match_summary

MAX_IMAGES = 8
_DUMMY_HASH = None


def _dummy_hash():
    global _DUMMY_HASH
    _DUMMY_HASH = _DUMMY_HASH or make_password('timing-equaliser')
    return _DUMMY_HASH


# ── Access ────────────────────────────────────────────────────────────────

class Redeem(OpenView):
    throttle_classes = [AuthThrottle]

    def post(self, request):
        s = RedeemSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        refusal = ValidationError('That invitation is not valid for this email address.')
        with transaction.atomic():
            invite = (Invitation.objects.select_for_update()
                      .filter(code_hash=sha256(d['code'].strip()), redeemed_at__isnull=True,
                              expires_at__gt=timezone.now()).first())
            if not invite or invite.email.lower() != d['email'].lower():
                raise refusal
            try:
                member = Member.objects.create(
                    email=d['email'].lower(), password=make_password(d['password']),
                    full_name=d['full_name'], firm=d['firm'], role=invite.role)
            except IntegrityError:
                raise refusal
            invite.redeemed_by, invite.redeemed_at = member, timezone.now()
            invite.save(update_fields=['redeemed_by', 'redeemed_at'])
        audit(member, 'member.redeemed')
        return Response({'token': issue_member_session(member), 'member': MemberSerializer(member).data},
                        status=201)


class Login(OpenView):
    throttle_classes = [AuthThrottle]

    def post(self, request):
        if not isinstance(request.data, dict) and not hasattr(request.data, 'get'):
            return Response({'detail': 'Invalid request.'}, status=400)
        email = str(request.data.get('email', '')).strip().lower()
        password = str(request.data.get('password', ''))[:128]
        refused = Response({'detail': 'Email or password not recognised. After five failed attempts an '
                                      'account pauses for 15 minutes.'}, status=400)
        with transaction.atomic():
            member = Member.objects.select_for_update().filter(email=email).first()
            if not member:
                check_password(password, _dummy_hash())
                return refused
            if member.locked_until and member.locked_until > timezone.now():
                check_password(password, _dummy_hash())
                return refused
            if not check_password(password, member.password) or member.status == 'suspended':
                member.failed_logins += 1
                if member.failed_logins >= 5:
                    member.failed_logins = 0
                    member.locked_until = timezone.now() + timedelta(minutes=15)
                member.save(update_fields=['failed_logins', 'locked_until'])
                return refused
            member.failed_logins, member.locked_until = 0, None
            member.save(update_fields=['failed_logins', 'locked_until'])
        audit(member, 'member.login')
        return Response({'token': issue_member_session(member), 'member': MemberSerializer(member).data})


class Logout(DeskView):
    permission_classes = [IsMember]

    def post(self, request):
        request.auth.delete()
        return Response(status=204)


class Me(DeskView):
    permission_classes = [IsMember]

    def get(self, request):
        return Response(MemberSerializer(request.user).data)

    def patch(self, request):
        s = MemberSerializer(request.user, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


# ── Works ─────────────────────────────────────────────────────────────────

def _work(request, pk):
    return get_object_or_404(Work, pk=pk, owner=request.user)


class Works(DeskView):
    def get(self, request):
        qs = request.user.works.filter(archived=False).prefetch_related('images')
        return Response(WorkSerializer(qs, many=True).data)

    def post(self, request):
        s = WorkSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        work = s.save(owner=request.user)
        audit(request.user, 'work.created', work.id)
        return Response(WorkSerializer(work).data, status=201)


class WorkDetail(DeskView):
    def get(self, request, pk):
        return Response(WorkSerializer(_work(request, pk)).data)

    def patch(self, request, pk):
        s = WorkSerializer(_work(request, pk), data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        work = s.save()
        audit(request.user, 'work.updated', work.id)
        return Response(WorkSerializer(work).data)

    def delete(self, request, pk):
        """Archive. A work shown in a room stays in that room until the room ends or is revoked."""
        work = _work(request, pk)
        work.archived = True
        work.save(update_fields=['archived', 'updated_at'])
        audit(request.user, 'work.archived', work.id)
        return Response(status=204)


class WorkImages(DeskView):
    parser_classes = [MultiPartParser]

    def post(self, request, pk):
        work = _work(request, pk)
        upload = request.FILES.get('image')
        if not upload:
            raise ValidationError('Choose an image to upload.')
        if work.images.count() >= MAX_IMAGES:
            raise ValidationError(f'A work can hold {MAX_IMAGES} images.')
        path, w, h = images.ingest(upload, work)
        WorkImage.objects.create(work=work, path=path, width=w, height=h)
        work.save(update_fields=['updated_at'])
        return Response(WorkSerializer(work).data, status=201)


class WorkImageDetail(DeskView):
    def get(self, request, pk):
        image = get_object_or_404(WorkImage, pk=pk, work__owner=request.user)
        edge = 600 if request.query_params.get('size') == 'thumb' else 2400
        return HttpResponse(images.render(image, max_edge=edge), content_type='image/jpeg')

    def delete(self, request, pk):
        image = get_object_or_404(WorkImage, pk=pk, work__owner=request.user)
        path = image.path
        image.delete()
        private_storage().delete(path)
        return Response(status=204)


def pdf_response(data, work):
    safe = ''.join(c if c.isascii() and c.isalnum() else '-' for c in f'{work.artist_name}-{work.title}')
    r = HttpResponse(data, content_type='application/pdf')
    r['Content-Disposition'] = f'attachment; filename="{safe[:80]}.pdf"'
    return r


class WorkDossier(DeskView):
    def post(self, request, pk):
        work = _work(request, pk)
        prepared_for = str(request.data.get('prepared_for', '')).strip()[:80] or 'Private recipient'
        mode = request.data.get('price_mode', 'hidden')
        price = None
        if mode == 'on_request':
            price = 'Price on request'
        elif mode == 'shown':
            if work.price_amount is None:
                raise ValidationError('Record a price on the work first.')
            price = f'{work.price_currency} {work.price_amount:,.0f}'
        audit(request.user, 'dossier.generated', work.id)
        return pdf_response(dossier.build(work, request.user, prepared_for, price), work)


# ── Viewing rooms ─────────────────────────────────────────────────────────

def _room(request, pk):
    return get_object_or_404(ViewingRoom, pk=pk, owner=request.user)


def _new_recipient(room, label):
    r = Recipient(room=room, label=label.strip(), link_nonce=new_secret()[:32])
    passphrase = new_passphrase()
    r.passphrase_hash = make_password(passphrase)
    r.token_hash = sha256(link_token(r.id, r.link_nonce))
    r.save()
    return r, passphrase


def _invite_payload(r, passphrase):
    return {'id': str(r.id), 'label': r.label, 'link_token': link_token(r.id, r.link_nonce),
            'passphrase': passphrase}


def recipient_stats(recipient):
    events = recipient.events.all()
    sessions = recipient.sessions.all()
    dwell = {}
    for e in events:
        if e.kind == 'dwell' and e.item_id:
            dwell[e.item_id] = dwell.get(e.item_id, 0) + e.seconds
    kinds = [e.kind for e in events]
    stamps = [e.created_at for e in events if e.kind != 'bad_pass']
    return {
        'id': str(recipient.id), 'label': recipient.label,
        'revoked': bool(recipient.revoked_at),
        'link_token': link_token(recipient.id, recipient.link_nonce),
        'opens': kinds.count('open'),
        'browsers': len({s.device_hash for s in sessions}),
        'accepted_by': sorted({a.typed_name for a in recipient.acceptances.all()}),
        'first_seen': min(stamps, default=None), 'last_seen': max(stamps, default=None),
        'total_seconds': sum(dwell.values()),
        'seconds_by_item': {str(k): v for k, v in dwell.items()},
        'downloads': kinds.count('dossier'), 'failed_passphrases': kinds.count('bad_pass'),
        'enquiries': [{'id': e.id, 'item': e.item_id, 'message': e.message, 'at': e.created_at,
                       'handled': bool(e.handled_at)} for e in events if e.kind == 'enquiry'],
    }


def room_summary(room):
    return {'id': str(room.id), 'title': room.title, 'state': room.state, 'expires_at': room.expires_at,
            'created_at': room.created_at, 'work_count': len(room.items.all()),
            'recipient_count': len(room.recipients.all())}


class Rooms(DeskView):
    def get(self, request):
        qs = request.user.rooms.prefetch_related('items', 'recipients')
        return Response([room_summary(r) for r in qs])

    def post(self, request):
        s = RoomCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        works = {w.id: w for w in request.user.works.filter(
            archived=False, id__in=[i['work'] for i in d['items']])}
        if len(works) != len(d['items']):
            raise ValidationError('A selected work is not in your inventory.')
        with transaction.atomic():
            room = ViewingRoom.objects.create(
                owner=request.user, title=d['title'], note=d['note'], nda_text=d['nda_text'],
                allow_dossier=d['allow_dossier'], expires_at=s.expiry())
            for n, i in enumerate(d['items']):
                shown = i['price_mode'] == 'shown'
                RoomItem.objects.create(
                    room=room, work=works[i['work']], position=n, price_mode=i['price_mode'],
                    price_amount=i.get('price_amount') if shown else None,
                    price_currency=i['price_currency'].upper())
            invites = [_invite_payload(*_new_recipient(room, label)) for label in d['recipients']]
        audit(request.user, 'room.created', room.id)
        return Response({'id': str(room.id), 'invites': invites}, status=201)


class RoomDetail(DeskView):
    def get(self, request, pk):
        room = _room(request, pk)
        recipients = room.recipients.prefetch_related('events', 'sessions', 'acceptances')
        return Response({
            **room_summary(room), 'note': room.note, 'allow_dossier': room.allow_dossier,
            'items': [{'id': i.id, 'work_id': str(i.work_id), 'artist_name': i.work.artist_name,
                       'title': i.work.title, 'price_mode': i.price_mode, 'price_amount': i.price_amount,
                       'price_currency': i.price_currency}
                      for i in room.items.select_related('work')],
            'recipients': [recipient_stats(r) for r in recipients]})


class RoomAction(DeskView):
    def post(self, request, pk, action):
        room = _room(request, pk)
        if action == 'revoke':
            room.revoked_at = room.revoked_at or timezone.now()
            room.save(update_fields=['revoked_at'])
            payload = {}
        elif action == 'extend':
            if room.revoked_at:
                raise ValidationError('A revoked room cannot be reopened.')
            new_expiry = max(room.expires_at, timezone.now()) + timedelta(days=7)
            room.expires_at = min(new_expiry, timezone.now() + timedelta(days=90))
            room.save(update_fields=['expires_at'])
            payload = {}
        elif action == 'add-work':
            if room.revoked_at:
                raise ValidationError('A revoked room cannot be changed.')
            work = get_object_or_404(request.user.works, pk=request.data.get('work'), archived=False)
            if room.items.count() >= 60:
                raise ValidationError('A room can hold up to 60 works.')
            if room.items.filter(work=work).exists():
                raise ValidationError('That work is already in this room.')
            mode = request.data.get('price_mode', 'on_request')
            if mode not in ('hidden', 'on_request', 'shown'):
                raise ValidationError('Choose how the price is shown.')
            amount = None
            if mode == 'shown':
                try:
                    amount = Decimal(str(request.data.get('price_amount')))
                except (InvalidOperation, TypeError):
                    raise ValidationError('Enter the price to show.')
                if amount < 0:
                    raise ValidationError('Enter the price to show.')
            last = room.items.order_by('-position').first()
            RoomItem.objects.create(
                room=room, work=work, position=(last.position + 1) if last else 0,
                price_mode=mode, price_amount=amount,
                price_currency=str(request.data.get('price_currency') or work.price_currency or 'USD')[:3].upper())
            payload = {}
        elif action == 'remove-work':
            if room.revoked_at:
                raise ValidationError('A revoked room cannot be changed.')
            item = get_object_or_404(room.items, pk=request.data.get('item'))
            if room.items.count() <= 1:
                raise ValidationError('A room needs at least one work. Revoke the room instead.')
            item.delete()
            payload = {}
        elif action == 'recipients':
            label = str(request.data.get('label', '')).strip()[:120]
            if not label:
                raise ValidationError('Name the person this link is for.')
            if room.state != 'live' or room.recipients.count() >= 20:
                raise ValidationError('This room cannot take another recipient.')
            payload = _invite_payload(*_new_recipient(room, label))
        else:
            return Response(status=404)
        audit(request.user, f'room.{action}', room.id)
        return Response(payload)


class RecipientAction(DeskView):
    def post(self, request, pk, action):
        r = get_object_or_404(Recipient, pk=pk, room__owner=request.user)
        if action == 'revoke':
            r.revoked_at = r.revoked_at or timezone.now()
            r.save(update_fields=['revoked_at'])
            r.sessions.update(expires_at=timezone.now())
            payload = {}
        elif action == 'reset':
            if r.revoked_at:
                raise ValidationError('This link was revoked. Add the person again.')
            passphrase = new_passphrase()
            r.link_nonce = new_secret()[:32]
            r.token_hash = sha256(link_token(r.id, r.link_nonce))
            r.passphrase_hash = make_password(passphrase)
            r.failed_attempts, r.locked_until = 0, None
            r.save()
            r.sessions.update(expires_at=timezone.now())
            payload = _invite_payload(r, passphrase)
        else:
            return Response(status=404)
        audit(request.user, f'recipient.{action}', r.id)
        return Response(payload)


class EnquiryHandled(DeskView):
    def post(self, request, pk):
        e = get_object_or_404(Engagement, pk=pk, kind='enquiry', recipient__room__owner=request.user)
        e.handled_at = e.handled_at or timezone.now()
        e.save(update_fields=['handled_at'])
        return Response(status=204)


# ── Today ─────────────────────────────────────────────────────────────────

class Today(DeskView):
    """What needs the advisor now, most urgent first."""

    def get(self, request):
        me, now = request.user, timezone.now()
        items = []

        def add(rank, kind, title, detail, room=None, at=None):
            items.append({'rank': rank, 'kind': kind, 'title': title, 'detail': detail,
                          'room': str(room) if room else None, 'at': at})

        for e in (Engagement.objects.filter(kind='enquiry', handled_at__isnull=True,
                                            recipient__room__owner=me)
                  .select_related('recipient__room', 'item__work')):
            add(0, 'enquiry', f'{e.recipient.label} asked about {e.item.work.title}',
                e.message or 'No message left.', e.recipient.room_id, e.created_at)

        for i in WhisperIntro.objects.filter(post__author=me, status='pending',
                                             post__closed_at__isnull=True,
                                             post__expires_at__gt=now).select_related('post'):
            add(1, 'intro', f'Introduction request on your {i.post.get_kind_display().lower()} post',
                i.post.artist_name, at=i.created_at)

        live = (me.rooms.filter(revoked_at__isnull=True, expires_at__gt=now)
                .prefetch_related('recipients__events', 'recipients__sessions'))
        for room in live:
            for r in room.recipients.all():
                if r.revoked_at:
                    continue
                events = list(r.events.all())
                browsers = len({s.device_hash for s in r.sessions.all()})
                if browsers > 1:
                    add(2, 'forward', f'{r.label}’s link was opened in {browsers} browsers',
                        'Could be a second device, or the link and passphrase were shared.', room.id)
                recent = [e for e in events if e.kind == 'dwell' and e.created_at > now - timedelta(days=3)]
                if recent:
                    seconds = sum(e.seconds for e in recent)
                    if seconds >= 30:
                        add(3, 'interest', f'{r.label} has been viewing',
                            f'{seconds // 60}m {seconds % 60:02d}s in the last 3 days · {room.title}',
                            room.id, max(e.created_at for e in recent))
                if not any(e.kind == 'open' for e in events) and r.created_at < now - timedelta(days=2):
                    add(5, 'unopened', f'{r.label} has not opened the room', room.title, room.id)
            if room.expires_at < now + timedelta(days=2):
                add(4, 'expiring', f'“{room.title}” closes soon', 'Extend it if the conversation is live.',
                    room.id, room.expires_at)

        for m in match_summary(me):
            add(3, 'match', f'{m["count"]} possible Whisper match(es) for {m["artist_name"]}',
                'Opposite-side interest in a nearby price band.')

        items.extend(vault.attention_for(me))
        items.extend(deals.attention_for(me))
        items.sort(key=lambda x: x['rank'])
        totals = Engagement.objects.filter(recipient__room__owner=me, kind='dwell').aggregate(s=Sum('seconds'))
        return Response({
            'attention': items,
            'counts': {'works': me.works.filter(archived=False).count(), 'live_rooms': len(live),
                       'viewing_minutes': (totals['s'] or 0) // 60}})