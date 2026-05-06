from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from .profile_serializers import (
    ProfileMeSerializer,
    ProfileUpdateSerializer,
    ChangeEmailSerializer,
    ChangePasswordSerializer,
)


class ProfileMeView(APIView):
    """
    GET /api/profile/me/
    Returns the current user's full profile data for the edit form.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = ProfileMeSerializer(
            request.user,
            context={'request': request}
        )
        return Response(serializer.data)


class ProfileUpdateView(APIView):
    """
    PATCH /api/profile/update/
    Accepts multipart/form-data (handles profile picture uploads).
    Updates CustomUser + Artist + Profile in one request.
    """
    permission_classes = [IsAuthenticated]
    parser_classes     = [MultiPartParser, FormParser, JSONParser]

    def patch(self, request):
        serializer = ProfileUpdateSerializer(
            data=request.data,
            context={'request': request}
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()

        # Return the updated profile so the frontend can sync
        response_serializer = ProfileMeSerializer(
            user,
            context={'request': request}
        )
        return Response(response_serializer.data)


class ChangeEmailView(APIView):
    """
    POST /api/profile/change-email/
    Body: { "email": "new@email.com" }
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangeEmailSerializer(
            data=request.data,
            context={'request': request}
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        serializer.save()
        return Response({'detail': 'Email updated successfully.'})


class ChangePasswordView(APIView):
    """
    POST /api/profile/change-password/
    Body: { "old_password": "...", "new_password": "..." }
    Invalidates existing tokens — frontend should re-login after this.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={'request': request}
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        serializer.save()
        return Response({'detail': 'Password updated. Please log in again.'})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def saved_artworks(request):
    saved = SavedArtwork.objects.filter(user=request.user)
    artwork_ids = [s.artwork_id for s in saved]
    return Response({'saved_ids': artwork_ids})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def toggle_save_artwork(request, artwork_id):
    existing = SavedArtwork.objects.filter(user=request.user, artwork_id=str(artwork_id)).first()
    if existing:
        existing.delete()
        return Response({'saved': False})
    SavedArtwork.objects.create(user=request.user, artwork_id=str(artwork_id))
    return Response({'saved': True})