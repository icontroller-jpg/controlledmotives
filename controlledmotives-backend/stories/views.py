from collections import defaultdict
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser

from .models import Story, StoryView
from .serializers import StorySerializer, StoryUploadSerializer

User = get_user_model()

class StoryListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    parser_classes     = [MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return StoryUploadSerializer
        return StorySerializer

    def get_queryset(self):
        return Story.objects.filter(
            is_active=True,
            expires_at__gt=timezone.now()
        ).select_related('user')

    def create(self, request, *args, **kwargs):
        print("DATA:", request.data)   # ← keep this temporarily to confirm
        serializer = StoryUploadSerializer(data=request.data)
        if not serializer.is_valid():
            print("ERRORS:", serializer.errors)  # ← and this
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        story = serializer.save(user=request.user, is_active=True)
        return Response(
            StorySerializer(story, context={'request': request}).data,
            status=status.HTTP_201_CREATED
        )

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
        return Response(status=status.HTTP_204_NO_CONTENT)


class StoryViewTrackView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        try:
            story = Story.objects.get(pk=pk, is_active=True)
            StoryView.objects.get_or_create(story=story, viewer=request.user)
            return Response({'status': 'viewed'})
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
    serializer_class = StorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Story.objects.filter(
            is_active=True,
            expires_at__gt=timezone.now()
        ).select_related('user').order_by('-created_at')

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()

        # Group stories by user
        grouped = defaultdict(list)
        for story in queryset:
            grouped[story.user.id].append(story)

        # Pre-fetch all viewed story IDs in one query
        all_story_ids = [s.id for stories in grouped.values() for s in stories]
        viewed_ids = set(
            StoryView.objects.filter(
                viewer=request.user,
                story_id__in=all_story_ids,
            ).values_list('story_id', flat=True)
        )

        feed = []
        for user_id, stories in grouped.items():
            user = stories[0].user

            serialized = StorySerializer(
                stories,
                many=True,
                context={'request': request}
            ).data

            # Override with pre-fetched viewed_ids (single DB hit)
            for s in serialized:
                s['viewed_by_me'] = s['id'] in viewed_ids

            # ── Avatar: pull from Artist profile if available ──
            avatar = None
            try:
                if hasattr(user, 'artist') and user.artist.profile_picture:
                    avatar = user.artist.profile_picture.url
            except Exception:
                pass

            feed.append({
                'user_id':    user_id,
                'username':   user.username,
                'avatar':     avatar,           # ← only addition
                'story_count': len(stories),
                'has_unseen': any(s['id'] not in viewed_ids for s in serialized),
                'stories':    list(serialized),
            })

        # Own stories first, then unseen, then rest
        me_id = request.user.id
        feed.sort(key=lambda x: (
            x['user_id'] != me_id,
            not x['has_unseen'],
        ))

        return Response({
            "me":   me_id,
            "feed": feed,
        })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def upload_story(request):
    """Upload a new story with optional music."""
    print("REQUEST DATA:", request.data)
    serializer = StoryUploadSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    print("ERRORS:", serializer.errors)

    story = serializer.save(user=request.user)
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
    return Response({'status': 'viewed'})


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_story(request, story_id):
    """Delete own story."""
    try:
        story = Story.objects.get(id=story_id, user=request.user)
    except Story.DoesNotExist:
        return Response({'error': 'Not found'}, status=404)

    story.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)

@api_view(['POST'])
@permission_classes([])
@parser_classes([MultiPartParser, FormParser])
def test_story_upload(request):
    print("DATA:", request.data)
    print("FILES:", request.FILES)
    return Response({"received": dict(request.data)})



import requests as http_requests  # pip install requests  (already in most Django projects)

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
        return Response(resp.json())
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(['GET'])
@permission_classes([])          # public
def genius_search(request):
    """
    Proxy for Genius search so the token stays server-side.
    Usage: GET /api/genius-search/?q=drake+god%27s+plan
    """
    import os
    q     = request.query_params.get('q', '').strip()
    token = os.environ.get('GENIUS_TOKEN', '')

    if not q or not token:
        return Response({'url': None})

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
        return Response({'url': url})
    except Exception:
        return Response({'url': None})
