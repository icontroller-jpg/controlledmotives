from collections import defaultdict
import os

from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.exceptions import PermissionDenied
from django.utils import timezone
from django.db.models import Q
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from .serializers import StoryViewerSerializer
import requests as http_requests
from django.shortcuts import get_object_or_404
from .models import Story, StoryView
from .serializers import StorySerializer, StoryUploadSerializer

# Shared Redis cache helpers (same module used by the profiles app).
from profiles.cache_utils import build_key, invalidate_namespace

User = get_user_model()

# Short TTL — stories expire on their own schedule and new ones can post
# at any time, so this cache exists to absorb repeated feed
# refreshes/polling within a small window, not to serve long-lived data.
STORY_FEED_TTL = 30

# Public (logged-out, edge-cached) feed — see StoryPublicFeedView below.
# True  -> logged-out visitors also see real users' active stories.
# False -> logged-out visitors only see the demo stories.
# Flip this if you don't want real users' stories visible without login.
PUBLIC_FEED_INCLUDE_REAL = True
PUBLIC_FEED_MAX_AGE = 30      # browsers
PUBLIC_FEED_S_MAXAGE = 60     # Cloudflare edge — short, so deleted/expired stories vanish quickly
PUBLIC_FEED_SWR = 120


class StoryListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    parser_classes     = [MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return StoryUploadSerializer
        return StorySerializer

    def get_queryset(self):
        # CHANGED — demo stories (is_demo=True) never expire.
        return Story.objects.filter(
            Q(expires_at__gt=timezone.now()) | Q(is_demo=True),
            is_active=True,
        ).select_related('user')

    def create(self, request, *args, **kwargs):
        serializer = StoryUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        story = serializer.save(user=request.user, is_active=True)
        invalidate_namespace("story_feed")
        return Response(
            StorySerializer(story, context={'request': request}).data,
            status=status.HTTP_201_CREATED
        )


class StoryViewersView(generics.ListAPIView):
    serializer_class = StoryViewerSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        story = get_object_or_404(Story, pk=self.kwargs['pk'], is_active=True)
        if story.user_id != self.request.user.id:
            raise PermissionDenied("Not your story.")
        return StoryView.objects.filter(story=story).select_related(
            'viewer', 'viewer__artist'
        ).order_by('-viewed_at')



class StoryDetailView(generics.RetrieveDestroyAPIView):
    serializer_class = StorySerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        return Story.objects.filter(is_active=True)

    def destroy(self, request, *args, **kwargs):
        story = self.get_object()
        if story.user != request.user:
            return Response({'error': 'Not your story'}, status=status.HTTP_403_FORBIDDEN)
        story.is_active = False
        story.save()
        invalidate_namespace("story_feed")
        return Response(status=status.HTTP_204_NO_CONTENT)


class StoryViewTrackView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        try:
            story = Story.objects.get(pk=pk, is_active=True)
            StoryView.objects.get_or_create(story=story, viewer=request.user)
            # CHANGED — return the live view count alongside the status.
            # StoriesViewer.jsx's ViewsPill previously had no way to
            # reflect a fresh view without waiting on the parent to
            # re-fetch and re-pass the whole `stories` array; it now
            # reads this field directly off the response and updates
            # instantly. StoryView.story has related_name='views', so
            # this is a straight reverse-relation count.
            return Response({'status': 'viewed', 'views_count': story.views.count()})
        except Story.DoesNotExist:
            return Response({'error': 'Story not found'}, status=status.HTTP_404_NOT_FOUND)


class MyStoriesView(generics.ListAPIView):
    serializer_class = StorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Story.objects.filter(
            user=self.request.user,
            is_active=True
        ).order_by('-created_at')


class StoryFeedView(generics.ListAPIView):
    """
    Split-cache pattern: the *shared* part of the feed (which stories
    exist, who posted them, avatars, media) is identical for every
    viewer and cached in Redis. The *per-viewer* part (viewed_by_me,
    has_unseen, ordering by "me first") is computed fresh on every
    request from a single batched query — never cached, since caching
    it globally would leak one user's viewed state to everyone else.
    """
    serializer_class = StorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # CHANGED — demo stories (is_demo=True) never expire.
        return Story.objects.filter(
            Q(expires_at__gt=timezone.now()) | Q(is_demo=True),
            is_active=True,
            # FIX: added 'user__artist' — without this, reading
            # user.artist.profile_picture below triggers one extra
            # query per distinct user in the feed (classic N+1).
        ).select_related('user', 'user__artist').order_by('-created_at')

    def _build_shared_feed(self, request):
        queryset = self.get_queryset()

        grouped = defaultdict(list)
        for story in queryset:
            grouped[story.user.id].append(story)

        shared_feed = []
        for user_id, stories in grouped.items():
            user = stories[0].user
            serialized = StorySerializer(
                stories, many=True, context={'request': request}
            ).data

            avatar = None
            if hasattr(user, 'artist') and user.artist.profile_picture:
                avatar = user.artist.profile_picture.url

            shared_feed.append({
                'user_id': user_id,
                'username': user.username,
                'avatar': avatar,
                # CHANGED — a user's group is "demo" when its stories are
                # seeded placeholders; used only to sort them after real
                # users in list() below.
                'is_demo': all(s.is_demo for s in stories),
                'stories': list(serialized),
            })

        return shared_feed

    def list(self, request, *args, **kwargs):
        cache_key = build_key("story_feed")
        shared_feed = cache.get(cache_key)

        if shared_feed is None:
            shared_feed = self._build_shared_feed(request)
            cache.set(cache_key, shared_feed, STORY_FEED_TTL)

        all_story_ids = [
            s['id'] for group in shared_feed for s in group['stories']
        ]
        viewed_ids = set(
            StoryView.objects.filter(
                viewer=request.user,
                story_id__in=all_story_ids,
            ).values_list('story_id', flat=True)
        )

        feed = []
        for group in shared_feed:
            stories_data = []
            for s in group['stories']:
                s = dict(s)
                s['viewed_by_me'] = s['id'] in viewed_ids
                stories_data.append(s)

            feed.append({
                'user_id': group['user_id'],
                'username': group['username'],
                'avatar': group['avatar'],
                # .get() so a feed cached before this change (no
                # is_demo key yet) still works until it expires.
                'is_demo': group.get('is_demo', False),
                'story_count': len(stories_data),
                'has_unseen': any(not s['viewed_by_me'] for s in stories_data),
                'stories': stories_data,
            })

        me_id = request.user.id
        # CHANGED — order: me, then real users, then demo users. Within
        # each tier, unseen first. Real stories therefore always come
        # before any demo placeholder, regardless of seen/unseen.
        feed.sort(key=lambda x: (
            x['user_id'] != me_id,
            x['is_demo'],
            not x['has_unseen'],
        ))

        return Response({
            "me":   me_id,
            "feed": feed,
        })


class StoryPublicFeedView(StoryFeedView):
    """
    Logged-out, edge-cacheable version of the feed: same shared data as
    StoryFeedView (and the same Redis cache key), with every per-viewer
    field removed — no viewed_by_me, no "me first" ordering, no user id.
    Because the response is identical for every visitor, Cloudflare can
    store it (see the Cache-Control / Vary handling below), so the stories
    row loads without waking the Render backend.

    Safety rules for anything served this way:
      * authentication_classes = [] — an expired/invalid JWT on the request
        must not turn a public read into a 401, and nothing about the
        caller may influence the body.
      * No Set-Cookie, and Vary is pinned to Accept-Encoding. Cloudflare
        refuses to cache responses with any other Vary value (DRF adds
        Vary: Accept, django-cors-headers adds Vary: Origin).
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def list(self, request, *args, **kwargs):
        cache_key = build_key("story_feed")
        shared_feed = cache.get(cache_key)

        if shared_feed is None:
            shared_feed = self._build_shared_feed(request)
            cache.set(cache_key, shared_feed, STORY_FEED_TTL)

        feed = []
        for group in shared_feed:
            is_demo = group.get('is_demo', False)
            if not is_demo and not PUBLIC_FEED_INCLUDE_REAL:
                continue

            stories_data = []
            for s in group['stories']:
                s = dict(s)
                s['viewed_by_me'] = False   # anonymous: nothing is "seen"
                stories_data.append(s)

            feed.append({
                'user_id': group['user_id'],
                'username': group['username'],
                'avatar': group['avatar'],
                'is_demo': is_demo,
                'story_count': len(stories_data),
                'has_unseen': True,
                'stories': stories_data,
            })

        # Real users first, demo accounts after. sort() is stable, so the
        # newest-first order from the queryset is kept inside each tier.
        feed.sort(key=lambda x: x['is_demo'])

        response = Response({"me": None, "feed": feed})
        response['Cache-Control'] = (
            f'public, max-age={PUBLIC_FEED_MAX_AGE}, s-maxage={PUBLIC_FEED_S_MAXAGE}, '
            f'stale-while-revalidate={PUBLIC_FEED_SWR}'
        )
        response['Vary'] = 'Accept-Encoding'
        return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def upload_story(request):
    """Upload a new story with optional music."""
    serializer = StoryUploadSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    story = serializer.save(user=request.user)
    invalidate_namespace("story_feed")
    return Response(
        StorySerializer(story, context={'request': request}).data,
        status=status.HTTP_201_CREATED
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mark_viewed(request, story_id):
    """Mark a story as viewed."""
    try:
        story = Story.objects.get(id=story_id, is_active=True)
    except Story.DoesNotExist:
        return Response({'error': 'Story not found'}, status=404)

    StoryView.objects.get_or_create(story=story, viewer=request.user)
    # CHANGED — same views_count addition as StoryViewTrackView.post()
    # above. api.js's markStoryViewed hits whichever of these two view
    # functions is actually wired up in urls.py, so both need to return
    # the same shape for StoriesViewer.jsx's optimistic-update code to
    # get real data instead of falling back to a +1 guess.
    return Response({'status': 'viewed', 'views_count': story.views.count()})


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_story(request, story_id):
    """Delete own story."""
    try:
        story = Story.objects.get(id=story_id, user=request.user)
    except Story.DoesNotExist:
        return Response({'error': 'Not found'}, status=404)

    story.delete()
    invalidate_namespace("story_feed")
    return Response(status=status.HTTP_204_NO_CONTENT)


# REMOVED: test_story_upload
#
# This was a debug echo endpoint with permission_classes([]) — meaning
# it was reachable by anyone, unauthenticated, and echoed back whatever
# form data/files were POSTed to it. That's a real exposure surface in
# production (arbitrary unauthenticated uploads processed and reflected
# back) with no upside once upload_story is confirmed working. If you
# still need a way to debug multipart parsing locally, gate it behind
# `if settings.DEBUG:` in urls.py rather than shipping it as a live
# public endpoint.


@api_view(['GET'])
@permission_classes([])          # public — no login needed
def itunes_search(request):
    """
    Proxy for iTunes Search API so the browser doesn't hit CORS issues.
    Usage: GET /api/itunes-search/?term=drake&genre=Hip-Hop
    """
    term  = request.query_params.get('term', '').strip()
    genre = request.query_params.get('genre', 'All')

    GENRE_HINTS = {
        'Hip-Hop':    'hip hop',
        'R&B':        'r&b soul',
        'Afrobeats':  'afrobeats',
        'Electronic': 'electronic dance',
        'Rock':       'rock',
        'Jazz':       'jazz',
        'Classical':  'classical',
        'Gospel':     'gospel',
        'Reggae':     'reggae',
    }

    if not term and genre != 'All':
        term = GENRE_HINTS.get(genre, genre)
    if not term:
        term = 'top hits'

    # Cache iTunes results too — it's an external API call on every
    # keystroke-driven search, and results for a given term/genre don't
    # change minute to minute.
    cache_key = build_key("story_media_search", source="itunes", term=term.lower())
    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached)

    params = {
        'term':     term,
        'media':    'music',
        'entity':   'song',
        'limit':    '15',
        'explicit': 'No',
    }

    try:
        resp = http_requests.get(
            'https://itunes.apple.com/search',
            params=params,
            timeout=8,
        )
        resp.raise_for_status()
        data = resp.json()
        cache.set(cache_key, data, 60 * 30)  # 30 min — track catalogs barely change
        return Response(data)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(['GET'])
@permission_classes([])          # public
def genius_search(request):
    """
    Proxy for Genius search so the token stays server-side.
    Usage: GET /api/genius-search/?q=drake+god%27s+plan
    """
    q     = request.query_params.get('q', '').strip()
    token = os.environ.get('GENIUS_TOKEN', '')

    if not q or not token:
        return Response({'url': None})

    cache_key = build_key("story_media_search", source="genius", q=q.lower())
    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached)

    try:
        resp = http_requests.get(
            'https://api.genius.com/search',
            params={'q': q},
            headers={'Authorization': f'Bearer {token}'},
            timeout=6,
        )
        resp.raise_for_status()
        data = resp.json()
        url  = data.get('response', {}).get('hits', [{}])[0].get('result', {}).get('url')
        payload = {'url': url}
        cache.set(cache_key, payload, 60 * 30)
        return Response(payload)
    except Exception:
        return Response({'url': None})