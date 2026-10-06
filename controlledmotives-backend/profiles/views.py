from rest_framework import serializers, viewsets
from .models import (
    Artwork, FineArt, Artist, ThriftStoreItem, Painting, DrawingArtwork, AbstractArtwork,
    AestheticMoment, Notification, SubscriptionPlan, BlockchainWallet,
    EthereumTransaction, Post, Like, Feedback, CinematographyGallery, PhotographyContent,
    ArtGallery, ArtCategory, Profile, ConceptualMixedMedia, FashionArt, VirtualInteractiveArt,
    ExhibitionPlan, UserSubscription, PostImage, Follow, SavedArtwork, CustomUser, GalleryArtist, Deposit, FiatWallet
)
from .cache_utils import build_key, TTL, invalidate_namespace
from rest_framework.permissions import IsAuthenticatedOrReadOnly, IsAuthenticated, AllowAny
from rest_framework.filters import SearchFilter, OrderingFilter
from django_filters.rest_framework import DjangoFilterBackend
from django.http import JsonResponse, HttpResponse
from rest_framework.throttling import UserRateThrottle
from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_exempt
import requests
from paynow import Paynow
from xml.etree.ElementTree import ParseError as XMLParseError
from rest_framework.generics import ListAPIView
from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from rest_framework.decorators import api_view, permission_classes, action, throttle_classes
from .serializers import (
    ArtworkSerializer, FineArtSerializer, ThriftStoreItemSerializer, PaintingSerializer,
    DrawingArtworkSerializer, NotificationSerializer, SubscriptionPlanSerializer,
    EthereumTransactionSerializer, PostSerializer, AestheticMomentSerializer,
    CinematographyGallerySerializer, PhotographyContentSerializer, ArtGallerySerializer,
    ArtCategorySerializer, ConceptualMixedMediaSerializer, FashionArtSerializer,
    VirtualInteractiveArtSerializer, ArtistSerializer, CustomUserSerializer, get_file_url
)
from wallet.models import PurchaseAttemptLog
from decimal import Decimal
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate, get_user_model
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from django.db.models import Q
from rest_framework.pagination import PageNumberPagination
from rest_framework.mixins import ListModelMixin, CreateModelMixin
from rest_framework.viewsets import GenericViewSet
from django.views.generic import View
import stripe
from django.utils.http import (
    urlsafe_base64_encode,
    urlsafe_base64_decode,
)

from django.utils.encoding import (
    force_bytes,
    force_str,
)
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from web3 import Web3
import os
import json
import hmac
import hashlib
import base64
import random
import time
import traceback
import requests as pyrequests
from urllib.parse import urlencode, quote
from django.utils import timezone
from datetime import timedelta
from random import choices
from django.core.cache import cache


def _edge_cacheable(response, max_age=30, swr=120):
    # CHANGED — lets Cloudflare cache this response at the edge and, once
    # it expires, keep serving the stale copy for up to `swr` more seconds
    # while it quietly re-fetches from this backend in the background.
    # That's what makes the home feed / gallery load instantly for every
    # visitor even while the backend is cold-starting, not just repeat
    # visitors on the same browser (that's what offlineCache.js on the
    # frontend covers instead). Only ever call this on responses that are
    # genuinely public and carry no per-user data or Set-Cookie.
    response['Cache-Control'] = f'public, max-age={max_age}, stale-while-revalidate={swr}'
    # CHANGED — django-cors-headers adds "Vary: Origin" and DRF's content
    # negotiation adds "Vary: Accept" to every response. Cloudflare treats
    # ANY Vary value other than Accept-Encoding as a signal the response is
    # dynamic and refuses to cache it at the edge, full stop — that's why
    # cf-cache-status showed DYNAMIC even with Cache-Control set correctly.
    # Both endpoints this wraps return the same public JSON for every
    # origin and every Accept header a real client sends, so dropping Vary
    # here is safe. Keep Accept-Encoding so Cloudflare still serves
    # gzip/br correctly to clients that support it.
    response['Vary'] = 'Accept-Encoding'
    return response
from rest_framework_simplejwt.views import TokenObtainPairView
from .serializers import EmailOrUsernameTokenObtainPairSerializer
from .emails import send_welcome_email, send_payment_status_email
from .signals import _ensure_wallet
from .bloom import add_username, might_contain
from .minting import pin_image_to_ipfs, pin_metadata_to_ipfs, create_lazy_voucher
from .limits import can_post
from .notifications import notify_flower, notify_follow
from .task import load_catalogue, start_ingestion_thread, _JOB, _JOB_LOCK
from .throttles import (
    LoginIPThrottle,
    LoginIdentityThrottle,
    SignupIPThrottle,
    GoogleAuthIPThrottle,
    PasswordResetThrottle,
)

import json
from django.db import transaction as db_transaction

from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
from django.core.exceptions import ObjectDoesNotExist


class SafeTokenRefreshView(TokenRefreshView):
    """
    Wraps the stock TokenRefreshView. If the refresh token encodes a
    user id that no longer exists (deleted account, or a stale token
    from a reset/reseeded DB), SimpleJWT's serializer raises an
    uncaught CustomUser.DoesNotExist -- a 500, not a 401 -- which the
    frontend's doRefreshToken() doesn't expect and which can also
    surface to the browser as a bare CORS failure instead of a real
    error, depending on middleware ordering. Translate it into the
    same clean 401 as ordinary invalid/expired tokens.
    """

    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except (TokenError, InvalidToken, ObjectDoesNotExist):
            return Response(
                {'detail': 'Token is invalid or expired.', 'code': 'token_not_valid'},
                status=status.HTTP_401_UNAUTHORIZED,
            )


User = get_user_model()

NFT_STORAGE_API_URL = 'https://api.nft.storage/upload'

w3 = Web3(Web3.HTTPProvider('https://mainnet.infura.io/v3/YOUR_INFURA_PROJECT_ID'))

stripe.api_key = os.environ.get('STRIPE_SECRET_KEY', '')

STRIPE_PRICES = {
    'starter_monthly': os.environ.get('STRIPE_STARTER_MONTHLY_PRICE_ID'),
    'starter_annual': os.environ.get('STRIPE_STARTER_ANNUAL_PRICE_ID'),
    'pro_monthly': os.environ.get('STRIPE_PRO_MONTHLY_PRICE_ID'),
    'pro_annual': os.environ.get('STRIPE_PRO_ANNUAL_PRICE_ID'),
}

VALID_USER_TYPES = {'collector', 'artist', 'gallery'}


class ThrottledTokenObtainPairView(TokenObtainPairView):
    serializer_class = EmailOrUsernameTokenObtainPairSerializer
    throttle_classes = [LoginIPThrottle, LoginIdentityThrottle]


def _resolve_user_type(raw_user_type):
    """
    Returns (user_type, was_explicit). user_type is always a valid
    VALID_USER_TYPES member (falls back to 'artist' since the model field
    can't be null) — was_explicit tells the caller whether that fallback
    actually happened, which is what the frontend needs to route a
    fresh, type-less signup to the /choose-type step instead of silently
    defaulting.
    """
    if raw_user_type in VALID_USER_TYPES:
        return raw_user_type, True
    return "artist", False


def _is_rate_limited(key, limit, period_seconds):
    """
    Fixed-window counter for views that aren't DRF-wrapped (e.g.
    google_callback, a plain Django view) and so can't use
    throttle_classes. Uses the same shared cache as the DRF throttles in
    throttles.py — needs the Redis CACHES setting to actually hold under
    multiple workers, same as those. cache.add()'s atomicity means
    concurrent requests can't race past each other the way a naive
    get-then-set would.
    """
    if cache.add(key, 1, timeout=period_seconds):
        return False
    try:
        current = cache.incr(key)
    except ValueError:
        # Key expired in the gap between add() and incr() — not limited.
        cache.add(key, 1, timeout=period_seconds)
        return False
    return current > limit


# ──────────────────────────────────────────────
# SIMPLE VIEWS
# ──────────────────────────────────────────────


@api_view(['GET'])
@permission_classes([AllowAny])
def home(request):
    return Response({
        "message": "Welcome to Controlled Motives Home",
        "status": "success"
    })


@api_view(['GET'])
def about_page(request):
    return Response({"platform": "Controlled Motives"}, status=status.HTTP_200_OK)


def index(request):
    return render(request, 'frontend/index.html')


class FrontendAppView(View):
    def get(self, request):
        return JsonResponse({"status": "API running"})


# ──────────────────────────────────────────────
# AUTH
# ──────────────────────────────────────────────

@api_view(['POST'])
def google_signup(request):
    email = request.data.get('email')
    username = request.data.get('username')
    google_id = request.data.get('google_id')
    profile_image_url = request.data.get('profile_image_url')
    raw_user_type = request.data.get('user_type')  # no default — None if absent

    resolved_type, was_explicit = _resolve_user_type(raw_user_type)

    user, created = CustomUser.objects.get_or_create(email=email, defaults={
        'username': username,
        'google_id': google_id,
        'profile_image_url': profile_image_url,
        'is_artist': False,
        'user_type': resolved_type,
        'is_collector': (resolved_type == 'collector'),
        'has_chosen_type': was_explicit,
    })
    if created:
        add_username(user.username)  # CHANGED — only on first creation

    # CHANGED — needs_type_selection is now read from the persistent
    # has_chosen_type field rather than computed from `created`. See
    # models_note.py for why: `created and not was_explicit` meant any
    # account that got created but then failed to complete /choose-type
    # (e.g. a route 404, a network blip) was permanently stuck — every
    # subsequent login found an existing row and silently treated it as
    # already-typed. has_chosen_type persists the real state instead.
    needs_type_selection = not user.has_chosen_type

    data = CustomUserSerializer(user).data
    data['created'] = created
    data['needs_type_selection'] = needs_type_selection
    return Response(data)


def _sanitize_username(base_username):
    base_username = ''.join(c for c in base_username if c.isalnum() or c in '_.')[:30] or "user"
    return base_username


@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([GoogleAuthIPThrottle])
def google_auth(request):
    token = request.data.get("token")
    code = request.data.get("code")
    raw_user_type = request.data.get("user_type")  # no default — None if absent
    redirect_uri = "https://api.controlledmotives.com/auth/callback"

    client_id = os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("VITE_GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")

    if not client_id:
        return Response({"error": "GOOGLE_CLIENT_ID not set"}, status=500)

    try:
        if token:
            idinfo = id_token.verify_oauth2_token(token, google_requests.Request(), client_id)
        elif code:
            if not client_secret:
                return Response({"error": "GOOGLE_CLIENT_SECRET not set"}, status=500)
            token_res = pyrequests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_json = token_res.json()
            id_token_str = token_json.get("id_token")
            if not id_token_str:
                return Response({"error": token_json}, status=400)
            idinfo = id_token.verify_oauth2_token(id_token_str, google_requests.Request(), client_id)
        else:
            return Response({"error": "token or code required"}, status=400)
    except ValueError as e:
        return Response({"error": f"Token verification failed: {e}"}, status=400)
    except Exception:
        return Response({"error": traceback.format_exc()}, status=500)

    email = idinfo.get("email")
    name = idinfo.get("name", "")

    if not email:
        return Response({"error": "No email in token"}, status=400)

    user = CustomUser.objects.filter(email__iexact=email).first()
    created = False

    if not user:
        created = True
        resolved_type, was_explicit = _resolve_user_type(raw_user_type)

        base_username = _sanitize_username(email.split("@")[0] if email else "")
        username, counter = base_username, 1
        while CustomUser.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
        user = CustomUser.objects.create_user(
            username=username,
            email=email,
            first_name=name.split(" ")[0] if name else "",
            last_name=" ".join(name.split(" ")[1:]) if name else "",
            user_type=resolved_type,
            website="",
            wallet_address="",
            city="",
            gallery_name="",
            previous_username="",
            is_collector=(resolved_type == 'collector'),
            has_chosen_type=was_explicit,
        )
        add_username(user.username)  # CHANGED
        try:
            send_welcome_email(user)
        except Exception as e:
            print(f"Welcome email error: {e}")

    # CHANGED — needs_type_selection now reflects the account's actual,
    # persistent state (has_chosen_type) rather than only being True at
    # the exact moment of creation. A returning user who never finished
    # picking a type keeps getting routed back to /choose-type on every
    # login until they actually complete it — instead of being silently
    # defaulted to 'artist' forever after the first attempt failed.
    needs_type_selection = not user.has_chosen_type

    _ensure_wallet(user)

    refresh = RefreshToken.for_user(user)
    return Response({
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user_type": user.user_type,
        "created": created,
        "needs_type_selection": needs_type_selection,
    })


@csrf_exempt
def google_callback(request):
    code = request.GET.get("code")
    state = request.GET.get("state", "{}")

    if not code:
        return JsonResponse({"error": "No code"}, status=400)

    # Not DRF-wrapped, so throttle_classes doesn't apply here — same
    # 20/min-per-IP idea as GoogleAuthIPThrottle, applied manually.
    client_ip = request.META.get("REMOTE_ADDR", "unknown")
    if _is_rate_limited(f"throttle:google_callback_ip:{client_ip}", limit=20, period_seconds=60):
        return JsonResponse({"error": "Too many requests. Please try again shortly."}, status=429)

    try:
        state_data = json.loads(state)
        raw_user_type = state_data.get("user_type")  # no default — None if absent
    except (json.JSONDecodeError, TypeError):
        raw_user_type = None

    client_id = os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("VITE_GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    redirect_uri = "https://api.controlledmotives.com/auth/callback"

    token_res = pyrequests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    token_json = token_res.json()
    id_token_str = token_json.get("id_token")

    if not id_token_str:
        return JsonResponse({"error": token_json}, status=400)

    try:
        idinfo = id_token.verify_oauth2_token(id_token_str, google_requests.Request(), client_id)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)

    email = idinfo.get("email")
    name = idinfo.get("name", "")

    if not email:
        return JsonResponse({"error": "No email in token"}, status=400)

    user = CustomUser.objects.filter(email__iexact=email).first()
    created = False

    if not user:
        created = True
        resolved_type, was_explicit = _resolve_user_type(raw_user_type)

        base_username = _sanitize_username(email.split("@")[0])
        username, counter = base_username, 1
        while CustomUser.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1

        user = CustomUser.objects.create_user(
            username=username,
            email=email,
            first_name=name.split(" ")[0] if name else "",
            last_name=" ".join(name.split(" ")[1:]) if name else "",
            user_type=resolved_type,
            website="",
            wallet_address="",
            city="",
            gallery_name="",
            previous_username="",
            is_collector=(resolved_type == 'collector'),
            has_chosen_type=was_explicit,
        )
        add_username(user.username)  # CHANGED
        try:
            send_welcome_email(user)
        except Exception as e:
            print(f"Welcome email error: {e}")

    # CHANGED — same fix as google_auth above: persistent has_chosen_type
    # instead of created-only detection.
    needs_type_selection = not user.has_chosen_type

    _ensure_wallet(user)

    refresh = RefreshToken.for_user(user)
    return redirect(
        f"https://controlledmotives.com/auth/callback"
        f"?access={str(refresh.access_token)}"
        f"&refresh={str(refresh)}"
        f"&user_type={user.user_type}"
        f"&is_new={str(created).lower()}"
        f"&needs_type_selection={str(needs_type_selection).lower()}"
    )


class LoginView(APIView):
    # CRITICAL FIX: settings.py's DEFAULT_PERMISSION_CLASSES is
    # ["IsAuthenticated"] globally. Without this override, every
    # unauthenticated login attempt was rejected by the permission check
    # before post() ever ran — the endpoint required you to already be
    # logged in to log in.
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginIdentityThrottle]  # was [UserRateThrottle]

    def post(self, request, *args, **kwargs):
        username = request.data.get('username', '').strip().lower()
        password = request.data.get('password', '')
        if not username or not password:
            return Response({"error": "Username and password are required"}, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(username=username, password=password)
        if user is None:
            return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)

        _ensure_wallet(user)

        refresh = RefreshToken.for_user(user)
        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "message": "Login successful",
            "user_type": user.user_type,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "user_type": user.user_type,
                "gallery_name": getattr(user, 'gallery_name', None),
            },
        })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def set_account_type(request):
    """
    Lets the current user set their account type post-signup. Used by
    ChooseAccountType.jsx for accounts created via Google with no
    explicit type chosen (needs_type_selection above) — Google One Tap
    and the "Continue with Google" button on Login.jsx both skip the
    type choice entirely, since there's no UI moment to ask during
    either. Replaces the old complete_profile view, which referenced
    user.bio/twitter_handle/instagram_handle — none of which exist as
    fields on CustomUser — and did far more than this one thing needed.
    """
    user_type = request.data.get("user_type")
    if user_type not in VALID_USER_TYPES:
        return Response(
            {"error": f"Invalid user_type. Must be one of: {', '.join(VALID_USER_TYPES)}"},
            status=400,
        )

    user = request.user
    user.user_type = user_type
    if user_type == "collector":
        # Same identity-based rule used in register()/google_auth()/
        # google_callback() — collector at signup means collector
        # immediately, not only after a first purchase.
        user.is_collector = True
    # CHANGED — this is the one place has_chosen_type actually gets set
    # to True. Once this save succeeds, needs_type_selection will be
    # False on every future google_auth/google_callback/google_signup
    # call for this user, permanently — closing the loop that was
    # previously only ever opened, never closed, when the save failed.
    user.has_chosen_type = True
    user.save(update_fields=["user_type", "is_collector", "has_chosen_type"])

    return Response({"ok": True, "user_type": user.user_type})


class ArtistLoginView(APIView):
    # NOTE: same missing-permission_classes issue LoginView had — this
    # one inherits the global IsAuthenticated default too, so it
    # currently requires you to already be logged in to hit it. Not
    # fixed here since nothing in the frontend I've seen calls it (only
    # /login/, via LoginView, is wired up in Login.jsx) — flagging in
    # case something else (e.g. a mobile client) depends on it.
    def post(self, request, *args, **kwargs):
        username = request.data.get('username')
        password = request.data.get('password')
        if not username or not password:
            return Response({"error": "Username and password are required"}, status=status.HTTP_400_BAD_REQUEST)
        user = authenticate(username=username, password=password)
        if user is not None:
            return Response({"message": "Login successful"})
        return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)


@api_view(['GET'])
@permission_classes([AllowAny])
def gallery_artists(request, gallery_id):
    roster = GalleryArtist.objects.filter(
        gallery_id=gallery_id,
        status=GalleryArtist.STATUS_ACCEPTED,
    ).select_related('artist', 'artist__artist')

    data = []
    for r in roster:
        ap = getattr(r.artist, 'artist', None)
        pic = None
        if ap and ap.profile_picture:
            pic = request.build_absolute_uri(ap.profile_picture.url)
        data.append({
            'username': r.artist.username,
            'first_name': r.artist.first_name,
            'last_name': r.artist.last_name,
            'profile_picture': pic or r.artist.profile_image_url,
            'bio': ap.bio if ap else '',
            'medium': ap.medium if ap else '',
            'category': ap.category if ap else '',
            'invited_at': r.invited_at,
        })

    return Response(data)


# ── POST /api/gallery-invites/
#    Gallery sends an invite to an artist by username.

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def gallery_invite(request):
    user = request.user

    # Debug log — remove after confirmed working
    print(f"[gallery_invite] user={user.username} user_type={user.user_type} data={request.data}")

    if user.user_type != 'gallery':
        return Response({'error': 'Only gallery accounts can invite artists.'}, status=403)

    username = (request.data.get('username') or '').strip()
    if not username:
        return Response({'error': 'username is required.'}, status=400)

    try:
        artist_user = CustomUser.objects.get(username=username)
    except CustomUser.DoesNotExist:
        return Response({'error': f'No user found with username "{username}".'}, status=404)

    if artist_user.user_type == 'gallery':
        return Response({'error': 'Cannot invite another gallery.'}, status=400)

    if artist_user.pk == user.pk:
        return Response({'error': 'Cannot invite yourself.'}, status=400)

    invite, created = GalleryArtist.objects.get_or_create(
        gallery=user,
        artist=artist_user,
        defaults={'status': GalleryArtist.STATUS_PENDING},
    )

    if not created:
        if invite.status == GalleryArtist.STATUS_ACCEPTED:
            return Response({'error': 'This artist is already on your roster.'}, status=400)
        if invite.status == GalleryArtist.STATUS_PENDING:
            return Response({'error': 'Invite already sent and pending.'}, status=400)
        # Previously declined — re-invite
        invite.status = GalleryArtist.STATUS_PENDING
        invite.responded_at = None
        invite.save()

    # Fire notification — wrapped so it never crashes the invite itself
    try:
        Notification.objects.create(
            user=artist_user,
            actor=user,
            notif_type='gallery_invite',
            message=(
                f"{user.gallery_name or user.username} invited you to join their gallery roster."
            ),
        )
    except Exception as e:
        print(f"[gallery_invite] Notification failed (non-fatal): {e}")

    return Response({'ok': True, 'invite_id': invite.id, 'status': invite.status}, status=201)


# ── GET  /api/gallery-invites/pending/
#    Artist sees their pending invitations.

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def gallery_invites_pending(request):
    invites = GalleryArtist.objects.filter(
        artist=request.user,
        status=GalleryArtist.STATUS_PENDING,
    ).select_related('gallery')

    data = []
    for inv in invites:
        data.append({
            'id': inv.id,
            'gallery_name': inv.gallery.gallery_name or inv.gallery.username,
            'username': inv.gallery.username,
            'city': inv.gallery.city or '',
            'invited_at': inv.invited_at,
            'status': inv.status,
        })

    return Response(data)


# ── POST /api/gallery-invites/<invite_id>/decline/

def gallery_invite_respond(request, invite_id, action):
    if action not in ('accept', 'decline'):
        return Response({'error': 'Invalid action.'}, status=400)

    try:
        invite = GalleryArtist.objects.select_related('gallery', 'artist').get(
            id=invite_id, artist=request.user
        )
    except GalleryArtist.DoesNotExist:
        return Response({'error': 'Invite not found.'}, status=404)

    if invite.status != GalleryArtist.STATUS_PENDING:
        return Response({'error': f'Invite already {invite.status}.'}, status=400)

    invite.status = GalleryArtist.STATUS_ACCEPTED if action == 'accept' else GalleryArtist.STATUS_DECLINED
    invite.responded_at = timezone.now()
    invite.save()

    try:
        Notification.objects.create(
            user=invite.gallery,
            actor=request.user,
            notif_type='gallery_invite',
            message=(
                f"{request.user.username} accepted your invitation to join "
                f"{invite.gallery.gallery_name or invite.gallery.username}."
                if action == 'accept'
                else f"{request.user.username} declined your gallery invitation."
            ),
        )
    except Exception as e:
        print(f"[gallery_invite_respond] Notification failed (non-fatal): {e}")

    return Response({'ok': True, 'status': invite.status})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def gallery_invite_accept(request, invite_id):
    return gallery_invite_respond(request, invite_id, 'accept')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def gallery_invite_decline(request, invite_id):
    return gallery_invite_respond(request, invite_id, 'decline')


# ──────────────────────────────────────────────
# REGISTER
# ──────────────────────────────────────────────

@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([SignupIPThrottle])
def register(request):
    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")
    username = request.data.get("username", "").strip()
    user_type = request.data.get("user_type", "artist")
    gallery_name = request.data.get("gallery_name", "")
    city = request.data.get("city", "")
    website = request.data.get("website", "")

    if not email or not password or not username:
        return Response({"error": "Email, password, and username are required."}, status=400)

    if user_type not in VALID_USER_TYPES:
        return Response({"error": f"Invalid user_type. Must be one of: {', '.join(VALID_USER_TYPES)}"}, status=400)

    if CustomUser.objects.filter(email=email).exists():
        return Response({"error": "An account with this email already exists."}, status=400)

    if CustomUser.objects.filter(username=username).exists():
        return Response({"error": "This username is already taken."}, status=400)

    user = CustomUser.objects.create_user(
        username=username,
        email=email,
        password=password,
        user_type=user_type if user_type in VALID_USER_TYPES else 'artist',
        is_artist=False,
        # Identity-based: picking Collector at signup means you're a
        # collector from the start, not only after a first purchase.
        is_collector=(user_type == 'collector'),
    )
    add_username(user.username)  # CHANGED — feed the search Bloom filter

    if user_type == 'gallery':
        user.gallery_name = gallery_name or username
        user.city = city
        user.website = website
        user.save()

    _ensure_wallet(user)

    try:
        send_welcome_email(user)
    except Exception as e:
        print(f"Welcome email error: {e}")

    refresh = RefreshToken.for_user(user)
    return Response({
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user_type": user.user_type,
    }, status=201)


# ──────────────────────────────────────────────
# ARTIST SIGNUP / PROFILE
# ──────────────────────────────────────────────

@api_view(['POST'])
def artist_signup(request):
    username = request.data.get('username')
    email = request.data.get('email')
    password = request.data.get('password')
    bio = request.data.get('bio', '')
    category = request.data.get('category', 'upcoming')
    profile_picture = request.FILES.get('profile_picture')
    try:
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_artist=True,
            user_type='artist',
        )
        add_username(user.username)  # CHANGED
        artist = Artist.objects.create(user=user, bio=bio, category=category, profile_picture=profile_picture)
        artist_data = ArtistSerializer(artist)
        return Response({'artist': artist_data.data, 'message': 'Account created successfully!'},
                        status=status.HTTP_201_CREATED)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ArtistSignupView(APIView):
    def post(self, request, *args, **kwargs):
        serializer = ArtistSignupSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response({'message': 'Signup successful.', 'user': serializer.data}, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class RegisterArtistView(APIView):
    def post(self, request):
        serializer = ArtistSignupSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response({"message": "Artist registered successfully"}, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_profile(request):
    try:
        artist = Artist.objects.get(user=request.user)
        serializer = ArtistSerializer(artist)
        return Response({"user_id": request.user.id, "artist": serializer.data}, status=status.HTTP_200_OK)
    except Artist.DoesNotExist:
        return Response({"error": "Artist profile not found"}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
@permission_classes([AllowAny])
def me(request):
    from .limits import can_post, get_monthly_post_count, is_first_month

    user = request.user
    artist = None
    if hasattr(user, "artist"):
        artist = {
            "id": user.artist.id,
            "bio": user.artist.bio,
            "category": user.artist.category,
            "profile_picture": user.artist.profile_picture.url if user.artist.profile_picture else None,
        }

    plan = getattr(user, 'plan', 'free')
    plan_expires_at = getattr(user, 'plan_expires_at', None)
    allowed, reason, limit, current = can_post(user) if user.is_authenticated else (False, 'unauthenticated', 0, 0)

    gallery = None
    if getattr(user, 'user_type', None) == 'gallery':
        gallery = {
            "gallery_name": getattr(user, 'gallery_name', None),
            "city": getattr(user, 'city', None),
            "website": getattr(user, 'website', None),
            "is_verified": getattr(user, 'is_verified', False),
        }

    return Response({
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "user_type": getattr(user, 'user_type', 'artist'),
            "is_collector": user.is_collector,
            "is_staff": getattr(user, 'is_staff', False),  # ← added — powers the admin-console guard on the frontend
            "wallet_address": getattr(user, 'wallet_address', None),
            "gallery_name": getattr(user, 'gallery_name', None),
            "city": getattr(user, 'city', None),
            "website": getattr(user, 'website', None),
            "is_verified": getattr(user, 'is_verified', False),
        },
        "artist": artist,
        "gallery": gallery,
        "plan": {
            "name": plan,
            "posts_used": current,
            "posts_limit": limit,
            "can_post": allowed,
            "reason": reason,
            "expires_at": plan_expires_at,
            "is_first_month": is_first_month(user) if user.is_authenticated else False,
        },
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def artist_profile(request, artist_id):
    cache_key = build_key("artist_profile", artist_id=artist_id)
    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached, status=status.HTTP_200_OK)
    try:
        artist = Artist.objects.get(id=artist_id)
        data = ArtistSerializer(artist).data
        cache.set(cache_key, data, TTL["artist_profile"])
        return Response(data, status=status.HTTP_200_OK)
    except Artist.DoesNotExist:
        return Response({"error": "Artist not found"}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
@permission_classes([AllowAny])
def user_profile_by_username(request, username):
    cache_key = build_key("user_profile", username=username)
    cached = cache.get(cache_key)

    if cached is None:
        try:
            user = CustomUser.objects.get(username=username)
        except CustomUser.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=404)

        artist = Artist.objects.filter(user=user).first()
        profile_picture_url = None
        if artist and artist.profile_picture:
            profile_picture_url = request.build_absolute_uri(artist.profile_picture.url)

        cached = {
            '_user_id': user.id,  # internal only — stripped before response
            'user': {
                'id': user.id,
                'username': user.username,
                'user_type': user.user_type,
                'date_joined': user.date_joined,
                'gallery_name': user.gallery_name or '',
                'city': user.city or '',
                'website': user.website or '',
                'is_verified': user.is_verified,
            },
            'artist': {
                'bio': artist.bio if artist else None,
                'profile_picture': profile_picture_url,
                'category': artist.category if artist else None,
                'medium': artist.medium if artist else None,
                'location': None,
            },
            'followers_count': Follow.objects.filter(following=user).count(),
            'following_count': Follow.objects.filter(follower=user).count(),
            'artists_count': GalleryArtist.objects.filter(
                gallery=user, status='accepted'
            ).count() if user.user_type == 'gallery' else 0,
        }
        cache.set(cache_key, cached, TTL["user_profile"])

    is_following = (
        Follow.objects.filter(follower=request.user, following_id=cached['_user_id']).exists()
        if request.user.is_authenticated else False
    )

    response_data = {k: v for k, v in cached.items() if k != '_user_id'}
    response_data['is_following'] = is_following
    return Response(response_data)


@api_view(['GET'])
@permission_classes([AllowAny])
def collector_profile(request, username):
    try:
        user = CustomUser.objects.get(username=username)
    except CustomUser.DoesNotExist:
        return Response({'error': 'User not found'}, status=404)

    if not user.is_collector:
        return Response({'error': "This collector profile doesn't exist."}, status=404)

    owned = Post.objects.filter(
        buyer=user, mint_status="minted"
    ).order_by('-mint_date').select_related('user').prefetch_related('post_images')

    artist = Artist.objects.filter(user=user).first()

    following_artists = Artist.objects.filter(
        user__in=Follow.objects.filter(follower=user).values('following')
    ).select_related('user')[:12]

    profile_picture = None
    if artist and artist.profile_picture:
        try:
            url = artist.profile_picture.url
            profile_picture = request.build_absolute_uri(url) if not url.startswith('http') else url
        except Exception:
            profile_picture = None

    return Response({
        'username': user.username,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'is_collector': True,
        'profile_picture': profile_picture,
        'collection': PostSerializer(owned, many=True, context={'request': request}).data,
        'total_collected': owned.count(),
        'following_count': Follow.objects.filter(follower=user).count(),
        'followers_count': Follow.objects.filter(following=user).count(),
        'following_artists': ArtistSerializer(following_artists, many=True, context={'request': request}).data,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def artist_dashboard(request):
    try:
        artworks = Artwork.objects.filter(artist=request.user)
        data = {
            'total_artworks': artworks.count(),
            'artworks': [{'id': a.id, 'title': a.title} for a in artworks],
        }
        return Response(data, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


from django.http import FileResponse, Http404
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from .models import ProvenanceEvent
from .serializers import (
    AssetProvenanceSerializer, ProvenanceEventSerializer, ArtistDeclarationInputSerializer,
)
from .services.provenance_service import ProvenanceService


class ArtworkProvenanceMixin:
    """Mixin for ArtworkViewSet. Assumes self.get_object() returns an Artwork."""

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance')
    def provenance(self, request, pk=None):
        artwork = self.get_object()
        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        return Response({
            'trust_summary': service.trust_summary(),
            'detail': AssetProvenanceSerializer(record, context={'request': request}).data,
        })

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance/history')
    def provenance_history(self, request, pk=None):
        artwork = self.get_object()
        events = ProvenanceEvent.objects.filter(artwork=artwork).order_by('created_at')
        return Response(ProvenanceEventSerializer(events, many=True).data)

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance/status')
    def provenance_status_view(self, request, pk=None):
        artwork = self.get_object()
        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        return Response({
            'processing_status': record.processing_status,
            'processing_error': record.processing_error,
            'processing_completed_at': record.processing_completed_at,
        })

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance/quality')
    def provenance_quality(self, request, pk=None):
        artwork = self.get_object()
        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        return Response(record.quality_metadata or {})

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated], url_path='declare-creation')
    def declare_creation(self, request, pk=None):
        artwork = self.get_object()
        if artwork.artist_id != request.user.id and not request.user.is_staff:
            return Response({'error': 'Not your artwork.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = ArtistDeclarationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        service = ProvenanceService(artwork)
        record = service.apply_artist_declaration(
            creation_method=data['creation_method'],
            ai_involvement=data.get('ai_involvement', ''),
            ai_tools_declared=data.get('ai_tools_declared', ''),
            declaration_payload=data,
            actor=request.user,
        )
        return Response(AssetProvenanceSerializer(record, context={'request': request}).data)

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated], url_path='reprocess-quality')
    def reprocess_quality(self, request, pk=None):
        artwork = self.get_object()
        if artwork.artist_id != request.user.id and not request.user.is_staff:
            return Response({'error': 'Not your artwork.'}, status=status.HTTP_403_FORBIDDEN)

        from .services.pipeline import _run_pipeline_sync
        _run_pipeline_sync(artwork.id)

        artwork.refresh_from_db()
        record = artwork.provenance
        return Response(AssetProvenanceSerializer(record, context={'request': request}).data)

    @action(detail=True, methods=['get'], permission_classes=[IsAuthenticated], url_path='original-asset')
    def original_asset(self, request, pk=None):
        """
        Private access to the preserved original. Never exposed via a
        predictable public media URL (spec item 12) -- this view checks
        ownership/staff on every request instead of relying on storage
        ACLs alone.
        """
        artwork = self.get_object()
        if artwork.artist_id != request.user.id and not request.user.is_staff:
            return Response({'error': 'Not authorized.'}, status=status.HTTP_403_FORBIDDEN)

        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        if not record.original_image:
            raise Http404("Original asset not yet processed.")

        return FileResponse(
            record.original_image.open('rb'),
            as_attachment=True,
            filename=record.original_image.name.split('/')[-1],
        )


# ──────────────────────────────────────────────
# VIEWSETS — ARTISTS & ARTWORKS
# ──────────────────────────────────────────────

class AllArtistsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        artists = Artist.objects.select_related('user').filter(user__is_artist=True)
        serializer = ArtistSerializer(artists, many=True, context={'request': request})
        return Response(serializer.data)


class ArtistViewSet(viewsets.ModelViewSet):
    queryset = Artist.objects.filter(user__is_artist=True).select_related('user').order_by('-created_at')
    serializer_class = ArtistSerializer
    permission_classes = [AllowAny]


class ArtworkViewSet(ArtworkProvenanceMixin, viewsets.ModelViewSet):
    queryset = Artwork.objects.all().order_by('-created_at')
    serializer_class = ArtworkSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['art_type', 'is_for_sale', 'is_featured', 'is_trending', 'blockchain']
    search_fields = ['title', 'description', 'artist__username']
    ordering_fields = ['created_at', 'price']

    def list(self, request, *args, **kwargs):
        # Only cache the plain, filterless GET — filters/search/ordering/
        # pagination are too combinatorial to cache usefully and risk
        # serving stale filtered results if not cached carefully.
        if request.query_params:
            return super().list(request, *args, **kwargs)

        cache_key = build_key("artwork_list")
        cached = cache.get(cache_key)
        if cached is not None:
            return _edge_cacheable(Response(cached))  # CHANGED

        response = super().list(request, *args, **kwargs)
        cache.set(cache_key, response.data, TTL["artwork_list"])
        return _edge_cacheable(response)  # CHANGED

    def retrieve(self, request, *args, **kwargs):
        cache_key = build_key("artwork_detail", pk=kwargs.get('pk'))
        cached = cache.get(cache_key)
        if cached is not None:
            return Response(cached)

        response = super().retrieve(request, *args, **kwargs)
        cache.set(cache_key, response.data, TTL["artwork_detail"])
        return response

    def update(self, request, *args, **kwargs):
        artwork = self.get_object()
        if artwork.artist != request.user:
            return Response({'error': 'Not your artwork.'}, status=403)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        artwork = self.get_object()
        if artwork.artist != request.user:
            return Response({'error': 'Not your artwork.'}, status=403)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        artwork = self.get_object()
        if artwork.artist != request.user:
            return Response({'error': 'Not your artwork.'}, status=403)
        artwork.delete()
        return Response(status=204)


class ArtworkListAPIView(ListAPIView):
    queryset = Artwork.objects.all()
    serializer_class = ArtworkSerializer


class BaseArtTypeViewSet(viewsets.ModelViewSet):
    serializer_class = ArtworkSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['is_for_sale', 'is_featured', 'is_trending', 'blockchain']
    search_fields = ['title', 'description', 'artist__username']
    ordering_fields = ['created_at', 'price']

    def get_queryset(self):
        return Artwork.objects.filter(art_type=self.art_type).order_by('-created_at')


class PhotographyCinematicsViewSet(BaseArtTypeViewSet):
    art_type = 'photography_cinematics'


class AbstractArtViewSet(BaseArtTypeViewSet):
    art_type = 'abstract_art'


class ConceptualMixedMediaViewSet(BaseArtTypeViewSet):
    art_type = 'conceptual_mixed_media'


class FashionWearableArtViewSet(BaseArtTypeViewSet):
    art_type = 'fashion_wearable_art'


class FineArtsViewSet(BaseArtTypeViewSet):
    art_type = 'fine_arts'


class ThriftStoreItemViewSet(viewsets.ModelViewSet):
    queryset = ThriftStoreItem.objects.all()
    serializer_class = ThriftStoreItemSerializer
    permission_classes = [IsAuthenticated]


class PaintingViewSet(viewsets.ModelViewSet):
    queryset = Painting.objects.all()
    serializer_class = PaintingSerializer
    permission_classes = [IsAuthenticated]


class DrawingViewSet(viewsets.ModelViewSet):
    queryset = DrawingArtwork.objects.all()
    serializer_class = DrawingArtworkSerializer
    permission_classes = [IsAuthenticated]


class ArtGalleryViewSet(viewsets.ModelViewSet):
    queryset = ArtGallery.objects.all()
    serializer_class = ArtGallerySerializer
    permission_classes = [AllowAny]


class ArtCategoryViewSet(viewsets.ModelViewSet):
    queryset = ArtCategory.objects.all()
    serializer_class = ArtCategorySerializer
    permission_classes = [IsAuthenticated]


class FashionArtViewSet(viewsets.ModelViewSet):
    queryset = FashionArt.objects.all()
    serializer_class = FashionArtSerializer
    permission_classes = [IsAuthenticated]


class VirtualInteractiveArtViewSet(viewsets.ModelViewSet):
    queryset = VirtualInteractiveArt.objects.all()
    serializer_class = VirtualInteractiveArtSerializer
    permission_classes = [IsAuthenticated]


class CinematographyGalleryViewSet(viewsets.ModelViewSet):
    queryset = CinematographyGallery.objects.all()
    serializer_class = CinematographyGallerySerializer
    permission_classes = [IsAuthenticated]


class FineArtViewSet(viewsets.ModelViewSet):
    queryset = FineArt.objects.all()
    serializer_class = FineArtSerializer
    permission_classes = [IsAuthenticated]


class EthereumTransactionViewSet(viewsets.ModelViewSet):
    queryset = EthereumTransaction.objects.all()
    serializer_class = EthereumTransactionSerializer
    permission_classes = [IsAuthenticated]


class AestheticMomentViewSet(viewsets.ModelViewSet):
    queryset = AestheticMoment.objects.all()
    serializer_class = AestheticMomentSerializer
    permission_classes = [IsAuthenticated]


class PhotographyContentViewSet(viewsets.ModelViewSet):
    queryset = PhotographyContent.objects.all()
    serializer_class = PhotographyContentSerializer
    permission_classes = [IsAuthenticated]


class SubscriptionPlanViewSet(viewsets.ModelViewSet):
    queryset = SubscriptionPlan.objects.all()
    serializer_class = SubscriptionPlanSerializer
    permission_classes = [IsAuthenticated]


# ──────────────────────────────────────────────
# POSTS
# ──────────────────────────────────────────────

def _usd_to_eth_price(usd_amount):
    """
    Converts a USD amount to ETH using CoinGecko's spot price.
    Raises rather than silently falling back — minting a voucher with the
    wrong unit (USD treated as ETH) is worse than failing the mint outright.
    """
    try:
        resp = requests.get(
            'https://api.coingecko.com/api/v3/simple/price',
            params={'ids': 'ethereum', 'vs_currencies': 'usd'},
            timeout=8,
        )
        resp.raise_for_status()
        eth_usd = resp.json().get('ethereum', {}).get('usd')
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f'Could not reach the ETH price feed: {e}')
    if not eth_usd:
        raise RuntimeError('ETH/USD rate unavailable from price feed.')
    return usd_amount / eth_usd


class PostViewSet(viewsets.ModelViewSet):
    serializer_class = PostSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    # CHANGED — this class previously had TWO get_queryset() methods.
    # Python silently keeps only the last one, so the select_related/
    # prefetch_related version below was dead code, and the surviving
    # version filtered on `artist=self.request.user` — a field that
    # doesn't exist on Post (it's `user` everywhere else in this class).
    # That meant every non-staff GET /api/posts/ was throwing a 500
    # FieldError. Merged into one method: staff see everything (with the
    # same optimizations), everyone else sees their own posts.
    def get_queryset(self):
        base = Post.objects.all().order_by('-created_at') \
            .select_related('user') \
            .prefetch_related('post_images', 'likes')

        if self.request.user.is_authenticated and self.request.user.is_staff:
            return base

        if self.request.user.is_authenticated:
            return base.filter(user=self.request.user)

        return base  # anonymous read-only access, per IsAuthenticatedOrReadOnly

    def list(self, request, *args, **kwargs):
        username = request.query_params.get('username')

        if username:
            is_privileged = request.user.is_authenticated and request.user.is_staff
            if not is_privileged:
                cache_key = build_key("post_list", username=username)
                cached = cache.get(cache_key)
                if cached is not None:
                    return Response(cached)

                qs = self.get_queryset().filter(user__username=username)
                serializer = self.get_serializer(qs, many=True)
                cache.set(cache_key, serializer.data, TTL["post_list"])
                return Response(serializer.data)

        qs = self.get_queryset()
        if username:
            qs = qs.filter(user__username=username)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        allowed, reason, limit, current = can_post(request.user)
        if not allowed:
            messages = {
                'free_limit': (f'You have used all {limit} free posts this month. Upgrade to keep posting.'),
                'free_renewal_limit': ('Free plan allows 1 post per month after your first month. Upgrade for more.'),
                'monthly_limit': (
                    f'You have posted {current}/{limit} times this month. Upgrade to Pro for unlimited posts.'),
            }
            return Response({
                'error': 'Post limit reached.',
                'detail': messages.get(reason, 'Upgrade your plan to post more.'),
                'current': current,
                'limit': limit,
                'plan': getattr(request.user, 'plan', 'free'),
                'reason': reason,
                'upgrade_url': '/pricing',
            }, status=403)

        is_gallery = getattr(request.user, 'user_type', 'artist') == 'gallery'

        title = request.data.get('title', '').strip()
        description = request.data.get('description', '').strip()
        art_type = request.data.get('art_type', '')
        blockchain = request.data.get('blockchain', 'ethereum')
        is_nft = str(request.data.get('is_nft', 'false')).lower() == 'true'
        is_for_sale = str(request.data.get('is_for_sale', 'true')).lower() == 'true'
        files = request.FILES.getlist('images')

        # ── Price ─────────────────────────────────────────────────────────
        # PREVIOUSLY: read from request.data but never passed into
        # Post.objects.create() below — every post saved with price=NULL,
        # which is why is_for_sale=True still hid the buy button on the
        # frontend (it requires price != null too).
        price_raw = request.data.get('price', '0.001')
        try:
            price_value = float(price_raw) if price_raw not in (None, '') else 0.001
        except (TypeError, ValueError):
            return Response({'error': 'price must be a number.'}, status=400)
        if price_value < 0:
            return Response({'error': 'price must be zero or greater.'}, status=400)

        # ── Editions ──────────────────────────────────────────────────────
        edition_total_raw = request.data.get('edition_total')
        edition_total = None
        if edition_total_raw not in (None, ''):
            try:
                edition_total = int(edition_total_raw)
            except (TypeError, ValueError):
                return Response({'error': 'edition_total must be a whole number.'}, status=400)
            if edition_total < 1:
                return Response({'error': 'edition_total must be at least 1.'}, status=400)

        # Exhibition fields — only used when user_type == 'gallery'
        exhibition_title = request.data.get('exhibition_title', '').strip()
        exhibition_type = request.data.get('exhibition_type', '')
        curator = request.data.get('curator', '').strip()
        venue = request.data.get('venue', '').strip()
        city = request.data.get('city', '').strip()
        exhibition_start = request.data.get('exhibition_start') or None
        exhibition_end = request.data.get('exhibition_end') or None
        press_note = request.data.get('press_note', '').strip()
        admission = request.data.get('admission', '')
        artist_count = request.data.get('artist_count') or None
        creation_method = request.data.get('creation_method', '').strip()
        ai_involvement = request.data.get('ai_involvement', '').strip()
        ai_tools_declared = request.data.get('ai_tools_declared', '').strip()

        # Validation
        if not title:
            return Response({'error': 'Title is required.'}, status=400)
        if not files:
            return Response({'error': 'At least one image is required.'}, status=400)
        if not is_gallery and not art_type:
            return Response({'error': 'art_type is required.'}, status=400)
        if is_gallery and not exhibition_title:
            return Response({'error': 'exhibition_title is required for gallery posts.'}, status=400)
        if exhibition_start and exhibition_end and exhibition_end < exhibition_start:
            return Response({'error': 'exhibition_end must be on or after exhibition_start.'}, status=400)

        post = Post.objects.create(
            user=request.user,
            title=title,
            content=description,
            art_type=art_type,
            price=price_value,
            blockchain=blockchain,
            is_nft=is_nft,
            is_for_sale=is_for_sale,
            mint_status='pending',
            edition_total=edition_total,
            edition_sold=0,
            # exhibition fields — null for artist posts
            exhibition_title=exhibition_title or None,
            exhibition_type=exhibition_type or None,
            curator=curator or None,
            venue=venue or None,
            city=city or None,
            creation_method=creation_method,  # not `creation_method or None`
            ai_involvement=ai_involvement,  # not `ai_involvement or None`
            ai_tools_declared=ai_tools_declared,
            exhibition_start=exhibition_start,
            exhibition_end=exhibition_end,
            press_note=press_note or None,
            admission=admission or None,
            artist_count=int(artist_count) if artist_count else None,
        )

        post_images = []
        for i, f in enumerate(files):
            post_images.append(PostImage.objects.create(post=post, image=f, order=i))

        # CHANGED — removed the auto-promote-to-Artwork block that used to
        # sit here (Artwork.objects.create(...) + post.artwork = artwork +
        # post.is_listed = True, right after image save). Every new post
        # was being immediately turned into a listed Artwork regardless of
        # whether the uploader wanted that. partial_update() already
        # contains the identical promotion logic as its fallback path
        # (search "NOTE — this promotion branch is now mostly a fallback"
        # in that method) — it now becomes the ONLY path to promotion,
        # triggered by an explicit PATCH with is_listed=true, exactly like
        # the original pre-CHANGED behavior this file's comment describes.
        # post.artwork stays None and post.is_listed stays at its model
        # default until something explicitly lists it.

        if is_nft and not is_gallery:
            try:
                image_url = pin_image_to_ipfs(files[0])
                token_uri = pin_metadata_to_ipfs(
                    title=title,
                    description=description,
                    image_url=image_url,
                    artist_username=request.user.username,
                    art_type=art_type,
                )
                artist_wallet = getattr(request.user, 'wallet_address', None) or settings.PLATFORM_WALLET_ADDRESS
                nonce = int(time.time())

                # PREVIOUSLY: min_price_eth=float(price) treated the USD
                # price entered in the form as if it were already an ETH
                # amount — a $500 piece minted with a 500 ETH price floor.
                min_price_eth = _usd_to_eth_price(price_value) if price_value else 0.001

                voucher = create_lazy_voucher(
                    token_uri=token_uri,
                    artist_wallet=artist_wallet,
                    min_price_eth=min_price_eth,
                    nonce=nonce,
                )
                post.token_uri = token_uri
                post.voucher_signature = voucher['signature']
                post.voucher_nonce = nonce
                post.min_price_eth = voucher['minPrice']
                post.blockchain_address = settings.NFT_CONTRACT_ADDRESS
                post.mint_status = 'voucher_ready'
                post.save()
            except Exception as e:
                post.mint_status = 'failed'
                post.save()
                serializer = PostSerializer(post, context={'request': request})
                return Response({**serializer.data, 'mint_error': str(e)}, status=201)

        serializer = PostSerializer(post, context={'request': request})
        return Response(serializer.data, status=201)

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance/status')
    def provenance_status(self, request, pk=None):
        post = self.get_object()
        service = ProvenanceService(post)
        record = service.get_or_create_record()
        return Response({
            'processing_status': record.processing_status,
            'processing_error': record.processing_error,
            'processing_completed_at': record.processing_completed_at,
        })

    def update(self, request, *args, **kwargs):
        post = self.get_object()
        # CHANGED — staff can now edit posts they don't own. This is what
        # lets the admin "post moderation" panel toggle is_listed (or
        # anything else) on any user's post via PATCH /api/posts/<id>/.
        if post.user != request.user and not request.user.is_staff:
            return Response({'error': 'Not your post.'}, status=403)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        post = self.get_object()
        if post.user != request.user and not request.user.is_staff:
            return Response({'error': 'Not your post.'}, status=403)

        response = super().partial_update(request, *args, **kwargs)
        post.refresh_from_db()

        # NOTE — this promotion branch is now mostly a fallback. Since
        # create() promotes every new post to an Artwork immediately,
        # post.artwork will already be set by the time is_listed could
        # be toggled here. This still matters for posts created before
        # this change, or any edge case where an earlier artwork was
        # deleted (see the elif branch below) and is_listed is toggled
        # back on afterward.
        if 'is_listed' in request.data:
            if post.is_listed and not post.artwork:
                primary_image = post.post_images.order_by('order').first()
                if not primary_image or post.price is None:
                    post.is_listed = False
                    post.save(update_fields=['is_listed'])
                    return Response(
                        {'error': 'Post needs an image and a price before it can be listed as artwork.'},
                        status=400,
                    )

                valid_art_type = (
                    post.art_type if post.art_type in dict(Artwork.ART_TYPE_CHOICES) else 'fine_arts'
                )

                artwork = Artwork.objects.create(
                    title=post.title,
                    description=post.content or '',
                    image=primary_image.image,
                    artist=post.user,
                    price=post.price,
                    art_type=valid_art_type,
                    is_for_sale=post.is_for_sale,
                    edition_total=post.edition_total,
                )
                post.artwork = artwork
                post.save(update_fields=['artwork'])

                # Carry the artist's upload-time disclosure onto the
                # Artwork's provenance record. The post_save signal on
                # Artwork (see signals.py) already created the
                # AssetProvenance row and kicked off the pipeline; this
                # just fills in the creation_method fields the pipeline
                # can't infer on its own.
                if post.creation_method:
                    ProvenanceService(artwork).apply_artist_declaration(
                        creation_method=post.creation_method,
                        ai_involvement=post.ai_involvement or '',
                        ai_tools_declared=post.ai_tools_declared or '',
                        actor=request.user,
                    )

            elif not post.is_listed and post.artwork:
                artwork = post.artwork
                if not artwork.is_sold:
                    post.artwork = None
                    post.save(update_fields=['artwork'])
                    artwork.delete()

        return response

    def destroy(self, request, *args, **kwargs):
        post = self.get_object()
        if post.user != request.user and not request.user.is_staff:
            return Response({'error': 'Not your post.'}, status=403)

        # CHANGED — Post.artwork is on_delete=SET_NULL, which only defines
        # what happens to Post.artwork if the Artwork is deleted — it says
        # nothing about the reverse. Deleting a Post here previously left
        # its linked Artwork row completely untouched: no longer attached
        # to any Post, but still sitting in the Artwork table and still
        # showing up in GET /api/artworks/. Mirrors the exact same guard
        # already used in partial_update()'s unlist branch: only delete
        # the Artwork if it hasn't been sold (a sold Artwork is a real
        # transaction record and shouldn't disappear just because the
        # originating Post did).
        if post.artwork and not post.artwork.is_sold:
            post.artwork.delete()

        post.delete()
        return Response(status=204)


@api_view(['POST'])
def create_post(request):
    if 'title' not in request.data or 'content' not in request.data:
        return Response({"error": "Title and content are required"}, status=status.HTTP_400_BAD_REQUEST)
    post = Post.objects.create(title=request.data['title'], content=request.data['content'], user=request.user)
    post_data = PostSerializer(post)
    return Response({"post": post_data.data}, status=status.HTTP_201_CREATED)


@api_view(['DELETE'])
def delete_post(request, post_id):
    try:
        post = Post.objects.get(id=post_id)
        post.delete()
        return Response({"message": "Post deleted"}, status=status.HTTP_204_NO_CONTENT)
    except Post.DoesNotExist:
        return Response({"error": "Post not found"}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_artworks_by_username(request, username):
    try:
        user = CustomUser.objects.get(username=username)
    except CustomUser.DoesNotExist:
        return Response({'detail': 'Not found.'}, status=404)
    artworks = Artwork.objects.filter(artist=user)
    return Response(ArtworkSerializer(artworks, many=True, context={'request': request}).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_posts_by_username(request, username):
    cache_key = build_key("post_list", by_username=username)
    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached)

    user = CustomUser.objects.filter(username=username).first()
    if not user:
        user = CustomUser.objects.filter(previous_username=username).first()
        if user:
            return Response({'redirect': f'/profile/{user.username}'}, status=301)
        return Response({'detail': 'Not found.'}, status=404)

    posts = Post.objects.filter(
        user=user, is_active=True
    ).order_by('-created_at').select_related('user').prefetch_related('post_images', 'likes')

    data = PostSerializer(posts, many=True, context={'request': request}).data
    cache.set(cache_key, data, TTL["post_list"])
    return Response(data)


# ──────────────────────────────────────────────
# FLOWERS / LIKES
# ──────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def toggle_flower(request, artwork_id):
    try:
        artwork = Artwork.objects.get(id=artwork_id)
        user = request.user
        if user in artwork.flowers.all():
            artwork.flowers.remove(user)
            flowered = False
        else:
            artwork.flowers.add(user)
            flowered = True
            notify_flower(actor=user, artwork=artwork)
        return Response({'flowered': flowered, 'flower_count': artwork.flowers.count()})
    except Artwork.DoesNotExist:
        return Response({'error': 'Artwork not found'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def flower_post(request, post_id):
    try:
        post = Post.objects.get(pk=post_id)
    except Post.DoesNotExist:
        return Response({"error": "Post not found"}, status=status.HTTP_404_NOT_FOUND)
    if request.user in post.flowers.all():
        post.flowers.remove(request.user)
        return Response({"message": "Flower removed from post"}, status=status.HTTP_200_OK)
    post.flowers.add(request.user)
    return Response({"message": "Flower added to post"}, status=status.HTTP_200_OK)


# ──────────────────────────────────────────────
# FOLLOW
# ──────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def suggested_users(request):
    already_following = Follow.objects.filter(follower=request.user).values_list('following_id', flat=True)
    suggestions = User.objects.exclude(id__in=already_following).exclude(id=request.user.id).order_by('?')[:5]
    data = [{'id': u.id, 'username': u.username, 'profile_image_url': getattr(u, 'profile_image_url', None)} for u in
            suggestions]
    return Response(data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def toggle_follow(request, user_id):
    try:
        target = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return Response({'error': 'User not found'}, status=404)
    if target == request.user:
        return Response({'error': 'Cannot follow yourself'}, status=400)
    follow, created = Follow.objects.get_or_create(follower=request.user, following=target)
    if not created:
        follow.delete()
        return Response({'status': 'unfollowed'})
    notify_follow(actor=request.user, target_user=target)
    return Response({'status': 'followed'})


# ──────────────────────────────────────────────
# NOTIFICATIONS
# ──────────────────────────────────────────────

class NotificationViewSet(viewsets.ModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).select_related('actor')

    def get_serializer_context(self):
        return {'request': self.request}

    @action(detail=False, methods=['get'], url_path='unread-count')
    def unread_count(self, request):
        count = self.get_queryset().filter(read=False).count()
        return Response({'unread_count': count})

    @action(detail=False, methods=['post'], url_path='mark-all-read')
    def mark_all_read(self, request):
        self.get_queryset().filter(read=False).update(read=True)
        return Response({'detail': 'All notifications marked as read.'})

    @action(detail=False, methods=['delete'], url_path='delete-all')
    def delete_all(self, request):
        self.get_queryset().delete()
        return Response({'detail': 'All notifications deleted.'})

    @action(detail=True, methods=['delete'], url_path='delete')
    def delete_one(self, request, pk=None):
        notif = self.get_queryset().filter(pk=pk).first()
        if not notif:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        notif.delete()
        return Response({'detail': 'Notification deleted.'})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def unread_notification_count(request):
    count = Notification.objects.filter(user=request.user, read=False).count()
    return Response({'unread_count': count})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mark_all_notifications_read(request):
    Notification.objects.filter(user=request.user, read=False).update(read=True)
    return Response({'detail': 'All notifications marked as read.'}, status=status.HTTP_200_OK)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_all_notifications(request):
    Notification.objects.filter(user=request.user).delete()
    return Response({'detail': 'All notifications deleted.'}, status=status.HTTP_200_OK)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_notification(request, notification_id):
    try:
        notification = Notification.objects.get(id=notification_id, user=request.user)
        notification.delete()
        return Response({'detail': 'Notification deleted.'}, status=status.HTTP_200_OK)
    except Notification.DoesNotExist:
        return Response({'detail': 'Notification not found.'}, status=status.HTTP_404_NOT_FOUND)


# ──────────────────────────────────────────────
# WALLET / ETH
# ──────────────────────────────────────────────

@api_view(['GET'])
def create_ethereum_wallet(request):
    acct = Account.create()
    return Response({'address': acct.address, 'private_key': acct.key.hex()})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_wallet(request):
    wallet_address = request.data.get('wallet_address')
    if not wallet_address:
        return Response({'detail': 'Wallet address is required.'}, status=status.HTTP_400_BAD_REQUEST)
    request.user.wallet_address = wallet_address
    request.user.save()
    return Response({'detail': 'Wallet address saved successfully.'}, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_wallet(request):
    wallet = request.data.get('wallet_address')
    if not wallet:
        return Response({'error': 'Wallet required'}, status=400)
    request.user.wallet_address = wallet
    request.user.save()
    return Response({'success': True, 'wallet_address': request.user.wallet_address})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def send_eth_view(request):
    recipient = request.data.get('recipient_address')
    amount = request.data.get('amount')
    if not recipient or not amount:
        return Response({'detail': 'Recipient address and amount are required.'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        value = w3.toWei(float(amount), 'ether')
        nonce = w3.eth.get_transaction_count(SENDER_ADDRESS)
        tx = {'nonce': nonce, 'to': recipient, 'value': value, 'gas': 21000, 'gasPrice': w3.toWei('50', 'gwei')}
        signed = w3.eth.account.sign_transaction(tx, private_key=SENDER_PRIVATE_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed.rawTransaction)
        return Response({'detail': 'Transaction sent', 'tx_hash': tx_hash.hex()}, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({'detail': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ──────────────────────────────────────────────
# STRIPE / SUBSCRIPTIONS
# ──────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_subscription(request):
    plan = request.data.get('plan')
    if plan not in STRIPE_PRICES:
        return Response({'error': 'Invalid plan. Choose starter or pro.'}, status=400)
    if not STRIPE_PRICES[plan]:
        return Response({'error': f'STRIPE_{plan.upper()}_PRICE_ID not configured.'}, status=500)

    user = request.user
    if not getattr(user, 'stripe_customer_id', None):
        customer = stripe.Customer.create(email=user.email, metadata={'user_id': user.id, 'username': user.username})
        user.stripe_customer_id = customer.id
        user.save()

    try:
        session = stripe.checkout.Session.create(
            customer=user.stripe_customer_id,
            payment_method_types=['card'],
            line_items=[{'price': STRIPE_PRICES[plan], 'quantity': 1}],
            mode='subscription',
            success_url=f"{settings.FRONTEND_URL}/pricing?success=true&plan={plan}",
            cancel_url=f"{settings.FRONTEND_URL}/pricing?cancelled=true",
            metadata={'user_id': str(user.id), 'plan': plan},
        )
        return Response({'checkout_url': session.url})
    except Exception as e:
        traceback.print_exc()
        return Response({'error': str(e)}, status=500)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cancel_plan(request):
    user = request.user
    if not getattr(user, 'stripe_customer_id', None):
        return Response({'error': 'No active subscription found.'}, status=400)
    try:
        subscriptions = stripe.Subscription.list(customer=user.stripe_customer_id, status='active', limit=1)
        if not subscriptions.data:
            return Response({'error': 'No active subscription found.'}, status=400)
        stripe.Subscription.modify(subscriptions.data[0].id, cancel_at_period_end=True)
        return Response({'detail': 'Subscription will cancel at end of billing period.'})
    except stripe.error.StripeError as e:
        return Response({'error': str(e)}, status=400)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_plan(request):
    from .limits import can_post, is_first_month
    allowed, reason, limit, current = can_post(request.user)
    return Response({
        'name': getattr(request.user, 'plan', 'free'),
        'posts_used': current,
        'posts_limit': limit,
        'can_post': allowed,
        'reason': reason,
        'expires_at': getattr(request.user, 'plan_expires_at', None),
        'is_first_month': is_first_month(request.user),
    })


@csrf_exempt
def subscription_webhook(request):
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    secret = os.environ.get('STRIPE_WEBHOOK_SECRET')

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, secret)
    except ValueError:
        return JsonResponse({'error': 'Invalid payload'}, status=400)
    except stripe.error.SignatureVerificationError:
        return JsonResponse({'error': 'Invalid signature'}, status=400)

    print("STRIPE EVENT:", event['type'])

    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        user_id = session.get('metadata', {}).get('user_id')
        plan_name = session.get('metadata', {}).get('plan')
        if user_id and plan_name:
            try:
                user = CustomUser.objects.get(id=user_id)
                plan_obj = SubscriptionPlan.objects.get(name=plan_name)
                subscription, _ = UserSubscription.objects.get_or_create(user=user)
                subscription.plan = plan_obj
                subscription.is_active = True
                subscription.start_date = timezone.now()
                subscription.end_date = timezone.now() + timedelta(days=plan_obj.duration_days)
                subscription.stripe_checkout_session_id = session.get('id')
                subscription.stripe_subscription_id = session.get('subscription')
                subscription.save()
                print(f"SUBSCRIPTION ACTIVATED: {user.username} -> {plan_obj.name}")
            except CustomUser.DoesNotExist:
                print("USER NOT FOUND")
            except SubscriptionPlan.DoesNotExist:
                print("PLAN NOT FOUND:", plan_name)
            except Exception as e:
                print("WEBHOOK ERROR:", str(e))

    elif event['type'] == 'invoice.payment_succeeded':
        customer_id = event['data']['object'].get('customer')
        if customer_id:
            try:
                user = CustomUser.objects.get(stripe_customer_id=customer_id)
                user.plan_expires_at = timezone.now() + timedelta(days=30)
                user.save()
                print(f"PLAN RENEWED: {user.username}")
            except CustomUser.DoesNotExist:
                pass

    elif event['type'] in ('customer.subscription.deleted', 'invoice.payment_failed'):
        customer_id = event['data']['object'].get('customer')
        if customer_id:
            try:
                user = CustomUser.objects.get(stripe_customer_id=customer_id)
                user.plan = 'free'
                user.plan_expires_at = None
                user.save()
                print(f"PLAN CANCELLED: {user.username}")
            except CustomUser.DoesNotExist:
                pass

    return JsonResponse({'status': 'ok'})


# ──────────────────────────────────────────────
# RAZORPAY
# ──────────────────────────────────────────────

RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', '')
RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', '')
RAZORPAY_WEBHOOK_SECRET = os.environ.get('RAZORPAY_WEBHOOK_SECRET', '')

RAZORPAY_MAX_ORDER_PAISE = int(os.environ.get('RAZORPAY_MAX_ORDER_PAISE', 1000000000))  # ₹10,00,00,000 sanity ceiling

USD_INR_CACHE_KEY = 'fx:usd_inr_rate'
USD_INR_CACHE_TTL = 6 * 60 * 60


def _usd_to_inr(usd_amount):
    """
    Converts a USD amount to INR using a live spot rate (frankfurter.dev),
    cached under USD_INR_CACHE_KEY for USD_INR_CACHE_TTL seconds.

    CHANGED — this function was called from both
    _create_subscription_razorpay_order() and create_razorpay_order()
    but was never actually defined anywhere in this file, which meant
    every Razorpay order (item purchase or subscription) hit a
    NameError and 500'd before ever reaching Razorpay. USD_INR_CACHE_KEY
    / USD_INR_CACHE_TTL just above were already sitting there unused —
    clearly meant for this — so this reuses them rather than adding new
    constants. Mirrors _usd_to_eth_price()'s error-handling convention:
    raises RuntimeError instead of silently defaulting to a guessed
    rate, since callers price real payments off this and a silent
    fallback would silently mis-price every order.
    """
    rate = cache.get(USD_INR_CACHE_KEY)
    if rate is None:
        try:
            resp = requests.get(
                'https://api.frankfurter.dev/v1/latest',
                params={'base': 'USD', 'symbols': 'INR'},
                timeout=8,
            )
            resp.raise_for_status()
            rate = resp.json().get('rates', {}).get('INR')
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f'Could not reach the USD/INR price feed: {e}')
        if not rate:
            raise RuntimeError('USD/INR rate unavailable from price feed.')
        cache.set(USD_INR_CACHE_KEY, rate, USD_INR_CACHE_TTL)
    return usd_amount * rate


# Both models this flow can sell. 'post' is the default for backward
# compatibility with the existing frontend, which sends post_id.
PURCHASABLE_MODELS = {
    'post': Post,
    'artwork': Artwork,
}

# ── Razorpay: subscriptions ─────────────────────────────────────────────
# Subscriptions don't have a DB row the way Post/Artwork do (CustomUser.plan
# is just a CharField), so they skip _resolve_purchasable entirely. The
# order->plan mapping lives in cache between order creation and
# verification; the webhook's own `notes` payload is the durable fallback
# if the browser tab closes before the client-side verify call fires.

SUBSCRIPTION_PLAN_PRICES_USD = {
    'starter_monthly': 9,
    'starter_annual': 86,  # matches "$86/yr" on PricingPage, not 7*12
    'pro_monthly': 24,
    'pro_annual': 230,  # matches "$230/yr" on PricingPage
}

SUBSCRIPTION_DURATION_DAYS = {
    'monthly': 30,
    'annual': 365,
}

RAZORPAY_PENDING_SUB_PREFIX = 'razorpay:pending_sub:'
RAZORPAY_PENDING_SUB_TTL = 24 * 60 * 60  # order should be paid well within a day


def _parse_plan_key(plan_key):
    """'starter_monthly' -> ('starter', 'monthly'). (None, None) if malformed."""
    parts = (plan_key or '').rsplit('_', 1)
    if len(parts) != 2 or parts[1] not in SUBSCRIPTION_DURATION_DAYS:
        return None, None
    return parts[0], parts[1]


def _create_subscription_razorpay_order(request, plan_key):
    price_usd = SUBSCRIPTION_PLAN_PRICES_USD.get(plan_key)
    plan_name, billing = _parse_plan_key(plan_key)

    if price_usd is None or plan_name not in (CustomUser.PLAN_STARTER, CustomUser.PLAN_PRO):
        return Response({'error': f'Unknown plan "{plan_key}".'}, status=400)

    try:
        price_inr = _usd_to_inr(price_usd)
    except RuntimeError as e:
        return Response({'error': str(e)}, status=502)

    amount_paise = int(round(price_inr * 100))

    try:
        resp = requests.post(
            'https://api.razorpay.com/v1/orders',
            auth=_razorpay_auth(),
            json={
                'amount': amount_paise,
                'currency': 'INR',
                'receipt': f'sub_{request.user.id}_{plan_key}_{int(time.time())}',
                'notes': {
                    'content_type': 'subscription',
                    'plan_key': plan_key,
                    'user_id': str(request.user.id),
                },
            },
            timeout=10,
        )
        resp.raise_for_status()
        order = resp.json()
    except requests.exceptions.HTTPError as e:
        try:
            description = e.response.json().get('error', {}).get('description', str(e))
        except Exception:
            description = str(e)
        print(f"[create_subscription_order] Razorpay rejected order: {description}")
        return Response({'error': f'Razorpay: {description}'}, status=400)
    except requests.exceptions.RequestException as e:
        print(f"[create_subscription_order] Razorpay network error: {e}")
        return Response({'error': f'Could not create Razorpay order: {e}'}, status=502)

    cache.set(
        RAZORPAY_PENDING_SUB_PREFIX + order['id'],
        {'user_id': request.user.id, 'plan_key': plan_key},
        RAZORPAY_PENDING_SUB_TTL,
    )

    return Response({
        'order_id': order['id'],
        'amount': order['amount'],
        'currency': order['currency'],
        'key': RAZORPAY_KEY_ID,
        'content_type': 'subscription',
        'item_id': plan_key,
        'name': 'Controlled Motives',
        'description': f'{plan_name.capitalize()} plan — {billing} billing',
    })


def _apply_subscription_plan(user_id, plan_key, payment_id):
    plan_name, billing = _parse_plan_key(plan_key)
    if plan_name is None:
        print(f"[_apply_subscription_plan] bad plan_key {plan_key!r}, skipping")
        return
    try:
        user = CustomUser.objects.get(id=user_id)
    except CustomUser.DoesNotExist:
        print(f"[_apply_subscription_plan] user {user_id} not found")
        return

    user.plan = plan_name
    user.plan_expires_at = timezone.now() + timedelta(days=SUBSCRIPTION_DURATION_DAYS[billing])
    user.save(update_fields=['plan', 'plan_expires_at'])
    print(f"[_apply_subscription_plan] {user.username} -> {plan_name} ({billing}), payment {payment_id}")


def _razorpay_auth():
    return (RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)


ETH_USD_CACHE_KEY = 'fx:eth_usd_rate'
ETH_USD_CACHE_TTL = 5 * 60
ETH_USD_STALE_KEY = ETH_USD_CACHE_KEY + ':stale'


def _fetch_eth_usd_coingecko():
    resp = requests.get(
        'https://api.coingecko.com/api/v3/simple/price',
        params={'ids': 'ethereum', 'vs_currencies': 'usd'},
        timeout=8,
    )
    resp.raise_for_status()
    return resp.json().get('ethereum', {}).get('usd')


def _fetch_eth_usd_binance():
    resp = requests.get(
        'https://api.binance.com/api/v3/ticker/price',
        params={'symbol': 'ETHUSDT'},
        timeout=8,
    )
    resp.raise_for_status()
    price = resp.json().get('price')
    return float(price) if price else None


def _fetch_eth_usd_coinbase():
    resp = requests.get(
        'https://api.coinbase.com/v2/prices/ETH-USD/spot',
        timeout=8,
    )
    resp.raise_for_status()
    amount = resp.json().get('data', {}).get('amount')
    return float(amount) if amount else None


def _fetch_eth_usd_kraken():
    resp = requests.get(
        'https://api.kraken.com/0/public/Ticker',
        params={'pair': 'ETHUSD'},
        timeout=8,
    )
    resp.raise_for_status()
    result = resp.json().get('result', {})
    pair_data = next(iter(result.values()), None)  # Kraken keys the pair name oddly (XETHZUSD) — take whatever's there
    price = pair_data.get('c', [None])[0] if pair_data else None  # 'c' = last trade closed [price, lot volume]
    return float(price) if price else None


# Tried in order — first successful (non-None, no exception) result wins.
# All four are public/keyless with much higher practical rate limits than
# CoinGecko's anonymous tier, so a single provider having a bad moment
# (rate limit, outage) no longer fails every mint.
_ETH_USD_PROVIDERS = [
    ('coingecko', _fetch_eth_usd_coingecko),
    ('binance', _fetch_eth_usd_binance),
    ('coinbase', _fetch_eth_usd_coinbase),
    ('kraken', _fetch_eth_usd_kraken),
]


def _usd_to_eth_price(usd_amount):
    """
    Converts a USD amount to ETH using a live spot price. Raises rather
    than silently falling back to a guessed number — minting a voucher
    with the wrong unit (USD treated as ETH) is worse than failing the
    mint outright.

    CHANGED — walks a chain of independent providers (CoinGecko, Binance,
    Coinbase, Kraken) instead of only CoinGecko, and caches whichever
    rate succeeds. CoinGecko's anonymous tier rate-limits aggressively
    (sometimes shared across all of Render's egress IPs on non-dedicated
    plans, independent of this app's own call volume), so relying on it
    alone meant a sustained CoinGecko outage/block failed every mint with
    no recourse. The other three are keyless with much higher practical
    limits and serve as real fallbacks, not just retries of the same
    provider.
    """
    eth_usd = cache.get(ETH_USD_CACHE_KEY)

    if eth_usd is None:
        errors = []
        for name, fetch in _ETH_USD_PROVIDERS:
            try:
                eth_usd = fetch()
                if eth_usd:
                    break
            except requests.exceptions.RequestException as e:
                errors.append(f'{name}: {e}')
                eth_usd = None

        if not eth_usd:
            eth_usd = cache.get(ETH_USD_STALE_KEY)
            if not eth_usd:
                detail = '; '.join(errors) if errors else 'no provider returned a price'
                raise RuntimeError(f'Could not reach any ETH price feed: {detail}')
        else:
            cache.set(ETH_USD_CACHE_KEY, eth_usd, ETH_USD_CACHE_TTL)
            cache.set(ETH_USD_STALE_KEY, eth_usd, None)  # no expiry — last-known-good

    return usd_amount / eth_usd


def _resolve_purchasable(content_type, item_id):
    """Returns (obj_or_None, model_or_None). model is None only for an
    unrecognized content_type; obj is None when the id doesn't exist."""
    model = PURCHASABLE_MODELS.get(content_type)
    if model is None:
        return None, None
    try:
        return model.objects.get(id=item_id), model
    except model.DoesNotExist:
        return None, model


def _is_sold(obj, model):
    if model is Post:
        return obj.mint_status == 'minted'
    # Artwork — assumes an is_sold boolean, matching buy_artwork's
    # existing `if artwork.is_sold:` check elsewhere in this file.
    return bool(getattr(obj, 'is_sold', False))


def _mark_sold(obj, model, payment_id):
    """Idempotent — safe to call from both verify and the webhook."""
    if _is_sold(obj, model):
        return

    if model is Post:
        from .emails import send_purchase_confirmation_email, send_collector_welcome_email

        obj.transaction_id = payment_id
        obj.mint_date = timezone.now()
        obj.mint_status = 'minted'
        obj.is_for_sale = False
        obj.save(update_fields=['transaction_id', 'mint_date', 'mint_status', 'is_for_sale'])

        buyer = obj.buyer
        if buyer and buyer.email:
            try:
                if not getattr(buyer, 'is_collector', False):
                    buyer.is_collector = True
                    buyer.save()
                    send_collector_welcome_email(buyer, obj)
                else:
                    send_purchase_confirmation_email(buyer, obj)
            except Exception as e:
                print(f"Purchase email error: {e}")
    else:
        # Artwork — mirrors the Post case without the mint/NFT-specific
        # fields, which don't apply here.
        obj.is_sold = True
        obj.is_for_sale = False
        if hasattr(obj, 'razorpay_payment_id'):
            obj.razorpay_payment_id = payment_id
        obj.save()


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_razorpay_order(request):
    """
    Creates a Razorpay Order for either a Post or an Artwork's asking
    price, or (via content_type='subscription') a plan upgrade. Accepts
    content_type ('post' | 'artwork' | 'subscription', default 'post') +
    item_id, but also still accepts the older post_id/artwork_id keys
    for backward compatibility with any caller that hasn't been updated.
    """
    try:
        if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
            return Response({'error': 'Razorpay is not configured on the server.'}, status=500)

        content_type = request.data.get('content_type', 'post')
        item_id = (
                request.data.get('item_id')
                or request.data.get('post_id')
                or request.data.get('artwork_id')
        )

        if content_type == 'subscription':
            return _create_subscription_razorpay_order(request, item_id)

        obj, model = _resolve_purchasable(content_type, item_id)
        if model is None:
            return Response({'error': f'Unknown content_type "{content_type}".'}, status=400)
        if obj is None:
            return Response({'error': f'{content_type.capitalize()} not found.'}, status=404)

        if not obj.is_for_sale or _is_sold(obj, model):
            return Response({'error': 'This piece is no longer available.'}, status=400)
        if not obj.price:
            return Response({'error': 'This item has no price set.'}, status=400)

        try:
            price_inr = _usd_to_inr(float(obj.price))
        except RuntimeError as e:
            return Response({'error': str(e)}, status=502)

        amount_paise = int(round(price_inr * 100))

        if amount_paise < 100:
            return Response({'error': 'Converted price is below the minimum payable amount.'}, status=400)

        if amount_paise > RAZORPAY_MAX_ORDER_PAISE:
            print(
                f"[create_razorpay_order] amount {amount_paise} paise "
                f"(₹{amount_paise / 100:.2f}) exceeds configured cap {RAZORPAY_MAX_ORDER_PAISE}."
            )
            return Response({
                'error': (
                    f'This item (₹{amount_paise / 100:,.2f}) exceeds the current maximum order '
                    'amount for this Razorpay account.'
                )
            }, status=400)

        try:
            resp = requests.post(
                'https://api.razorpay.com/v1/orders',
                auth=_razorpay_auth(),
                json={
                    'amount': amount_paise,
                    'currency': 'INR',
                    'receipt': f'{content_type}_{obj.id}',
                    'notes': {
                        'content_type': content_type,
                        'item_id': str(obj.id),
                        'buyer_id': str(request.user.id),
                    },
                },
                timeout=10,
            )
            resp.raise_for_status()
            order = resp.json()
        except requests.exceptions.HTTPError as e:
            try:
                detail = e.response.json().get('error', {})
                description = detail.get('description', str(e))
            except Exception:
                description = str(e)
            print(f"[create_razorpay_order] Razorpay rejected order: {description}")
            # CHANGED — log the attempt even though no order was ever
            # created. This is the "tried to buy, Razorpay said no" case —
            # bad card details caught at order-creation time, account
            # restrictions, etc. Previously invisible anywhere.
            PurchaseAttemptLog.objects.create(
                user=request.user,
                content_type=content_type,
                item_id=str(obj.id),
                amount_inr=Decimal(str(price_inr)),
                status=PurchaseAttemptLog.Status.ORDER_FAILED,
                failure_reason=description,
            )
            return Response({'error': f'Razorpay: {description}'}, status=400)
        except requests.exceptions.RequestException as e:
            print(f"[create_razorpay_order] Razorpay network error: {e}")
            PurchaseAttemptLog.objects.create(
                user=request.user,
                content_type=content_type,
                item_id=str(obj.id),
                amount_inr=Decimal(str(price_inr)),
                status=PurchaseAttemptLog.Status.ORDER_FAILED,
                failure_reason=f"Network error: {e}",
            )
            return Response({'error': f'Could not create Razorpay order: {e}'}, status=502)

        obj.buyer = request.user
        if hasattr(obj, 'razorpay_order_id'):
            obj.razorpay_order_id = order['id']
        if model is Post:
            obj.mint_status = 'pending'
        obj.save()

        # CHANGED — this is the main new signal: an order was actually
        # created, meaning this user genuinely attempted to buy this item.
        # Queryable by email (via .user.email), item, or date from here.
        PurchaseAttemptLog.objects.create(
            user=request.user,
            content_type=content_type,
            item_id=str(obj.id),
            razorpay_order_id=order['id'],
            amount_inr=Decimal(str(price_inr)),
            status=PurchaseAttemptLog.Status.ORDER_CREATED,
        )

        return Response({
            'order_id': order['id'],
            'amount': order['amount'],
            'currency': order['currency'],
            'key': RAZORPAY_KEY_ID,
            'content_type': content_type,
            'item_id': obj.id,
            'post_id': obj.id if model is Post else None,  # back-compat for old callers
            'artwork_id': obj.id if model is Artwork else None,  # back-compat, mirrors post_id
            'name': 'Controlled Motives',
            'description': getattr(obj, 'title', '') or '',
        })

    except Exception as e:
        traceback.print_exc()
        return Response({'error': f'Unexpected server error: {e}'}, status=500)


def _update_attempt_log(order_id, **fields):
    """
    Best-effort update of the PurchaseAttemptLog row for this order_id.
    Swallows DoesNotExist/MultipleObjectsReturned rather than raising —
    losing a status update on the attempt log must never break the real
    payment-verification flow it's attached to.
    """
    try:
        log = PurchaseAttemptLog.objects.filter(razorpay_order_id=order_id).latest('created_at')
    except PurchaseAttemptLog.DoesNotExist:
        return
    for field, value in fields.items():
        setattr(log, field, value)
    log.save(update_fields=list(fields.keys()) + ["updated_at"])


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def verify_razorpay_payment(request):
    order_id = request.data.get('razorpay_order_id')
    payment_id = request.data.get('razorpay_payment_id')
    signature = request.data.get('razorpay_signature')

    if not (order_id and payment_id and signature):
        return Response({'error': 'Missing Razorpay verification fields.'}, status=400)

    obj, model = None, None
    for candidate_model in (Post, Artwork):
        found = candidate_model.objects.filter(razorpay_order_id=order_id).first()
        if found:
            obj, model = found, candidate_model
            break

    if obj is None:
        # No Post/Artwork carries this order id — check whether it's a
        # pending subscription order instead (see _create_subscription_
        # razorpay_order, which stashes {user_id, plan_key} in cache).
        pending = cache.get(RAZORPAY_PENDING_SUB_PREFIX + order_id)
        if pending is None:
            return Response({'error': 'No item matches this order.'}, status=404)
        if pending['user_id'] != request.user.id:
            return Response({'error': 'This order does not belong to you.'}, status=403)

        expected = hmac.new(
            RAZORPAY_KEY_SECRET.encode(),
            msg=f'{order_id}|{payment_id}'.encode(),
            digestmod=hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return Response({'error': 'Signature verification failed.'}, status=400)

        _apply_subscription_plan(pending['user_id'], pending['plan_key'], payment_id)
        cache.delete(RAZORPAY_PENDING_SUB_PREFIX + order_id)
        return Response({'ok': True, 'plan_key': pending['plan_key']})

    if obj.buyer_id != request.user.id:
        return Response({'error': 'This order does not belong to you.'}, status=403)

    expected = hmac.new(
        RAZORPAY_KEY_SECRET.encode(),
        msg=f'{order_id}|{payment_id}'.encode(),
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, signature):
        # CHANGED — previously silent. Now recorded: this buyer's browser
        # claimed a payment_id that doesn't match what Razorpay signed for
        # this order. Legitimate cause is almost always a client bug/replay,
        # not fraud, but you want it visible either way.
        _update_attempt_log(
            order_id,
            status=PurchaseAttemptLog.Status.SIGNATURE_MISMATCH,
            razorpay_payment_id=payment_id,
            failure_reason="HMAC signature did not match.",
        )
        return Response({'error': 'Signature verification failed.'}, status=400)

    _mark_sold(obj, model, payment_id)

    # CHANGED — mark the attempt as settled. _mark_sold's own idempotent
    # guard means this is safe to run again if the webhook also fires for
    # the same order; _update_attempt_log just re-writes the same status.
    _update_attempt_log(
        order_id,
        status=PurchaseAttemptLog.Status.PAYMENT_CAPTURED,
        razorpay_payment_id=payment_id,
    )

    serializer_cls = PostSerializer if model is Post else ArtworkSerializer
    serializer = serializer_cls(obj, context={'request': request})
    return Response(serializer.data)


@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny])
def razorpay_webhook(request):
    signature = request.META.get('HTTP_X_RAZORPAY_SIGNATURE')
    if not signature or not RAZORPAY_WEBHOOK_SECRET:
        return Response({'error': 'Webhook not configured or signature missing.'}, status=400)

    body = request.body
    expected = hmac.new(RAZORPAY_WEBHOOK_SECRET.encode(), msg=body, digestmod=hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return Response({'error': 'Invalid webhook signature.'}, status=400)

    event = request.data
    event_type = event.get('event')
    payload = event.get('payload', {}).get('payment', {}).get('entity', {})
    order_id = payload.get('order_id')
    payment_id = payload.get('id')
    notes = payload.get('notes', {}) or {}
    content_type = notes.get('content_type', 'post')
    error_description = payload.get('error_description', '')

    if not order_id:
        return Response({'ok': True, 'ignored': True})

    if content_type == 'subscription':
        plan_key = notes.get('plan_key')
        user_id = notes.get('user_id')
        if event_type == 'payment.captured' and plan_key and user_id:
            _apply_subscription_plan(int(user_id), plan_key, payment_id)
            cache.delete(RAZORPAY_PENDING_SUB_PREFIX + order_id)
        return Response({'ok': True})

    model = PURCHASABLE_MODELS.get(content_type, Post)
    obj = model.objects.filter(razorpay_order_id=order_id).first()
    if not obj:
        return Response({'ok': True, 'ignored': True})

    if event_type == 'payment.captured':
        _mark_sold(obj, model, payment_id)
        # CHANGED — same idempotent update as verify_razorpay_payment.
        # Covers the case where the webhook (not the frontend verify call)
        # is what actually confirms the sale — e.g. the buyer closed the
        # tab right after paying.
        _update_attempt_log(
            order_id,
            status=PurchaseAttemptLog.Status.PAYMENT_CAPTURED,
            razorpay_payment_id=payment_id,
        )
    elif event_type == 'payment.failed':
        if not _is_sold(obj, model):
            obj.is_for_sale = True
            if model is Post:
                obj.mint_status = 'failed'
            obj.save()
        # CHANGED — this is the main gap being closed: a declined card or
        # abandoned checkout after the order was created now shows up as
        # PAYMENT_FAILED instead of vanishing with no trace.
        _update_attempt_log(
            order_id,
            status=PurchaseAttemptLog.Status.PAYMENT_FAILED,
            razorpay_payment_id=payment_id or "",
            failure_reason=error_description or "Payment failed (no reason given by Razorpay).",
        )

    return Response({'ok': True})


# ──────────────────────────────────────────────
# SEARCH / MISC
# ──────────────────────────────────────────────

class CustomPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


@api_view(['GET'])
def search(request):
    query = request.GET.get('q', '')
    if not query:
        return Response({'detail': 'Search query parameter is required.'}, status=status.HTTP_400_BAD_REQUEST)

    page = request.GET.get('page', 1)
    page_size = request.GET.get('page_size', 10)
    cache_key = build_key("search", q=query.lower(), page=page, page_size=page_size)
    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached)

    artworks = Artwork.objects.filter(Q(title__icontains=query))

    # CHANGED — Bloom pre-check before the username query.
    if might_contain(query):
        users = CustomUser.objects.filter(username__icontains=query)
    else:
        users = CustomUser.objects.none()

    paginator = CustomPagination()
    result = {
        'artworks': [{'id': a.id, 'title': a.title} for a in paginator.paginate_queryset(artworks, request)],
        'users': [{'id': u.id, 'username': u.username} for u in paginator.paginate_queryset(users, request)],
    }
    response = paginator.get_paginated_response(result)
    cache.set(cache_key, response.data, TTL["search"])
    return response


@api_view(['GET'])
@permission_classes([AllowAny])
def search_users(request):
    q = request.GET.get('q', '').strip()
    if not q:
        return Response({'results': []})

    cache_key = build_key("search", users=q.lower())
    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached)

    # CHANGED — Bloom pre-check. This is the main payoff.
    if not might_contain(q):
        payload = {'results': []}
        cache.set(cache_key, payload, TTL["search"])
        return Response(payload)

    users = CustomUser.objects.filter(username__icontains=q).select_related('artist')[:10]
    results = []
    for u in users:
        pic = None
        try:
            if u.artist and u.artist.profile_picture:
                pic = get_file_url(u.artist.profile_picture, request)
        except Artist.DoesNotExist:
            pic = None
        if not pic:
            pic = u.profile_image_url
        results.append({
            'id': u.id,
            'username': u.username,
            'profile_image_url': pic,
            'user_type': u.user_type,
            'gallery_name': u.gallery_name,
            'city': u.city,
            'is_verified': u.is_verified,
        })

    payload = {'results': results}
    cache.set(cache_key, payload, TTL["search"])
    return Response(payload)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def buy_artwork(request, artwork_id):
    try:
        artwork = Artwork.objects.get(id=artwork_id)
        if artwork.is_sold:
            return Response({'detail': 'Artwork is already sold.'}, status=status.HTTP_400_BAD_REQUEST)
        metamask_tx = request.data.get('metamask_tx')
        contract_address = request.data.get('contract_address')
        if not metamask_tx or not contract_address:
            return Response({'detail': 'Metamask transaction or contract address missing.'},
                            status=status.HTTP_400_BAD_REQUEST)
        artwork.buyer = request.user
        artwork.contract_address = contract_address
        artwork.save()
        return Response({'detail': 'Purchase initiated.'}, status=status.HTTP_200_OK)
    except Artwork.DoesNotExist:
        return Response({'detail': 'Artwork not found.'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def process_payment(request, artwork_id, price):
    try:
        response = requests.get('https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd')
        eth_price = response.json().get('ethereum', {}).get('usd')
        if not eth_price:
            return Response({'detail': 'Could not fetch ETH price.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        eth_amount = price / eth_price
        return Response({'usd_price': price, 'eth_price': eth_price, 'eth_amount': eth_amount},
                        status=status.HTTP_200_OK)
    except requests.exceptions.RequestException as e:
        return Response({'detail': f'Error: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def submit_feedback(request):
    try:
        content = request.data.get('content')
        rating = request.data.get('rating', None)
        if not content:
            return Response({'detail': 'Content is required.'}, status=status.HTTP_400_BAD_REQUEST)
        Feedback.objects.create(user=request.user, comment=content, rating=rating or 1)
        return Response({'detail': 'Feedback submitted successfully.'}, status=status.HTTP_201_CREATED)
    except Exception as e:
        return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def subscribe(request, plan_id):
    try:
        plan = ExhibitionPlan.objects.get(id=plan_id)
        end_date = timezone.now() + timedelta(days=plan.duration_days)
        UserSubscription.objects.create(user=request.user, plan=plan, end_date=end_date, is_active=True)
        return Response({'detail': 'Successfully subscribed.'}, status=status.HTTP_201_CREATED)
    except ExhibitionPlan.DoesNotExist:
        return Response({'detail': 'Exhibition plan not found.'}, status=status.HTTP_404_NOT_FOUND)


def get_behance_artworks(request):
    file_path = os.path.join("media", "behance_artworks.json")
    try:
        with open(file_path, "r") as f:
            data = json.load(f)
        return JsonResponse(data, safe=False)
    except FileNotFoundError:
        return JsonResponse({"error": "File not found"}, status=404)


@api_view(['GET'])
@permission_classes([AllowAny])
def pexels_videos(request):
    api_key = getattr(settings, 'PEXELS_API_KEY', None)
    if not api_key:
        return Response({'error': 'Pexels API key not configured'}, status=500)

    art_variants = ["digital art", "abstract art", "painting", "aesthetic", "creative visuals", "design",
                    "colorful art"]
    default_queries = ["nature", "fitness", "food", "travel"]
    query_pool = ["art"] + art_variants + default_queries
    weights = [5] + [3] * len(art_variants) + [1] * len(default_queries)
    query = choices(query_pool, weights=weights, k=1)[0]

    per_page = int(request.GET.get('per_page', 10))
    page = int(request.GET.get('page', 1))

    try:
        res = requests.get(
            'https://api.pexels.com/videos/search',
            headers={'Authorization': api_key},
            params={'query': query, 'per_page': per_page, 'page': page},
            timeout=10,
        )
        res.raise_for_status()
        data = res.json()
    except requests.exceptions.Timeout:
        return Response({'error': 'Pexels request timed out'}, status=504)
    except requests.exceptions.RequestException as e:
        return Response({'error': str(e)}, status=502)

    if 'videos' in data:
        random.shuffle(data['videos'])
    return Response({'query_used': query, 'results': data}, status=200)


# ──────────────────────────────────────────────
# SAVED ARTWORKS
# ──────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def toggle_save_artwork(request, artwork_id):
    saved, created = SavedArtwork.objects.get_or_create(user=request.user, artwork_id=artwork_id)
    if not created:
        saved.delete()
        return Response({'saved': False})
    return Response({'saved': True})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def saved_artworks(request):
    ids = SavedArtwork.objects.filter(user=request.user).values_list('artwork_id', flat=True)
    all_items = load_catalogue()
    id_set = set(ids)
    items = [i for i in all_items if str(i.get('id')) in id_set]
    return Response(items)


# ──────────────────────────────────────────────
# CATALOGUE / INGEST
# ──────────────────────────────────────────────

class CatalogueView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, artwork_id=None):
        if artwork_id:
            cache_key = build_key("homepage", artwork_id=artwork_id)
            cached = cache.get(cache_key)
            if cached is not None:
                if cached == {}:
                    return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)
                return _edge_cacheable(Response(cached))  # CHANGED

            items = load_catalogue()
            match = next((i for i in items if i.get("id") == artwork_id), None)
            if not match:
                # Cache the miss too, briefly — a short TTL here still
                # absorbs repeated hits on a bad/typo'd id without
                # risking a real item staying "not found" for long.
                cache.set(cache_key, {}, 30)
                return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)

            category = match.get("category")
            same = [i for i in items if i.get("id") != artwork_id and i.get("category") == category]
            other = [i for i in items if i.get("id") != artwork_id and i.get("category") != category]
            payload = {**match, "recommendations": (same + other)[:20]}
            cache.set(cache_key, payload, TTL["homepage"])
            return _edge_cacheable(Response(payload))  # CHANGED

        page = int(request.GET.get("page", 1))
        per_page = min(int(request.GET.get("per_page", 24)), 100)
        category = request.GET.get("category", "All")
        q = request.GET.get("q", "").strip().lower()

        cache_key = build_key("homepage", page=page, per_page=per_page, category=category, q=q)
        cached = cache.get(cache_key)
        if cached is not None:
            return _edge_cacheable(Response(cached))  # CHANGED

        items = load_catalogue()
        if q:
            items = [i for i in items if q in (i.get("title") or "").lower() or q in (i.get("artist") or "").lower()]
        elif category != "All":
            cat_lower = category.lower()
            items = [i for i in items if cat_lower in (i.get("category") or "").lower()]

        total = len(items)
        total_pages = max(1, -(-total // per_page))
        start = (page - 1) * per_page
        payload = {
            "total": total, "page": page, "per_page": per_page,
            "total_pages": total_pages, "items": items[start: start + per_page],
        }
        cache.set(cache_key, payload, TTL["homepage"])
        return _edge_cacheable(Response(payload))  # CHANGED


class IngestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        with _JOB_LOCK:
            if _JOB.get("running"):
                return Response({"status": "already_running", "job": _JOB}, status=status.HTTP_409_CONFLICT)
        start_ingestion_thread()
        return Response({"status": "started", "target": 700}, status=status.HTTP_202_ACCEPTED)


class IngestStatusView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        total = _JOB.get("total") or 700
        done = _JOB.get("done") or 0
        pct = round(done / total * 100, 1) if total else 0
        return Response({**_JOB, "pct": pct})


def _get_paynow_client():
    return Paynow(
        settings.PAYNOW_INTEGRATION_ID,
        settings.PAYNOW_INTEGRATION_KEY,
        settings.PAYNOW_RETURN_URL,
        settings.PAYNOW_RESULT_URL,
    )


def _credit_deposit(deposit):
    """Idempotent: only credits once, guarded by `credited`."""
    if deposit.credited:
        return
    FiatWallet.credit(deposit.user, deposit.amount_usd)
    deposit.status = Deposit.STATUS_PAID
    deposit.credited = True
    deposit.save(update_fields=['status', 'credited', 'updated_at'])


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_deposit(request):
    method = request.data.get('method')
    submethod = request.data.get('submethod')
    phone = (request.data.get('phone') or '').strip()
    amount_raw = request.data.get('amount_usd')

    if method not in (Deposit.METHOD_BINANCE, Deposit.METHOD_PAYNOW):
        return Response({'error': 'Invalid payment method.'}, status=400)

    try:
        amount = float(amount_raw)
    except (TypeError, ValueError):
        return Response({'error': 'A valid amount_usd is required.'}, status=400)
    if amount < 1 or amount > 10000:
        return Response({'error': 'Amount must be between $1.00 and $10,000.'}, status=400)

    reference = Deposit.make_reference()

    # ── Binance Pay ──────────────────────────────────────────────────────
    if method == Deposit.METHOD_BINANCE:
        deposit = Deposit.objects.create(
            user=request.user, method=method, amount_usd=amount, reference=reference,
        )
        # TODO: call Binance Pay's create-order endpoint here and fill in:
        #   deposit.prepay_id  = resp['data']['prepayId']
        #   deposit.qr_link    = resp['data']['qrcodeLink']
        #   deposit.qr_content = resp['data']['qrContent']
        #   deposit.expire_time = timezone.now() + timedelta(minutes=15)
        #   deposit.save()
        # Left unimplemented for now — the QR screen in Deposit.jsx has
        # nothing real to render against until this call is wired up.
        deposit.status = Deposit.STATUS_FAILED
        deposit.save(update_fields=['status'])
        return Response({'error': 'Binance Pay is not connected yet.'}, status=501)

    # ── Paynow ───────────────────────────────────────────────────────────
    if submethod not in dict(Deposit.SUBMETHOD_CHOICES):
        return Response({'error': 'Invalid submethod.'}, status=400)

    is_mobile = submethod in Deposit.MOBILE_SUBMETHODS
    if is_mobile and not phone:
        return Response({'error': 'A phone number is required for mobile money.'}, status=400)

    deposit = Deposit.objects.create(
        user=request.user,
        method=Deposit.METHOD_PAYNOW,
        submethod=submethod,
        amount_usd=amount,
        phone=phone if is_mobile else '',
        reference=reference,
        expire_time=timezone.now() + timedelta(minutes=10),
    )

    paynow = _get_paynow_client()
    payment = paynow.create_payment(reference, request.user.email)
    payment.add(f"Wallet deposit ({submethod})", amount)

    try:
        if is_mobile:
            provider_map = {
                Deposit.SUBMETHOD_ECOCASH: 'ecocash',
                Deposit.SUBMETHOD_ONEMONEY: 'onemoney',
                Deposit.SUBMETHOD_TELECASH: 'telecash',
            }
            paynow_response = paynow.send_mobile(payment, phone, provider_map[submethod])
        else:
            paynow_response = paynow.send(payment)

    except requests.exceptions.Timeout as e:
        error_type = 'PAYNOW_TIMEOUT'
        message = 'Paynow did not respond in time.'

    except requests.exceptions.ConnectionError as e:
        error_type = 'PAYNOW_CONNECTION_ERROR'
        message = 'Could not reach Paynow (DNS, firewall, or network egress issue on our server).'

    except requests.exceptions.HTTPError as e:
        error_type = 'PAYNOW_HTTP_ERROR'
        code = e.response.status_code if e.response is not None else '?'
        message = f'Paynow returned HTTP {code}.'

    except XMLParseError as e:
        # Paynow's API returns XML on success. If the integration ID/key is
        # wrong, Paynow often returns an HTML error/login page instead — the
        # SDK then fails to parse it as XML. This is the #1 real-world cause
        # of a persistent, unexplained failure here.
        error_type = 'PAYNOW_MALFORMED_RESPONSE'
        message = (
            'Paynow returned a response we could not parse. This almost always '
            'means PAYNOW_INTEGRATION_ID or PAYNOW_INTEGRATION_KEY is wrong, '
            'or the integration is not yet activated on your Paynow dashboard.'
        )

    except (AttributeError, TypeError) as e:
        # Usually means the installed `paynow` package version has a
        # different method signature than what this code assumes.
        error_type = 'PAYNOW_SDK_MISMATCH'
        message = f'Unexpected Paynow SDK usage: {e}'

    except Exception as e:
        error_type = 'PAYNOW_UNKNOWN'
        message = str(e) or e.__class__.__name__

    else:
        error_type = None
        message = None

    if error_type:
        tb = traceback.format_exc()
        print(f"[create_deposit] {error_type} for reference={reference}:\n{tb}")

        deposit.status = Deposit.STATUS_FAILED
        deposit.save(update_fields=['status'])

        error_body = {'error': message, 'error_type': error_type}
        if settings.DEBUG:
            error_body['traceback'] = tb
        return Response(error_body, status=502)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def deposit_status(request, reference):
    """
    Deposit.jsx polls this every 3s using order.prepay_id (== our reference).
    For Paynow we actively check the provider here rather than waiting for
    the webhook, since webhook delivery isn't guaranteed to be instant.
    """
    deposit = Deposit.objects.filter(reference=reference, user=request.user).first()
    if not deposit:
        return Response({'error': 'Deposit not found.'}, status=404)

    if deposit.status == Deposit.STATUS_PENDING and deposit.method == Deposit.METHOD_PAYNOW and deposit.poll_url:
        try:
            paynow = _get_paynow_client()
            result = paynow.check_transaction_status(deposit.poll_url)
            if result.paid:
                _credit_deposit(deposit)
            elif result.status.lower() in ('cancelled', 'disputed'):
                deposit.status = Deposit.STATUS_FAILED
                deposit.save(update_fields=['status'])
        except Exception as e:
            print(f"[deposit_status] Paynow status check failed for {reference}: {e}")

    if (
            deposit.status == Deposit.STATUS_PENDING
            and deposit.expire_time
            and timezone.now() > deposit.expire_time
    ):
        deposit.status = Deposit.STATUS_EXPIRED
        deposit.save(update_fields=['status'])

    return Response({
        'status': 'PAID' if deposit.status == Deposit.STATUS_PAID else deposit.status.upper(),
        'credited': deposit.credited,
        'amount_usd': str(deposit.amount_usd),
    })


@csrf_exempt
@api_view(['POST'])
@permission_classes([AllowAny])
def paynow_result_webhook(request):
    """
    Paynow POSTs form-encoded data here whenever a transaction's status
    changes. Rather than trust the POST body's hash directly (SDK versions
    differ on how they expose the verification helper), we re-check the
    status against Paynow's own poll_url before crediting anything.
    """
    reference = request.data.get('reference') or request.POST.get('reference')
    if not reference:
        return Response({'error': 'Missing reference.'}, status=400)

    deposit = Deposit.objects.filter(reference=reference, method=Deposit.METHOD_PAYNOW).first()
    if not deposit:
        return Response({'error': 'Unknown deposit.'}, status=404)

    if deposit.credited:
        return Response({'ok': True})  # already processed — webhook may fire more than once

    if not deposit.poll_url:
        return Response({'error': 'Deposit has no poll_url.'}, status=400)

    try:
        paynow = _get_paynow_client()
        result = paynow.check_transaction_status(deposit.poll_url)
    except Exception as e:
        return Response({'error': str(e)}, status=502)

    if result.paid:
        _credit_deposit(deposit)
    elif result.status.lower() in ('cancelled', 'disputed'):
        deposit.status = Deposit.STATUS_FAILED
        deposit.save(update_fields=['status'])

    return Response({'ok': True})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_balance(request):
    wallet, _ = FiatWallet.objects.get_or_create(user=request.user)
    return Response({'balance_usd': str(wallet.balance_usd)})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetThrottle])
def forgot_password(request):
    email = request.data.get("email", "").strip().lower()

    # Always return the same response to prevent email enumeration
    if not email:
        return Response(
            {"message": "If an account exists, a password reset email has been sent."},
            status=200,
        )

    user = CustomUser.objects.filter(email__iexact=email).first()

    if user:
        from profiles.emails import send_password_reset_email

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = PasswordResetTokenGenerator().make_token(user)

        reset_url = (
            f"https://controlledmotives.com/reset-password"
            f"?uid={uid}&token={token}"
        )

        send_password_reset_email(user, reset_url)

    return Response(
        {"message": "If an account exists, a password reset email has been sent."},
        status=200,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def reset_password(request):
    uid = request.data.get("uid")
    token = request.data.get("token")
    password = request.data.get("password")

    if not uid or not token or not password:
        return Response({"error": "Missing fields."}, status=400)

    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = CustomUser.objects.get(pk=user_id)
    except Exception:
        return Response({"error": "Invalid link."}, status=400)

    token_generator = PasswordResetTokenGenerator()

    if not token_generator.check_token(user, token):
        return Response({"error": "Invalid or expired token."}, status=400)

    user.set_password(password)
    user.save()

    return Response(
        {
            "success": True,
            "message": "Password updated successfully.",
        }
    )


COUNTRY_CURRENCY_MAP = {
    'GB': 'GBP', 'US': 'USD', 'IN': 'INR', 'EU': 'EUR',
    'DE': 'EUR', 'FR': 'EUR', 'CA': 'CAD', 'AU': 'AUD',
    'ZW': 'USD', 'ZA': 'ZAR', 'NG': 'NGN', 'AE': 'AED',
    # extend as needed — fall back to USD for anything unmapped
}

CURRENCY_SYMBOLS = {
    'GBP': '£', 'USD': '$', 'EUR': '€', 'INR': '₹',
    'CAD': 'CA$', 'AUD': 'A$', 'ZAR': 'R', 'NGN': '₦', 'AED': 'د.إ',
}


def _get_client_ip(request):
    # Render/Heroku-style proxies set X-Forwarded-For
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def _rate_cache_key(base, target):
    return f'fx:{base}:{target}'


def _get_rate(base, target):
    if base == target:
        return 1.0
    key = _rate_cache_key(base, target)
    rate = cache.get(key)
    if rate is not None:
        return rate
    resp = requests.get(
        'https://api.frankfurter.dev/v1/latest',
        params={'base': base, 'symbols': target},
        timeout=5,
    )
    resp.raise_for_status()
    rate = resp.json().get('rates', {}).get(target)
    if rate:
        cache.set(key, rate, 6 * 60 * 60)  # 6h, same TTL as your INR cache
    return rate


COUNTRY_CURRENCY_MAP = {
    'GB': 'GBP', 'US': 'USD', 'IN': 'INR', 'EU': 'EUR',
    'DE': 'EUR', 'FR': 'EUR', 'CA': 'CAD', 'AU': 'AUD',
    'ZW': 'USD', 'ZA': 'ZAR', 'NG': 'NGN', 'AE': 'AED',
    # extend as needed — fall back to USD for anything unmapped
}

CURRENCY_SYMBOLS = {
    'GBP': '£', 'USD': '$', 'EUR': '€', 'INR': '₹',
    'CAD': 'CA$', 'AUD': 'A$', 'ZAR': 'R', 'NGN': '₦', 'AED': 'د.إ',
}


def _get_client_ip(request):
    # Render/Heroku-style proxies set X-Forwarded-For
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def _rate_cache_key(base, target):
    return f'fx:{base}:{target}'


def _get_rate(base, target):
    if base == target:
        return 1.0
    key = _rate_cache_key(base, target)
    rate = cache.get(key)
    if rate is not None:
        return rate
    resp = requests.get(
        'https://api.frankfurter.dev/v1/latest',
        params={'base': base, 'symbols': target},
        timeout=5,
    )
    resp.raise_for_status()
    rate = resp.json().get('rates', {}).get(target)
    if rate:
        cache.set(key, rate, 6 * 60 * 60)  # 6h, same TTL as your INR cache
    return rate


# ── Geolocation providers ────────────────────────────────────────────────
# CHANGED — was a single call to ipapi.co, whose free tier (1,000/day)
# was fully exhausted (confirmed via logging: every request returned
# {'error': True, 'reason': 'RateLimited'}). Since the exception handler
# swallowed that and always fell back to country='GB', every visitor —
# regardless of actual location — saw GBP. Mirrors the _usd_to_eth_price
# fallback-chain pattern already used elsewhere in this file: try each
# provider in turn, first one to return a usable country code wins.
# All four below are free/keyless.

def _fetch_country_ipapi(ip):
    resp = requests.get(f'https://ipapi.co/{ip}/json/', timeout=4)
    data = resp.json()
    if data.get('error'):
        raise RuntimeError(data.get('reason', 'ipapi.co error'))
    return data.get('country_code')


def _fetch_country_ipwhois(ip):
    resp = requests.get(f'https://ipwho.is/{ip}', timeout=4)
    data = resp.json()
    if not data.get('success', True):
        raise RuntimeError(data.get('message', 'ipwho.is error'))
    return data.get('country_code')


def _fetch_country_freeipapi(ip):
    resp = requests.get(f'https://freeipapi.com/api/json/{ip}', timeout=4)
    resp.raise_for_status()
    return resp.json().get('countryCode')


def _fetch_country_ipapi_co_backup(ip):
    # ip-api.com — different service from ipapi.co despite the similar
    # name. Free tier is HTTP-only (no HTTPS without a paid key), 45
    # req/min. Kept last since plaintext HTTP is the least preferred hop,
    # but still a real, independent fallback.
    resp = requests.get(f'http://ip-api.com/json/{ip}', timeout=4)
    data = resp.json()
    if data.get('status') != 'success':
        raise RuntimeError(data.get('message', 'ip-api.com error'))
    return data.get('countryCode')


_COUNTRY_PROVIDERS = [
    ('ipapi.co', _fetch_country_ipapi),
    ('ipwho.is', _fetch_country_ipwhois),
    ('freeipapi.com', _fetch_country_freeipapi),
    ('ip-api.com', _fetch_country_ipapi_co_backup),
]

GEO_CACHE_TTL = 6 * 60 * 60  # 6h — same window the frontend already caches for


def _detect_country(ip):
    """Returns a 2-letter country code, or 'US' if every provider fails
    or the IP can't be resolved (e.g. localhost/private IP)."""
    cache_key = f'geo:country:{ip}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    errors = []
    for name, fetch in _COUNTRY_PROVIDERS:
        try:
            country = fetch(ip)
            if country:
                cache.set(cache_key, country, GEO_CACHE_TTL)
                return country
            errors.append(f'{name}: empty country code')
        except Exception as e:
            errors.append(f'{name}: {e}')

    print(f"[detect_currency] all geolocation providers failed for ip={ip}: {'; '.join(errors)}")
    return 'US'


@api_view(['GET'])
@permission_classes([AllowAny])
def detect_currency(request):
    ip = _get_client_ip(request)
    country = _detect_country(ip)  # falls back to 'US' if all providers fail

    currency = COUNTRY_CURRENCY_MAP.get(country, 'USD')
    rate = _get_rate('GBP', currency) or 1.0  # your prices are stored in GBP

    return Response({
        'country': country,
        'currency': currency,
        'symbol': CURRENCY_SYMBOLS.get(currency, currency),
        'rate': rate,
    })


from django.http import FileResponse, Http404
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from .services.provenance_service import ProvenanceService


class ArtworkProvenanceMixin:
    """Mixin for ArtworkViewSet. Assumes self.get_object() returns an Artwork."""

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance')
    def provenance(self, request, pk=None):
        artwork = self.get_object()
        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        return Response({
            'trust_summary': service.trust_summary(),
            'detail': AssetProvenanceSerializer(record, context={'request': request}).data,
        })

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance/history')
    def provenance_history(self, request, pk=None):
        artwork = self.get_object()
        events = ProvenanceEvent.objects.filter(artwork=artwork).order_by('created_at')
        return Response(ProvenanceEventSerializer(events, many=True).data)

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance/status')
    def provenance_status_view(self, request, pk=None):
        artwork = self.get_object()
        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        return Response({
            'processing_status': record.processing_status,
            'processing_error': record.processing_error,
            'processing_completed_at': record.processing_completed_at,
        })

    @action(detail=True, methods=['get'], permission_classes=[AllowAny], url_path='provenance/quality')
    def provenance_quality(self, request, pk=None):
        artwork = self.get_object()
        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        return Response(record.quality_metadata or {})

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated], url_path='declare-creation')
    def declare_creation(self, request, pk=None):
        artwork = self.get_object()
        if artwork.artist_id != request.user.id and not request.user.is_staff:
            return Response({'error': 'Not your artwork.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = ArtistDeclarationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        service = ProvenanceService(artwork)
        record = service.apply_artist_declaration(
            creation_method=data['creation_method'],
            ai_involvement=data.get('ai_involvement', ''),
            ai_tools_declared=data.get('ai_tools_declared', ''),
            declaration_payload=data,
            actor=request.user,
        )
        return Response(AssetProvenanceSerializer(record, context={'request': request}).data)

    @action(detail=True, methods=['get'], permission_classes=[IsAuthenticated], url_path='original-asset')
    def original_asset(self, request, pk=None):
        """
        Private access to the preserved original. Never exposed via a
        predictable public media URL (spec item 12) -- this view checks
        ownership/staff on every request instead of relying on storage
        ACLs alone.
        """
        artwork = self.get_object()
        if artwork.artist_id != request.user.id and not request.user.is_staff:
            return Response({'error': 'Not authorized.'}, status=status.HTTP_403_FORBIDDEN)

        service = ProvenanceService(artwork)
        record = service.get_or_create_record()
        if not record.original_image:
            raise Http404("Original asset not yet processed.")

        return FileResponse(
            record.original_image.open('rb'),
            as_attachment=True,
            filename=record.original_image.name.split('/')[-1],
        )


from django.contrib.auth import get_user_model
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import UserSettings
from .serializers import UserSettingsSerializer, MusicPreferenceSerializer


MAX_RECENT = 8


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def music_preference(request):
    """
    GET /api/settings/music-preference/ — learned genre weighting + recent
    picks for the Stories music picker. Background read — a stale session
    here should fail quietly in the picker, not redirect the user out of
    an in-progress story upload.
    """
    obj = _get_or_create_settings(request.user)
    return Response(MusicPreferenceSerializer(obj).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def record_music_selection(request):
    """
    POST /api/settings/music-preference/record/

    Body: { id, name, artist_name, album_image, audio, duration,
            genre, itunes_url }

    Called once per *confirmed* clip. select_for_update guards against a
    lost update if two rapid confirms land close together.
    """
    track_id = request.data.get("id")
    if not track_id:
        return Response({"detail": "id is required."}, status=400)

    genre = (request.data.get("genre") or "").strip() or None

    entry = {
        "id":           track_id,
        "name":         request.data.get("name", ""),
        "artist_name":  request.data.get("artist_name", ""),
        "album_image":  request.data.get("album_image", ""),
        "audio":        request.data.get("audio", ""),
        "duration":     request.data.get("duration"),
        "genre":        genre,
        "itunes_url":   request.data.get("itunes_url"),
    }

    with db_transaction.atomic():
        obj = (
            UserSettings.objects
            .select_for_update()
            .get_or_create(user=request.user)[0]
        )

        if genre and genre != "All":
            counts = dict(obj.music_genre_counts or {})
            counts[genre] = counts.get(genre, 0) + 1
            obj.music_genre_counts = counts

        recent = [t for t in (obj.music_recent or []) if t.get("id") != track_id]
        recent.insert(0, entry)
        obj.music_recent = recent[:MAX_RECENT]

        obj.save(update_fields=["music_genre_counts", "music_recent", "updated_at"])

    return Response(MusicPreferenceSerializer(obj).data)

def _get_or_create_settings(user):
    obj, _ = UserSettings.objects.get_or_create(user=user)
    return obj


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def user_settings(request):
    """
    GET   /api/settings/  — read (background call, no side effects)
    PATCH /api/settings/  — partial update, one or more fields at a time
    """
    obj = _get_or_create_settings(request.user)

    if request.method == "GET":
        return Response(UserSettingsSerializer(obj).data)

    serializer = UserSettingsSerializer(obj, data=request.data, partial=True)
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)
    serializer.save()
    return Response(serializer.data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_password(request):
    current = request.data.get("current_password", "")
    new     = request.data.get("new_password", "")

    if not request.user.check_password(current):
        return Response({"detail": "Current password is incorrect."}, status=400)

    if len(new) < 8:
        return Response({"detail": "New password must be at least 8 characters."}, status=400)

    request.user.set_password(new)
    request.user.save(update_fields=["password"])
    return Response({"success": True})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def revoke_all_sessions(request):
    """
    Blacklists every outstanding refresh token for this user via simplejwt's
    token_blacklist app (SafeTokenRefreshView / ThrottledTokenObtainPairView
    imply simplejwt is already the auth backend — this assumes
    rest_framework_simplejwt.token_blacklist is in INSTALLED_APPS; if it
    isn't yet, add it and run its migration before this endpoint is hit).
    The current request's access token stays valid until it expires
    naturally — access tokens aren't tracked individually — but every
    refresh token is dead, so no session can renew past that.
    """
    try:
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
    except ImportError:
        return Response(
            {"detail": "Token blacklist app not installed."}, status=501
        )

    tokens = OutstandingToken.objects.filter(user=request.user)
    for token in tokens:
        BlacklistedToken.objects.get_or_create(token=token)

    return Response({"success": True})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def deactivate_account(request):
    """
    Soft: flips a flag, does NOT touch CustomUser.is_active (that would
    block the user from ever logging back in via the token endpoint,
    since ThrottledTokenObtainPairView presumably checks is_active).
    Actual hiding of profile/posts/artworks from public views needs a
    `settings.deactivated_at is not None` check added to whatever
    querysets back ViewProfile / user_posts_by_username / getUserArtworks.
    """
    obj = _get_or_create_settings(request.user)
    obj.deactivated_at = timezone.now()
    obj.save(update_fields=["deactivated_at"])
    return Response({"success": True})


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_account(request):
    """
    Anonymizes rather than hard-deletes, per the retention note already
    shown to the user on the frontend Danger panel (provenance records and
    completed ArtSale rows need to survive account closure for buyers'
    ownership records). Adjust the anonymized username/email format to
    whatever's safe against your unique constraints.
    """
    user = request.user
    user.username = f"deleted-user-{user.pk}"
    user.email = f"deleted-{user.pk}@controlledmotives.com"
    user.set_unusable_password()
    user.is_active = False
    user.save(update_fields=["username", "email", "password", "is_active"])

    try:
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
    except ImportError:
        pass

    return Response({"success": True})