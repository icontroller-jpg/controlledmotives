"""Anonymous matching board. Author identity is released only on mutual acceptance."""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import BANDS, CATEGORIES, REGIONS, WhisperIntro, WhisperPost
from .security import DeskView, artist_key, audit, has_contact_details
from .serializers import WhisperSerializer

MAX_OPEN_POSTS = 10
MAX_INTROS_PER_DAY = 5


def open_posts():
    return WhisperPost.objects.filter(closed_at__isnull=True, expires_at__gt=timezone.now(),
                                      author__status='verified')


def matches_for(post):
    n = int(post.band[1])
    qs = (open_posts().exclude(author=post.author)
          .filter(artist_key=post.artist_key, category=post.category,
                  kind='ats' if post.kind == 'wtb' else 'wtb',
                  band__in=[f'b{x}' for x in (n - 1, n, n + 1)]))
    out = []
    for other in qs:
        a, b, c, d = post.year_from, post.year_to, other.year_from, other.year_to
        if (b or a or 9999) < (c or d or 0) or (d or c or 9999) < (a or b or 0):
            continue
        out.append(other)
    return out


def match_summary(member):
    out = []
    for post in open_posts().filter(author=member):
        known = set(WhisperIntro.objects.filter(sender=member).values_list('post_id', flat=True))
        fresh = [m for m in matches_for(post) if m.id not in known]
        if fresh:
            out.append({'artist_name': post.artist_name, 'count': len(fresh)})
    return out


def public_post(p):
    """What other members see: no author, no author-derived handle, day-level date only."""
    return {'id': str(p.id), 'kind': p.kind, 'artist_name': p.artist_name,
            'category': p.get_category_display(), 'year_from': p.year_from, 'year_to': p.year_to,
            'band': p.get_band_display(), 'region': p.get_region_display(), 'note': p.note,
            'posted_on': p.created_at.date()}


def identity(m):
    return {'full_name': m.full_name, 'firm': m.firm, 'role': m.get_role_display(), 'email': m.email}


class Board(DeskView):
    def get(self, request):
        me = request.user
        sent = {i.post_id: i for i in me.intros_sent.all()}
        mine = []
        for p in me.whispers.filter(closed_at__isnull=True, expires_at__gt=timezone.now()):
            mine.append({**public_post(p), 'expires_at': p.expires_at,
                         'matches': [str(m.id) for m in matches_for(p)],
                         'intros': [{'id': i.id, 'message': i.message, 'status': i.status,
                                     'counterparty': identity(i.sender) if i.status == 'accepted' else None}
                                    for i in p.intros.select_related('sender')]})
        board = [{**public_post(p), 'requested': sent[p.id].status if p.id in sent else None}
                 for p in open_posts().exclude(author=me)[:200]]
        connections = [{'post': public_post(i.post), 'counterparty': identity(i.post.author)}
                       for i in me.intros_sent.filter(status='accepted').select_related('post__author')]
        return Response({'board': board, 'mine': mine, 'connections': connections,
                         'choices': {'bands': BANDS, 'categories': CATEGORIES, 'regions': REGIONS}})

    def post(self, request):
        s = WhisperSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if open_posts().filter(author=request.user).count() >= MAX_OPEN_POSTS:
            raise ValidationError(f'You can keep {MAX_OPEN_POSTS} posts open. Close one first.')
        key = artist_key(s.validated_data['artist_name'])
        if not key:
            raise ValidationError('Enter the artist’s name.')
        post = s.save(author=request.user, artist_key=key)
        audit(request.user, 'whisper.posted', post.id)
        return Response(public_post(post), status=201)


class ClosePost(DeskView):
    def post(self, request, pk):
        post = get_object_or_404(WhisperPost, pk=pk, author=request.user)
        post.closed_at = post.closed_at or timezone.now()
        post.save(update_fields=['closed_at'])
        audit(request.user, 'whisper.closed', post.id)
        return Response(status=204)


class RequestIntro(DeskView):
    def post(self, request, pk):
        post = get_object_or_404(open_posts().exclude(author=request.user), pk=pk)
        message = str(request.data.get('message', '')).strip()[:500]
        if not message:
            raise ValidationError('Say briefly why this is relevant.')
        if has_contact_details(message):
            raise ValidationError('Remove contact details. Identities are exchanged if accepted.')
        if request.user.intros_sent.filter(
                created_at__gt=timezone.now() - timedelta(days=1)).count() >= MAX_INTROS_PER_DAY:
            raise ValidationError('Daily introduction limit reached.')
        try:
            with transaction.atomic():
                WhisperIntro.objects.create(post=post, sender=request.user, message=message)
        except IntegrityError:
            raise ValidationError('You have already asked about this post.')
        audit(request.user, 'whisper.intro_requested', post.id)
        return Response(status=201)


class DecideIntro(DeskView):
    def post(self, request, pk, decision):
        if decision not in ('accept', 'decline'):
            return Response(status=404)
        with transaction.atomic():
            intro = get_object_or_404(WhisperIntro.objects.select_for_update(), pk=pk,
                                      post__author=request.user)
            if intro.status != 'pending':
                raise ValidationError('This request has already been answered.')
            if intro.sender.status != 'verified':
                raise ValidationError('That member is no longer verified.')
            intro.status = 'accepted' if decision == 'accept' else 'declined'
            intro.decided_at = timezone.now()
            intro.save(update_fields=['status', 'decided_at'])
        audit(request.user, f'whisper.intro_{intro.status}', intro.id)
        return Response(status=204)