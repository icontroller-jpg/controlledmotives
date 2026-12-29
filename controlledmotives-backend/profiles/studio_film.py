"""The artist's studio film: one short film per artist, shown in "In the studio" on their profile.

Stored on the existing AestheticMoment row (one per user), so no migration is needed.
Reading is public; uploading and removing are limited to the artist's own film.
"""
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AestheticMoment
from .serializers import get_file_url

MAX_BYTES = 80 * 1024 * 1024
MAX_CAPTION = 200
EXTENSIONS = ('.mp4', '.mov', '.m4v', '.webm')


def _looks_like_video(f):
    """Check the file's own first bytes, not the name or the browser's claim."""
    head = f.read(12)
    f.seek(0)
    mp4_family = head[4:8] == b'ftyp'              # mp4, m4v, mov
    webm = head[:4] == b'\x1a\x45\xdf\xa3'         # webm / matroska
    return mp4_family or webm


def _film(m, request):
    return {'video_url': get_file_url(m.video, request), 'caption': m.caption or '',
            'uploaded_at': m.created_at}


class StudioFilmRead(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, username):
        m = (AestheticMoment.objects.filter(user__username=username).exclude(video='')
             .exclude(video__isnull=True).first())
        return Response({'film': _film(m, request) if m else None})


class StudioFilm(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        u = request.user
        if getattr(u, 'user_type', 'artist') != 'artist':
            return Response({'detail': 'Only artists can add a studio film.'}, status=403)
        f = request.FILES.get('video')
        if not f:
            return Response({'detail': 'Choose a video file.'}, status=400)
        if not f.name.lower().endswith(EXTENSIONS):
            return Response({'detail': 'Use an MP4, MOV or WebM file.'}, status=400)
        if f.size > MAX_BYTES:
            return Response({'detail': 'The film must be under 80 MB. Export a shorter or lighter version.'}, status=400)
        if not _looks_like_video(f):
            return Response({'detail': 'That file is not a readable MP4, MOV or WebM video.'}, status=400)
        caption = (request.data.get('caption') or '').strip()[:MAX_CAPTION]
        m, _ = AestheticMoment.objects.get_or_create(user=u, defaults={'caption': ''})
        if m.video:
            m.video.delete(save=False)           # replace, never accumulate old files
        m.video = f
        m.caption = caption
        m.save()
        return Response({'film': _film(m, request)}, status=201)

    def delete(self, request):
        m = AestheticMoment.objects.filter(user=request.user).first()
        if m and m.video:
            m.video.delete(save=False)
            m.video = None
            m.save()
        return Response(status=204)