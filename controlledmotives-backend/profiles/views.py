import base64
import hashlib
import hmac
import json
import os
import random
import threading
import time
import traceback
from datetime import timedelta
import logging
logger = logging.getLogger(__name__)
from decimal import Decimal
from random import choices
from urllib.parse import urlencode, quote
from xml.etree.ElementTree import ParseError as XMLParseError
from .emails import send_invitation_email
import requests
import requests as pyrequests
import stripe
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction as db_transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import View
from django_filters.rest_framework import DjangoFilterBackend
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from paynow import Paynow
from rest_framework import generics, permissions, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import PermissionDenied
from rest_framework.decorators import action, api_view, parser_classes, permission_classes, throttle_classes
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.generics import ListAPIView
from rest_framework.mixins import CreateModelMixin, ListModelMixin
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import (
    AllowAny, IsAdminUser, IsAuthenticated, IsAuthenticatedOrReadOnly, SAFE_METHODS,
)
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from web3 import Web3

from wallet.models import PurchaseAttemptLog
from .bloom import add_username, might_contain
from .cache_utils import TTL, build_key, invalidate_namespace
from .emails import send_payment_status_email, send_welcome_email
from .limits import can_post
from .minting import create_lazy_voucher, pin_image_to_ipfs, pin_metadata_to_ipfs
from .models import (
    AbstractArtwork, AestheticMoment, ArtCategory, ArtGallery, Artist, Artwork, BlockchainWallet,
    CatalogueEvent, CinematographyGallery, ConceptualMixedMedia, CustomUser, Deposit, DrawingArtwork,
    EthereumTransaction, ExhibitionPlan, FashionArt, Feedback, FiatWallet, FineArt, Follow,
    GalleryArtist, Like, Notification, Painting, PhotographyContent, Post, PostImage, Profile,
    ProvenanceEvent, SavedArtwork, SubscriptionPlan, ThriftStoreItem, UserSettings, UserSubscription,
    VirtualInteractiveArt,
)
from .notifications import notify_flower, notify_follow
from .personalization import (
    EMPTY_PROFILE, RANK_TTL, build_profile, bump_rank_version, catalogue_index, daily_seed,
    invalidate_profile, popularity, rank_items, rank_version,
)
from .serializers import (
    AestheticMomentSerializer, ArtCategorySerializer, ArtGallerySerializer, ArtistDeclarationInputSerializer,
    ArtistSerializer, ArtworkSerializer, AssetProvenanceSerializer, CinematographyGallerySerializer,
    ConceptualMixedMediaSerializer, CustomUserSerializer, DrawingArtworkSerializer,
    EmailOrUsernameTokenObtainPairSerializer, EthereumTransactionSerializer, FashionArtSerializer,
    FineArtSerializer, MusicPreferenceSerializer, NotificationSerializer, PaintingSerializer,
    PhotographyContentSerializer, PostSerializer, ProvenanceEventSerializer, SubscriptionPlanSerializer,
    ThriftStoreItemSerializer, UserSettingsSerializer, VirtualInteractiveArtSerializer, get_file_url, ReferralVisitSerializer, ShareTrackSerializer,
)
from .services.provenance_service import ProvenanceService
from .signals import _ensure_wallet
from .task import _JOB, _JOB_LOCK, load_catalogue, start_ingestion_thread
from .throttles import (
    GoogleAuthIPThrottle, LoginIPThrottle, LoginIdentityThrottle, PasswordResetThrottle, SignupIPThrottle,
)


def _edge_cacheable(response, max_age=30, s_maxage=300, swr=120):
    # Browsers: max_age. Cloudflare edge: s_maxage. SWR lets the edge serve
    # a stale copy while it refetches from Render in the background.
    #
    # ONLY for responses that are identical for every visitor. Anything
    # personalised must use _no_store() instead.
    response['Cache-Control'] = (
        f'public, max-age={max_age}, s-maxage={s_maxage}, '
        f'stale-while-revalidate={swr}'
    )
    # Cloudflare won't cache when Vary contains anything but Accept-Encoding.
    response['Vary'] = 'Accept-Encoding'
    return response


def _no_store(response):
    # Personalised responses must never reach the shared edge cache that
    # _edge_cacheable() feeds — otherwise one user's ranking could be served
    # to everyone else on the same URL.
    response['Cache-Control'] = 'private, no-store'
    return response


class SafeTokenRefreshView(TokenRefreshView):
    """
    Wraps the stock TokenRefreshView. If the refresh token encodes a user id
    that no longer exists (deleted account, or a stale token from a reset/
    reseeded DB), SimpleJWT raises an uncaught DoesNotExist — a 500, not a
    401. Translate it into the same clean 401 as ordinary invalid/expired
    tokens.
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

w3 = Web3(Web3.HTTPProvider(
    os.environ.get('ETH_RPC_URL') or 'https://mainnet.infura.io/v3/YOUR_INFURA_PROJECT_ID'
))

# Platform hot wallet used by send_eth_view. Never hard-code these; leave
# unset and the endpoint refuses to run.
SENDER_ADDRESS = os.environ.get('ETH_SENDER_ADDRESS', '')
SENDER_PRIVATE_KEY = os.environ.get('ETH_SENDER_PRIVATE_KEY', '')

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
    actually happened, which is what the frontend needs to route a fresh,
    type-less signup to the /choose-type step.
    """
    if raw_user_type in VALID_USER_TYPES:
        return raw_user_type, True
    return "artist", False


def _is_rate_limited(key, limit, period_seconds):
    """
    Fixed-window counter for views that aren't DRF-wrapped (e.g.
    google_callback) and so can't use throttle_classes. Uses the shared
    cache; cache.add()'s atomicity means concurrent requests can't race
    past each other.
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
    # NOTE: this trusts email/google_id from the request body without
    # verifying a Google token — use google_auth (which verifies) for real
    # sign-in. Left unchanged because the global IsAuthenticated default
    # already blocks anonymous callers; consider deleting it.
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
        add_username(user.username)

    # needs_type_selection reads the persistent has_chosen_type field, so an
    # account that never finished /choose-type keeps being routed back to it.
    needs_type_selection = not user.has_chosen_type

    data = CustomUserSerializer(user).data
    data['created'] = created
    data['needs_type_selection'] = needs_type_selection
    return Response(data)


def _sanitize_username(base_username):
    base_username = ''.join(c for c in base_username if c.isalnum() or c in '_.')[:30] or "user"
    return base_username


# ── Google sign-in ────────────────────────────────────────────────────────────
# Shared HTTP session (keeps the TLS connection to Google warm) and a cache of
# Google's public signing keys. verify_oauth2_token() re-downloads those keys
# on every cold process, which stacked on top of the Render wake-up delay.

_GOOGLE_HTTP = requests.Session()
_GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
_GOOGLE_CERTS = {"certs": None, "at": 0.0}
_GOOGLE_CERTS_TTL = 3600
_GOOGLE_CERTS_LOCK = threading.Lock()
_GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


def _google_certs(force=False):
    with _GOOGLE_CERTS_LOCK:
        fresh = (time.time() - _GOOGLE_CERTS["at"]) < _GOOGLE_CERTS_TTL
        if _GOOGLE_CERTS["certs"] and fresh and not force:
            return _GOOGLE_CERTS["certs"]
        res = _GOOGLE_HTTP.get(_GOOGLE_CERTS_URL, timeout=8)
        res.raise_for_status()
        _GOOGLE_CERTS["certs"] = res.json()
        _GOOGLE_CERTS["at"] = time.time()
        return _GOOGLE_CERTS["certs"]


def _verify_google_id_token(token, client_id):
    """
    Verify a Google ID token using cached signing keys. Raises ValueError if
    the token is invalid. Falls back to the library's own verifier if the
    key download itself fails.
    """
    from google.auth import jwt as google_jwt

    try:
        certs = _google_certs()
    except Exception:
        traceback.print_exc()
        return id_token.verify_oauth2_token(token, google_requests.Request(), client_id)

    try:
        idinfo = google_jwt.decode(token, certs=certs, audience=client_id)
    except ValueError:
        # Google may have rotated keys since we cached them: refresh once.
        try:
            certs = _google_certs(force=True)
        except Exception:
            raise
        idinfo = google_jwt.decode(token, certs=certs, audience=client_id)

    if idinfo.get("iss") not in _GOOGLE_ISSUERS:
        raise ValueError("Wrong issuer.")
    return idinfo


def _send_welcome_email_async(user):
    """Send the welcome email after the response, never inside the request."""
    def _send():
        try:
            send_welcome_email(user)
        except Exception as e:
            print(f"Welcome email error: {e}")

    def _start():
        threading.Thread(target=_send, daemon=True).start()

    db_transaction.on_commit(_start)


def _get_or_create_google_user(idinfo, raw_user_type):
    """Shared by google_auth and google_callback. Returns (user, created)."""
    email = idinfo.get("email")
    name = idinfo.get("name", "")

    user = CustomUser.objects.filter(email__iexact=email).first()
    if user:
        return user, False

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
    add_username(user.username)
    _send_welcome_email_async(user)
    # The post_save signal already creates the wallet for new users, so no
    # separate _ensure_wallet() call is needed on this path.
    return user, True


@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([GoogleAuthIPThrottle])
def google_auth(request):
    token = request.data.get("token")
    code = request.data.get("code")
    raw_user_type = request.data.get("user_type")  # no default — None if absent
    redirect_uri = f"{settings.API_URL}/auth/callback"

    client_id = os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("VITE_GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")

    if not client_id:
        return Response({"error": "GOOGLE_CLIENT_ID not set"}, status=500)

    try:
        if token:
            idinfo = _verify_google_id_token(token, client_id)
        elif code:
            if not client_secret:
                return Response({"error": "GOOGLE_CLIENT_SECRET not set"}, status=500)
            token_res = _GOOGLE_HTTP.post(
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
                return Response({"error": token_json}, status=400)
            idinfo = _verify_google_id_token(id_token_str, client_id)
        else:
            return Response({"error": "token or code required"}, status=400)
    except ValueError as e:
        return Response({"error": f"Token verification failed: {e}"}, status=400)
    except Exception:
        # Don't leak a traceback to the client; it's in the server log.
        traceback.print_exc()
        return Response({"error": "Google sign-in failed."}, status=500)

    if not idinfo.get("email"):
        return Response({"error": "No email in token"}, status=400)

    user, created = _get_or_create_google_user(idinfo, raw_user_type)
    needs_type_selection = not user.has_chosen_type

    if not created:
        _ensure_wallet(user)  # cheap for existing users: two indexed lookups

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
    except (json.JSONDecodeError, TypeError, AttributeError):
        raw_user_type = None

    client_id = os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("VITE_GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    redirect_uri = f"{settings.API_URL}/auth/callback"

    try:
        token_res = _GOOGLE_HTTP.post(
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
    except Exception:
        traceback.print_exc()
        return JsonResponse({"error": "Google sign-in failed."}, status=502)

    id_token_str = token_json.get("id_token")
    if not id_token_str:
        return JsonResponse({"error": token_json}, status=400)

    try:
        idinfo = _verify_google_id_token(id_token_str, client_id)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
    except Exception:
        traceback.print_exc()
        return JsonResponse({"error": "Google sign-in failed."}, status=500)

    if not idinfo.get("email"):
        return JsonResponse({"error": "No email in token"}, status=400)

    user, created = _get_or_create_google_user(idinfo, raw_user_type)
    needs_type_selection = not user.has_chosen_type

    if not created:
        _ensure_wallet(user)

    refresh = RefreshToken.for_user(user)
    return redirect(
        f"{settings.FRONTEND_URL}/auth/callback"
        f"?access={str(refresh.access_token)}"
        f"&refresh={str(refresh)}"
        f"&user_type={user.user_type}"
        f"&is_new={str(created).lower()}"
        f"&needs_type_selection={str(needs_type_selection).lower()}"
    )


class LoginView(APIView):
    # settings.py's DEFAULT_PERMISSION_CLASSES is ["IsAuthenticated"], so
    # this override is required or you'd need to be logged in to log in.
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginIdentityThrottle]

    def post(self, request, *args, **kwargs):
        identifier = (request.data.get('username') or '').strip()
        password = request.data.get('password', '')
        if not identifier or not password:
            return Response({"error": "Username and password are required"}, status=status.HTTP_400_BAD_REQUEST)

        # FIXED: the old code lower-cased the identifier before
        # authenticate(), but register() stores usernames exactly as typed —
        # so anyone who registered as "Bob" could never log in here.
        # Resolve case-insensitively (and by email) to the real username.
        account = CustomUser.objects.filter(
            Q(username__iexact=identifier) | Q(email__iexact=identifier)
        ).first()
        user = authenticate(username=account.username, password=password) if account else None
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
    Lets the current user set their account type post-signup (used by
    ChooseAccountType.jsx for Google accounts created with no explicit type).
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
        user.is_collector = True
    # The one place has_chosen_type is set to True after Google signup.
    user.has_chosen_type = True
    user.save(update_fields=["user_type", "is_collector", "has_chosen_type"])

    return Response({"ok": True, "user_type": user.user_type})


class ArtistLoginView(APIView):
    # NOTE: same missing-permission_classes issue LoginView had — inherits the
    # global IsAuthenticated default. Nothing in the frontend calls it (only
    # /login/, via LoginView), so it's unchanged; also it never issues tokens.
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


# ── POST /api/gallery-invites/ — gallery invites an artist by username.

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def gallery_invite(request):
    user = request.user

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

    # Notification is wrapped so it never crashes the invite itself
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


# ── GET /api/gallery-invites/pending/ — artist sees pending invitations.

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

    # Case-insensitive, so "Bob" and "bob" can't both exist (LoginView
    # resolves usernames case-insensitively).
    if CustomUser.objects.filter(username__iexact=username).exists():
        return Response({"error": "This username is already taken."}, status=400)

    user = CustomUser.objects.create_user(
        username=username,
        email=email,
        password=password,
        user_type=user_type,
        is_artist=False,
        # Identity-based: picking Collector at signup means you're a
        # collector from the start, not only after a first purchase.
        is_collector=(user_type == 'collector'),
        # FIXED: the user picked a type explicitly here, so they must not be
        # bounced to /choose-type the first time they sign in with Google.
        has_chosen_type=True,
    )
    add_username(user.username)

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
            has_chosen_type=True,
        )
        add_username(user.username)
        artist = Artist.objects.create(user=user, bio=bio, category=category, profile_picture=profile_picture)
        artist_data = ArtistSerializer(artist)
        return Response({'artist': artist_data.data, 'message': 'Account created successfully!'},
                        status=status.HTTP_201_CREATED)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


def _artist_signup_serializer():
    # FIXED: ArtistSignupSerializer was referenced but never imported (a
    # NameError the first time either view below ran). Imported lazily so a
    # missing serializer yields a clear 501 instead of crashing app startup.
    try:
        from .serializers import ArtistSignupSerializer
        return ArtistSignupSerializer
    except ImportError:
        return None


class ArtistSignupView(APIView):
    def post(self, request, *args, **kwargs):
        serializer_cls = _artist_signup_serializer()
        if serializer_cls is None:
            return Response({'error': 'Artist signup is not available.'}, status=status.HTTP_501_NOT_IMPLEMENTED)
        serializer = serializer_cls(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response({'message': 'Signup successful.', 'user': serializer.data}, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class RegisterArtistView(APIView):
    def post(self, request):
        serializer_cls = _artist_signup_serializer()
        if serializer_cls is None:
            return Response({'error': 'Artist signup is not available.'}, status=status.HTTP_501_NOT_IMPLEMENTED)
        serializer = serializer_cls(data=request.data)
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
    # FIXED: AllowAny let anonymous requests through, and then
    # AnonymousUser.email / .is_collector raised AttributeError (a 500 for
    # every logged-out visitor). Answer with a clean 401 instead.
    if not user.is_authenticated:
        return Response({'detail': 'Authentication credentials were not provided.'}, status=401)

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
    allowed, reason, limit, current = can_post(user)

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
            "is_staff": getattr(user, 'is_staff', False),  # powers the admin-console guard on the frontend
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
            "is_first_month": is_first_month(user),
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


class ArtworkProvenanceMixin:
    """
    Mixin for ArtworkViewSet. Assumes self.get_object() returns an Artwork.
    FIXED: this class (and its imports) was defined twice in this file; the
    second copy, lower down, was dead code and lacked reprocess_quality.
    """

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
        predictable public media URL — ownership/staff is checked on every
        request instead of relying on storage ACLs alone.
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

class IsStaffOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or bool(request.user and request.user.is_staff)


class AllArtistsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        artists = Artist.objects.select_related('user').filter(user__is_artist=True)
        serializer = ArtistSerializer(artists, many=True, context={'request': request})
        return Response(serializer.data)


class ArtistViewSet(viewsets.ModelViewSet):
    # FIXED: was AllowAny on a full ModelViewSet — anyone, logged in or not,
    # could edit or delete any artist profile. Reads stay public; writes need
    # a login, and only the profile's owner (or staff) may change it.
    queryset = Artist.objects.filter(user__is_artist=True).select_related('user').order_by('-created_at')
    serializer_class = ArtistSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def _assert_owner(self, artist):
        if artist.user_id != self.request.user.id and not self.request.user.is_staff:
            raise PermissionDenied('Not your profile.')

    def create(self, request, *args, **kwargs):
        if not request.user.is_staff:
            return Response({'error': 'Use the artist signup flow.'}, status=403)
        return super().create(request, *args, **kwargs)

    def perform_update(self, serializer):
        self._assert_owner(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._assert_owner(instance)
        instance.delete()


class ArtworkViewSet(ArtworkProvenanceMixin, viewsets.ModelViewSet):
    queryset = Artwork.objects.all().order_by('-created_at')
    serializer_class = ArtworkSerializer
    # FIXED: was AllowAny, which also let anonymous callers POST new artworks.
    permission_classes = [IsAuthenticatedOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['art_type', 'is_for_sale', 'is_featured', 'is_trending', 'blockchain']
    search_fields = ['title', 'description', 'artist__username']
    ordering_fields = ['created_at', 'price']

    def list(self, request, *args, **kwargs):
        # Only cache the plain, filterless GET — filters/search/ordering/
        # pagination are too combinatorial to cache usefully.
        if request.query_params:
            return super().list(request, *args, **kwargs)

        cache_key = build_key("artwork_list")
        cached = cache.get(cache_key)
        if cached is not None:
            return _edge_cacheable(Response(cached))

        response = super().list(request, *args, **kwargs)
        cache.set(cache_key, response.data, TTL["artwork_list"])
        return _edge_cacheable(response)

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
    # FIXED: was AllowAny with no ownership checks — anyone could edit or
    # delete any artwork of these types through these routes.
    permission_classes = [IsAuthenticatedOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['is_for_sale', 'is_featured', 'is_trending', 'blockchain']
    search_fields = ['title', 'description', 'artist__username']
    ordering_fields = ['created_at', 'price']

    def get_queryset(self):
        return Artwork.objects.filter(art_type=self.art_type).order_by('-created_at')

    def _assert_owner(self, artwork):
        if artwork.artist_id != self.request.user.id and not self.request.user.is_staff:
            raise PermissionDenied('Not your artwork.')

    def perform_update(self, serializer):
        self._assert_owner(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._assert_owner(instance)
        instance.delete()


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
    # FIXED: was AllowAny — anyone could create/edit/delete galleries. Reads
    # stay public; ArtGallery has no owner field, so writes are staff-only.
    permission_classes = [IsStaffOrReadOnly]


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

# (_usd_to_eth_price lives further down, in the Razorpay/FX section — this
#  file used to define it twice, the later multi-provider version winning.)


class PostViewSet(viewsets.ModelViewSet):
    serializer_class = PostSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    # Reads see every active post. Writes are limited to the caller's own
    # posts (staff: anyone's).
    #
    # FIXED: reads used to be narrowed to the caller's own posts too, so a
    # logged-in user asking for /api/posts/?username=someoneElse got an empty
    # list — and list() then stored that empty list in the shared cache under
    # "post_list:username=someoneElse" for 3 minutes, serving the empty
    # result to everyone.
    def get_queryset(self):
        base = Post.objects.all().order_by('-created_at') \
            .select_related('user') \
            .prefetch_related('post_images', 'likes')

        user = self.request.user
        if self.request.method in SAFE_METHODS:
            return base
        if user.is_authenticated and user.is_staff:
            return base
        if user.is_authenticated:
            return base.filter(user=user)
        return base.none()

    def list(self, request, *args, **kwargs):
        username = request.query_params.get('username')
        is_staff = request.user.is_authenticated and request.user.is_staff

        if username and not is_staff:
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
        elif request.user.is_authenticated and not is_staff:
            qs = qs.filter(user=request.user)  # unchanged: "my posts" when no username given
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
            creation_method=creation_method,
            ai_involvement=ai_involvement,
            ai_tools_declared=ai_tools_declared,
            exhibition_start=exhibition_start,
            exhibition_end=exhibition_end,
            press_note=press_note or None,
            admission=admission or None,
            artist_count=int(artist_count) if artist_count else None,
        )

        for i, f in enumerate(files):
            PostImage.objects.create(post=post, image=f, order=i)

        # Posts are NOT auto-promoted to Artworks; partial_update() does that
        # when is_listed is toggled on.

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

                # price_value is USD; the voucher needs an ETH amount.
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
        # Staff may edit posts they don't own (admin moderation panel).
        if post.user != request.user and not request.user.is_staff:
            return Response({'error': 'Not your post.'}, status=403)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        post = self.get_object()
        if post.user != request.user and not request.user.is_staff:
            return Response({'error': 'Not your post.'}, status=403)

        response = super().partial_update(request, *args, **kwargs)
        post.refresh_from_db()

        # Promotion to Artwork happens here, and only here, when is_listed is
        # explicitly toggled on.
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
                # Artwork's provenance record (the post_save signal already
                # created the row and started the pipeline).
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

        # Don't leave an orphaned, still-listed Artwork behind — but never
        # delete one that has been sold (that's a real transaction record).
        if post.artwork and not post.artwork.is_sold:
            post.artwork.delete()

        post.delete()
        return Response(status=204)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_post(request):
    if 'title' not in request.data or 'content' not in request.data:
        return Response({"error": "Title and content are required"}, status=status.HTTP_400_BAD_REQUEST)

    # FIXED: this path skipped the plan limits that PostViewSet.create enforces.
    allowed, reason, limit, current = can_post(request.user)
    if not allowed:
        return Response({
            'error': 'Post limit reached.', 'reason': reason, 'current': current,
            'limit': limit, 'upgrade_url': '/pricing',
        }, status=403)

    post = Post.objects.create(title=request.data['title'], content=request.data['content'], user=request.user)
    post_data = PostSerializer(post)
    return Response({"post": post_data.data}, status=status.HTTP_201_CREATED)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_post(request, post_id):
    try:
        post = Post.objects.get(id=post_id)
    except Post.DoesNotExist:
        return Response({"error": "Post not found"}, status=status.HTTP_404_NOT_FOUND)

    # FIXED: there was no ownership check — any logged-in user could delete
    # any post by id.
    if post.user_id != request.user.id and not request.user.is_staff:
        return Response({"error": "Not your post."}, status=status.HTTP_403_FORBIDDEN)

    post.delete()
    return Response({"message": "Post deleted"}, status=status.HTTP_204_NO_CONTENT)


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
@permission_classes([IsAuthenticated])  # FIXED: was reachable by anyone
def create_ethereum_wallet(request):
    # NOTE: this hands a freshly generated private key back over the wire.
    # Prefer generating the key client-side so the server never sees it.
    # FIXED: `Account` was never imported (NameError on every call).
    from eth_account import Account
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


def _to_wei(amount, unit):
    # web3 v6 renamed toWei -> to_wei.
    fn = getattr(Web3, 'to_wei', None) or getattr(Web3, 'toWei')
    return fn(amount, unit)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def send_eth_view(request):
    # FIXED (critical): this signs with the PLATFORM's private key and sent
    # to any address the caller supplied, and it was open to every logged-in
    # user — i.e. anyone with an account could drain the hot wallet. Now
    # staff-only. SENDER_ADDRESS / SENDER_PRIVATE_KEY were also undefined
    # (NameError); they now come from the environment.
    if not SENDER_ADDRESS or not SENDER_PRIVATE_KEY:
        return Response({'detail': 'Sender wallet is not configured.'}, status=status.HTTP_501_NOT_IMPLEMENTED)

    recipient = request.data.get('recipient_address')
    amount = request.data.get('amount')
    if not recipient or not amount:
        return Response({'detail': 'Recipient address and amount are required.'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        value = _to_wei(float(amount), 'ether')
        nonce = w3.eth.get_transaction_count(SENDER_ADDRESS)
        tx = {'nonce': nonce, 'to': recipient, 'value': value, 'gas': 21000, 'gasPrice': _to_wei(50, 'gwei')}
        signed = w3.eth.account.sign_transaction(tx, private_key=SENDER_PRIVATE_KEY)
        raw = getattr(signed, 'raw_transaction', None) or signed.rawTransaction
        tx_hash = w3.eth.send_raw_transaction(raw)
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

RAZORPAY_MAX_ORDER_PAISE = int(os.environ.get('RAZORPAY_MAX_ORDER_PAISE', 1000000000))  # sanity ceiling

USD_INR_CACHE_KEY = 'fx:usd_inr_rate'
USD_INR_CACHE_TTL = 6 * 60 * 60


def _usd_to_inr(usd_amount):
    """
    Converts USD to INR using a live spot rate (frankfurter.dev), cached for
    USD_INR_CACHE_TTL. Raises RuntimeError rather than defaulting to a
    guessed rate — callers price real payments off this.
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

# ── Razorpay: subscriptions ────────────────────────────────────────────

SUBSCRIPTION_PLAN_PRICES_USD = {
    'starter_monthly': 2,
    'starter_annual': 17,   # matches "$86/yr" on PricingPage, not 7*12
    'pro_monthly': 9,
    'pro_annual': 23,      # matches "$230/yr" on PricingPage
}

SUBSCRIPTION_DURATION_DAYS = {
    'monthly': 30,
    'annual': 365,
}

RAZORPAY_PENDING_SUB_PREFIX = 'razorpay:pending_sub:'
RAZORPAY_PENDING_SUB_TTL = 24 * 60 * 60


def _parse_plan_key(plan_key):
    """'starter_monthly' -> ('starter', 'monthly'). (None, None) if malformed."""
    parts = (plan_key or '').rsplit('_', 1)
    if len(parts) != 2 or parts[1] not in SUBSCRIPTION_DURATION_DAYS:
        return None, None
    return parts[0], parts[1]


def _razorpay_auth():
    return (RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)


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
    resp = requests.get('https://api.coinbase.com/v2/prices/ETH-USD/spot', timeout=8)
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
    pair_data = next(iter(result.values()), None)  # Kraken keys the pair oddly (XETHZUSD)
    price = pair_data.get('c', [None])[0] if pair_data else None  # 'c' = last trade closed
    return float(price) if price else None


# Tried in order — first successful result wins. All four are public/keyless,
# so one provider rate-limiting us no longer fails every mint.
_ETH_USD_PROVIDERS = [
    ('coingecko', _fetch_eth_usd_coingecko),
    ('binance', _fetch_eth_usd_binance),
    ('coinbase', _fetch_eth_usd_coinbase),
    ('kraken', _fetch_eth_usd_kraken),
]


def _usd_to_eth_price(usd_amount):
    """
    Converts USD to ETH using a live spot price. Raises rather than silently
    falling back to a guessed number — minting a voucher with the wrong unit
    (USD treated as ETH) is worse than failing the mint outright.

    This is the single definition (the file used to define it twice; the
    later multi-provider one is what actually ran, so it's the one kept).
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
    return bool(getattr(obj, 'is_sold', False))


def _mark_sold(obj, model, payment_id):
    """Idempotent — safe to call from both verify and the webhook."""
    if _is_sold(obj, model):
        return

    if model is Post:
        from .emails import send_collector_welcome_email, send_purchase_confirmation_email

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
        # Artwork — mirrors the Post case without the mint/NFT-specific fields.
        obj.is_sold = True
        obj.is_for_sale = False
        if hasattr(obj, 'razorpay_payment_id'):
            obj.razorpay_payment_id = payment_id
        obj.save()


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_razorpay_order(request):
    """
    Creates a Razorpay Order for a Post, an Artwork's asking price, or (via
    content_type='subscription') a plan upgrade. Also still accepts the
    older post_id/artwork_id keys for backward compatibility.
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
            'post_id': obj.id if model is Post else None,        # back-compat for old callers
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
    Swallows DoesNotExist rather than raising — losing a status update on
    the attempt log must never break the real payment-verification flow.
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
        # No Post/Artwork carries this order id — maybe a pending subscription order.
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
        _update_attempt_log(
            order_id,
            status=PurchaseAttemptLog.Status.SIGNATURE_MISMATCH,
            razorpay_payment_id=payment_id,
            failure_reason="HMAC signature did not match.",
        )
        return Response({'error': 'Signature verification failed.'}, status=400)

    _mark_sold(obj, model, payment_id)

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
        # Covers the case where the webhook (not the frontend verify call) is
        # what actually confirms the sale — e.g. the buyer closed the tab.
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

    # Bloom pre-check before the username query.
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

    # Bloom pre-check — the main payoff.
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
    # NOTE: this records a buyer and contract address from the request body
    # without verifying the MetaMask transaction on-chain, and never marks
    # the artwork sold. Treat it as "intent" only until a verifier exists.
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
        response = requests.get(
            'https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd',
            timeout=8,
        )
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
    # A save/unsave should show up in "For you" immediately, not after the
    # 60-second profile cache expires.
    invalidate_profile(request.user.id)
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

def _int_param(request, name, default, lo=1, hi=None):
    try:
        v = int(request.GET.get(name, default))
    except (TypeError, ValueError):
        v = default
    v = max(lo, v)
    return min(v, hi) if hi else v


class CatalogueView(APIView):
    """Shared (non-personalised) catalogue — identical for every visitor, so
    it's safe to cache at the edge. See CatalogueForYouView for the
    per-user version."""
    permission_classes = [AllowAny]

    def get(self, request, artwork_id=None):
        if artwork_id:
            cache_key = build_key("homepage", artwork_id=artwork_id)
            cached = cache.get(cache_key)
            if cached is not None:
                if cached == {}:
                    return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)
                return _edge_cacheable(Response(cached))

            items = load_catalogue()
            match = next((i for i in items if i.get("id") == artwork_id), None)
            if not match:
                # Cache the miss too, briefly, to absorb repeated hits on a bad id.
                cache.set(cache_key, {}, 30)
                return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)

            category = match.get("category")
            same = [i for i in items if i.get("id") != artwork_id and i.get("category") == category]
            other = [i for i in items if i.get("id") != artwork_id and i.get("category") != category]
            payload = {**match, "recommendations": (same + other)[:20]}
            cache.set(cache_key, payload, TTL["homepage"])
            return _edge_cacheable(Response(payload))

        page = _int_param(request, "page", 1)
        per_page = _int_param(request, "per_page", 24, hi=100)
        category = request.GET.get("category", "All")
        q = request.GET.get("q", "").strip().lower()

        cache_key = build_key("homepage", page=page, per_page=per_page, category=category, q=q)
        cached = cache.get(cache_key)
        if cached is not None:
            return _edge_cacheable(Response(cached))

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
        return _edge_cacheable(Response(payload))


class CatalogueForYouView(APIView):
    """
    GET /api/catalogue/for-you/?page=1&per_page=24&category=All&q=

    Same response shape as CatalogueView, plus:
      personalised: bool   (false for logged-out / brand-new users, who get
                            a popularity-ranked feed that changes daily)
      items[].why:  short reason string, or null

    Never edge-cached (see _no_store).
    """
    permission_classes = [AllowAny]

    def get(self, request):
        page = _int_param(request, 'page', 1)
        per_page = _int_param(request, 'per_page', 24, hi=100)
        category = request.GET.get('category', 'All')
        q = request.GET.get('q', '').strip().lower()

        user = request.user if request.user.is_authenticated else None
        user_id = user.id if user else None

        # The ordered id list is cached briefly so scrolling through pages
        # sees one consistent order even if the user's profile changes
        # between page requests.
        rank_key = build_key("foryou_rank", user_id=user_id or 'anon', v=rank_version(user_id),
                             category=category, q=q)
        ranked = cache.get(rank_key)

        index = catalogue_index()
        profile = build_profile(user) if user else EMPTY_PROFILE
        if ranked is None:
            items = list(index.values())
            if q:
                items = [i for i in items
                         if q in (i.get("title") or "").lower()
                         or q in (i.get("artist") or "").lower()]
            elif category not in ('All', 'For you'):
                cat_lower = category.lower()
                items = [i for i in items if cat_lower in (i.get("category") or "").lower()]

            ranked = rank_items(items, profile, popularity(), daily_seed(user_id))
            cache.set(rank_key, ranked, RANK_TTL)

        total = len(ranked)
        total_pages = max(1, -(-total // per_page))
        start = (page - 1) * per_page
        page_rows = ranked[start: start + per_page]

        payload = {
            "total": total, "page": page, "per_page": per_page,
            "total_pages": total_pages,
            "personalised": bool(user and profile.get('signal', 0) >= 3),
            "items": [{**index[r['id']], "why": r['why']} for r in page_rows if r['id'] in index],
        }
        return _no_store(Response(payload))


@api_view(['POST', 'DELETE'])
@permission_classes([IsAuthenticated])
def catalogue_events(request):
    """
    DELETE /api/catalogue/events/ — clears this user's recorded gallery
    activity (views, dwell, searches, category taps) and reshuffles their
    "For you" feed. Saves are NOT touched — they live in SavedArtwork and
    are managed by un-saving.

    POST /api/catalogue/events/
    Body: { "events": [ {type:'view', artwork_id}, {type:'dwell', artwork_id, dwell_ms},
                        {type:'search', term}, {type:'category', term} ] }
    Batched (max 20) so the client can flush on a timer / page hide.
    """
    if request.method == 'DELETE':
        CatalogueEvent.objects.filter(user=request.user).delete()
        invalidate_profile(request.user.id)
        bump_rank_version(request.user.id)
        return Response({'ok': True})

    if _is_rate_limited(f"throttle:cat_events:{request.user.id}", limit=60, period_seconds=60):
        return Response({'error': 'Too many events.'}, status=429)

    raw = request.data.get('events')
    if not isinstance(raw, list):
        return Response({'error': 'events must be a list.'}, status=400)

    valid_ids = catalogue_index()
    rows = []
    for e in raw[:20]:
        if not isinstance(e, dict):
            continue
        kind = e.get('type')

        if kind in ('view', 'dwell'):
            aid = str(e.get('artwork_id') or '')[:64]
            if aid not in valid_ids:
                continue                      # ignore junk / stale ids
            if kind == 'view':
                weight = 2.0
            else:
                try:
                    ms = float(e.get('dwell_ms', 0))
                except (TypeError, ValueError):
                    continue
                if ms < 1500:                 # bounced — not a signal
                    continue
                weight = min(ms, 30000) / 10000.0   # 0.15 … 3.0
            rows.append(CatalogueEvent(user=request.user, kind=kind, artwork_id=aid, weight=weight))

        elif kind in ('search', 'category'):
            term = str(e.get('term') or '').strip().lower()[:120]
            if not term or (kind == 'search' and len(term) < 3):
                continue
            rows.append(CatalogueEvent(user=request.user, kind=kind, term=term,
                                       weight=1.0 if kind == 'search' else 1.5))

    if rows:
        CatalogueEvent.objects.bulk_create(rows)
        invalidate_profile(request.user.id)

    # Cheap retention: ~1% of calls trims anything past the 90-day window the
    # profile reads (+ a month of slack).
    if random.random() < 0.01:
        CatalogueEvent.objects.filter(
            created_at__lt=timezone.now() - timedelta(days=120)
        ).delete()

    return Response({'ok': True, 'accepted': len(rows)})


class IngestView(APIView):
    """
    POST starts a catalogue ingestion run. FIXED: this used to be open to
    the whole internet (AllowAny), so any visitor could trigger it. Now it
    needs a staff login OR a shared secret in the X-Ingest-Key header (for a
    cron job), set via the INGEST_SECRET env var. GET-style status stays
    public in IngestStatusView.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        secret = os.environ.get('INGEST_SECRET', '')
        supplied = request.META.get('HTTP_X_INGEST_KEY', '')
        is_staff = bool(request.user and request.user.is_authenticated and request.user.is_staff)
        has_key = bool(secret) and hmac.compare_digest(supplied, secret)
        if not (is_staff or has_key):
            return Response({'error': 'Not allowed.'}, status=status.HTTP_403_FORBIDDEN)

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


# ──────────────────────────────────────────────
# DEPOSITS
# ──────────────────────────────────────────────

def _get_paynow_client():
    return Paynow(
        settings.PAYNOW_INTEGRATION_ID,
        settings.PAYNOW_INTEGRATION_KEY,
        settings.PAYNOW_RETURN_URL,
        settings.PAYNOW_RESULT_URL,
    )


def _credit_deposit(deposit):
    """
    Idempotent: credits exactly once. FIXED: the old `if deposit.credited`
    check ran outside any lock, so the status poller and the Paynow webhook
    arriving together could both pass it and credit the wallet twice. The
    row is now locked for the check-and-credit.
    """
    with db_transaction.atomic():
        locked = Deposit.objects.select_for_update().get(pk=deposit.pk)
        if locked.credited:
            deposit.refresh_from_db()
            return
        FiatWallet.credit(locked.user, locked.amount_usd)
        locked.status = Deposit.STATUS_PAID
        locked.credited = True
        locked.save(update_fields=['status', 'credited', 'updated_at'])
    deposit.refresh_from_db()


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
        # TODO: call Binance Pay's create-order endpoint here and fill in
        # prepay_id / qr_link / qr_content / expire_time. Until then the QR
        # screen in Deposit.jsx has nothing real to render against.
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

    except requests.exceptions.Timeout:
        error_type = 'PAYNOW_TIMEOUT'
        message = 'Paynow did not respond in time.'

    except requests.exceptions.ConnectionError:
        error_type = 'PAYNOW_CONNECTION_ERROR'
        message = 'Could not reach Paynow (DNS, firewall, or network egress issue on our server).'

    except requests.exceptions.HTTPError as e:
        error_type = 'PAYNOW_HTTP_ERROR'
        code = e.response.status_code if e.response is not None else '?'
        message = f'Paynow returned HTTP {code}.'

    except XMLParseError:
        # Paynow returns XML on success; a wrong integration ID/key often
        # yields an HTML error page instead, which the SDK then fails to parse.
        error_type = 'PAYNOW_MALFORMED_RESPONSE'
        message = (
            'Paynow returned a response we could not parse. This almost always '
            'means PAYNOW_INTEGRATION_ID or PAYNOW_INTEGRATION_KEY is wrong, '
            'or the integration is not yet activated on your Paynow dashboard.'
        )

    except (AttributeError, TypeError) as e:
        # Usually a `paynow` package version with a different signature.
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

    # FIXED: there was no success path. After a clean Paynow call the view
    # fell off the end and returned None (a server error), and poll_url — which
    # deposit_status and the webhook both depend on — was never saved, so a
    # deposit could never be confirmed or credited.
    if not getattr(paynow_response, 'success', False):
        reason = getattr(paynow_response, 'error', None) or 'Paynow rejected the payment request.'
        deposit.status = Deposit.STATUS_FAILED
        deposit.save(update_fields=['status'])
        return Response({'error': reason, 'error_type': 'PAYNOW_REJECTED'}, status=502)

    deposit.poll_url = getattr(paynow_response, 'poll_url', None)
    deposit.redirect_url = getattr(paynow_response, 'redirect_url', None)
    deposit.save(update_fields=['poll_url', 'redirect_url', 'updated_at'])

    return Response({
        'prepay_id': deposit.reference,        # Deposit.jsx polls on this
        'status': 'PENDING',
        'method': Deposit.METHOD_PAYNOW,
        'submethod': submethod,
        'amount_usd': str(deposit.amount_usd),
        'redirect_url': deposit.redirect_url,  # card payments
        'instructions': getattr(paynow_response, 'instructions', None),  # mobile money
        'expire_time': deposit.expire_time,
    }, status=201)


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
    changes. Rather than trust the POST body's hash directly, we re-check the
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


# ──────────────────────────────────────────────
# PASSWORD RESET
# ──────────────────────────────────────────────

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


# ──────────────────────────────────────────────
# CURRENCY DETECTION
# (this whole block was pasted twice in the original file)
# ──────────────────────────────────────────────

COUNTRY_CURRENCY_MAP = {
    'GB': 'GBP', 'US': 'USD', 'IN': 'INR', 'EU': 'EUR',
    'DE': 'EUR', 'FR': 'EUR', 'CA': 'CAD', 'AU': 'AUD',
    'ZW': 'USD', 'ZA': 'ZAR', 'NG': 'NGN', 'AE': 'AED',
    # extend as needed — falls back to USD for anything unmapped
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
        cache.set(key, rate, 6 * 60 * 60)  # 6h, same TTL as the INR cache
    return rate


# ── Geolocation providers ────────────────────────────────────────────────
# A single provider (ipapi.co) hit its free-tier cap and every visitor fell
# back to the same country. Same fallback-chain pattern as the ETH feeds:
# first provider to return a usable country code wins. All are free/keyless.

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


def _fetch_country_ip_api_com(ip):
    # ip-api.com — a different service from ipapi.co despite the name. Free
    # tier is HTTP-only, 45 req/min; kept last since plaintext HTTP is the
    # least preferred hop.
    resp = requests.get(f'http://ip-api.com/json/{ip}', timeout=4)
    data = resp.json()
    if data.get('status') != 'success':
        raise RuntimeError(data.get('message', 'ip-api.com error'))
    return data.get('countryCode')


_COUNTRY_PROVIDERS = [
    ('ipapi.co', _fetch_country_ipapi),
    ('ipwho.is', _fetch_country_ipwhois),
    ('freeipapi.com', _fetch_country_freeipapi),
    ('ip-api.com', _fetch_country_ip_api_com),
]

GEO_CACHE_TTL = 6 * 60 * 60


def _detect_country(ip):
    """Returns a 2-letter country code, or 'US' if every provider fails or
    the IP can't be resolved (e.g. localhost/private IP)."""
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
    country = _detect_country(ip)

    currency = COUNTRY_CURRENCY_MAP.get(country, 'USD')
    try:
        rate = _get_rate('GBP', currency) or 1.0  # prices are stored in GBP
    except requests.exceptions.RequestException:
        rate = 1.0

    return Response({
        'country': country,
        'currency': currency,
        'symbol': CURRENCY_SYMBOLS.get(currency, currency),
        'rate': rate,
    })


# ──────────────────────────────────────────────
# STORIES MUSIC PICKER + SETTINGS
# ──────────────────────────────────────────────

MAX_RECENT = 8


def _get_or_create_settings(user):
    obj, _ = UserSettings.objects.get_or_create(user=user)
    return obj


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def music_preference(request):
    """
    GET /api/settings/music-preference/ — learned genre weighting + recent
    picks for the Stories music picker. Background read — a stale session
    here should fail quietly in the picker, not redirect the user out of an
    in-progress story upload.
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
    new = request.data.get("new_password", "")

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
    token_blacklist app (add rest_framework_simplejwt.token_blacklist to
    INSTALLED_APPS and migrate if it isn't there yet). The current access
    token stays valid until it expires naturally, but no session can renew.
    """
    try:
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
    except ImportError:
        return Response({"detail": "Token blacklist app not installed."}, status=501)

    for token in OutstandingToken.objects.filter(user=request.user):
        BlacklistedToken.objects.get_or_create(token=token)

    return Response({"success": True})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def deactivate_account(request):
    """
    Soft: flips a flag, does NOT touch CustomUser.is_active (that would block
    the user from logging back in). Hiding profile/posts/artworks from public
    views needs a `settings.deactivated_at is not None` check added to the
    querysets behind ViewProfile / user_posts_by_username / getUserArtworks.
    """
    obj = _get_or_create_settings(request.user)
    obj.deactivated_at = timezone.now()
    obj.save(update_fields=["deactivated_at"])
    return Response({"success": True})


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_account(request):
    """
    Anonymizes rather than hard-deletes, so provenance records and completed
    sales survive account closure for buyers' ownership records.
    """
    user = request.user
    user.username = f"deleted-user-{user.pk}"
    user.email = f"deleted-{user.pk}@controlledmotives.com"
    user.set_unusable_password()
    user.is_active = False
    user.save(update_fields=["username", "email", "password", "is_active"])

    try:
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
    except ImportError:
        pass

    return Response({"success": True})



# ─────────────────────────────────────────────────────────────────────────────
# APPEND to profiles/views.py.
# Put the imports with your other imports (aliased so they can't shadow
# anything you already import, e.g. your own `serializers` module).
# ─────────────────────────────────────────────────────────────────────────────
import logging as _logging
import re as _re

from rest_framework import serializers as drf_serializers
from rest_framework import status as drf_status
from rest_framework.permissions import AllowAny as _AllowAny
from rest_framework.response import Response as _Response
from rest_framework.settings import api_settings as _api_settings
from rest_framework.throttling import AnonRateThrottle as _AnonRateThrottle
from rest_framework.views import APIView as _APIView

from .models import (  # extend your existing `from .models import ...` line instead if you prefer

    ReferralVisit,
    ShareEvent,
)

share_logger = _logging.getLogger(__name__)

_SHARE_REF_RE = _re.compile(r"^[A-Za-z0-9_.@+-]{1,150}$")
_SHARE_TOKEN_RE = _re.compile(r"^[\w.-]{0,64}$")


def _check(pattern, value, message):
    if value and not pattern.match(value):
        raise drf_serializers.ValidationError(message)
    return value




class _ShareAnonThrottle(_AnonRateThrottle):
    """Uses DEFAULT_THROTTLE_RATES[scope] if set in settings, else 60/min."""

    default_rate = "60/min"

    def get_rate(self):
        return _api_settings.DEFAULT_THROTTLE_RATES.get(self.scope) or self.default_rate


class ShareTrackThrottle(_ShareAnonThrottle):
    scope = "share_track"


class ShareVisitThrottle(_ShareAnonThrottle):
    scope = "share_visit"


class _ShareBeaconView(_APIView):
    """Public, unauthenticated, write-only analytics endpoint."""

    authentication_classes = []  # a stale/expired JWT must never cause a 401 here
    permission_classes = [_AllowAny]
    serializer_class = None

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        if not serializer.is_valid():
            return _Response(serializer.errors, status=drf_status.HTTP_400_BAD_REQUEST)
        try:
            self.save(serializer.validated_data)
        except Exception:  # analytics must never 500 into the UX
            share_logger.exception("share: failed to record %s", self.__class__.__name__)
        return _Response(status=drf_status.HTTP_204_NO_CONTENT)


class ShareTrackView(_ShareBeaconView):
    throttle_classes = [ShareTrackThrottle]
    serializer_class = ShareTrackSerializer

    def save(self, data):
        ShareEvent.objects.create(**data)


class ReferralVisitView(_ShareBeaconView):
    throttle_classes = [ShareVisitThrottle]
    serializer_class = ReferralVisitSerializer

    def save(self, data):
        ReferralVisit.objects.create(
            ref=data["ref"],
            channel=data["channel"],
            campaign=data["campaign"],
            landing_path=data["path"],
            visitor_id=data["visitor_id"],
        )


# ── Advisor Desk Invitation Requests ──────────────────────────────────────

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from rest_framework import mixins, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.throttling import AnonRateThrottle

from .models import InvitationRequest
from .serializers import (
    InvitationRequestAdminSerializer,
    InvitationRequestCreateSerializer,
)

from desk.models import Invitation as DeskInvitation
from desk.models import Member as DeskMember
from desk.security import new_secret, sha256

from profiles.emails import EmailSendError, send_invitation_email


logger = logging.getLogger(__name__)


class InvitationSubmitThrottle(AnonRateThrottle):
    """Keeps the public invitation request form from being flooded."""
    rate = "5/hour"


class InvitationRequestViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    POST   /api/invitations/       Public, throttled invitation request.
    GET    /api/invitations/       Admin-only invitation request list.
    GET    /api/invitations/<id>/  Admin-only invitation request detail.
    PATCH  /api/invitations/<id>/  Admin-only approval or review update.

    Approving a request creates and emails an Advisor Desk invitation.
    """

    queryset = InvitationRequest.objects.select_related("reviewed_by")

    http_method_names = [
        "get",
        "post",
        "patch",
        "head",
        "options",
    ]

    def get_permissions(self):
        if self.action == "create":
            return [AllowAny()]

        return [IsAdminUser()]

    def get_throttles(self):
        if self.action == "create":
            return [InvitationSubmitThrottle()]

        return super().get_throttles()

    def get_serializer_class(self):
        if self.action == "create":
            return InvitationRequestCreateSerializer

        return InvitationRequestAdminSerializer

    def perform_update(self, serializer):
        instance = serializer.instance

        old_status = instance.status
        new_status = serializer.validated_data.get(
            "status",
            old_status,
        )

        # Approved requests cannot be changed back to another status.
        if old_status == InvitationRequest.Status.APPROVED:
            if new_status != old_status:
                raise ValidationError(
                    "An approved request cannot be changed."
                )

        # Only create an Advisor Desk invitation on first approval.
        if (
            new_status == InvitationRequest.Status.APPROVED
            and old_status != InvitationRequest.Status.APPROVED
        ):
            role = self.request.data.get("desk_role")

            valid_roles = dict(DeskMember.ROLE_CHOICES)

            if role not in valid_roles:
                raise ValidationError({
                    "desk_role": (
                        "Choose a valid Advisor Desk staff role."
                    )
                })

            email = instance.email.strip().lower()

            # Do not invite an existing Desk member.
            if DeskMember.objects.filter(
                email__iexact=email
            ).exists():
                raise ValidationError({
                    "email": (
                        "This email already has an Advisor Desk account."
                    )
                })

            now = timezone.now()

            # Generate a one-time Desk invitation code.
            code = new_secret()[:24]

            # Keep approval and invitation creation together.
            with transaction.atomic():

                serializer.save(
                    reviewed_by=self.request.user,
                    reviewed_at=now,
                )

                # Expire previous unused invitations for this email.
                DeskInvitation.objects.filter(
                    email__iexact=email,
                    redeemed_at__isnull=True,
                    expires_at__gt=now,
                ).update(
                    expires_at=now,
                )

                # Create the new Desk invitation.
                DeskInvitation.objects.create(
                    code_hash=sha256(code),
                    email=email,
                    role=role,
                    expires_at=now + timedelta(days=7),
                )

                # Generate the Advisor Desk acceptance URL.
                invitation_url = (
                    f"{settings.FRONTEND_URL.rstrip('/')}/desk"
                    f"?code={code}"
                )

                # Send the Advisor Desk invitation email.
                try:
                    send_invitation_email(
                        email=email,
                        invitation_url=invitation_url,
                        days=7,
                    )

                except EmailSendError as exc:
                    logger.exception(
                        "Advisor Desk invitation email failed for %s",
                        email,
                    )

                    raise ValidationError(
                        "The Advisor Desk invitation email could not "
                        "be sent. The approval was not saved. "
                        "Please try again."
                    ) from exc

            return

        # Ordinary review updates that do not approve the request.
        serializer.save(
            reviewed_by=self.request.user,
            reviewed_at=timezone.now(),
        )
