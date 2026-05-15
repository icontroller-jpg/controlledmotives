from rest_framework import serializers, viewsets
from .models import (
    Artwork, FineArt, Artist, ThriftStoreItem, Painting, DrawingArtwork, AbstractArtwork,
    AestheticMoment, Notification, SubscriptionPlan,  BlockchainWallet,
    EthereumTransaction, Post, Like, Feedback, CinematographyGallery, PhotographyContent,
    ArtGallery, ArtCategory, Profile, ConceptualMixedMedia, FashionArt, VirtualInteractiveArt,
    ExhibitionPlan, UserSubscription, PostImage
)
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.filters import SearchFilter, OrderingFilter
from django_filters.rest_framework import DjangoFilterBackend
from django.http import JsonResponse
import json
from rest_framework.throttling import UserRateThrottle
from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_exempt
import requests
from rest_framework.generics import ListAPIView
from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken
import requests as pyrequests
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from rest_framework.decorators import api_view
from .serializers import (
    ArtworkSerializer, FineArtSerializer, ThriftStoreItemSerializer, PaintingSerializer,
    DrawingArtworkSerializer, NotificationSerializer, SubscriptionPlanSerializer, EthereumTransactionSerializer, PostSerializer,
    AestheticMomentSerializer, CinematographyGallerySerializer, PhotographyContentSerializer, ArtGallerySerializer, ArtCategorySerializer, ConceptualMixedMediaSerializer,
    FashionArtSerializer, VirtualInteractiveArtSerializer
)
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.decorators import permission_classes
from django.db.models import Q
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
import stripe
from web3 import Web3

from django.http import HttpResponse
from django.views.generic import View
import os
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from .models import Artist
from .serializers import ArtistSerializer
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import CustomUser
from .serializers import CustomUserSerializer




@api_view(['POST'])
def google_signup(request):
    email = request.data.get('email')
    username = request.data.get('username')
    google_id = request.data.get('google_id')
    profile_image_url = request.data.get('profile_image_url')

    user, created = CustomUser.objects.get_or_create(email=email, defaults={
        'username': username,
        'google_id': google_id,
        'profile_image_url': profile_image_url,
        'is_artist': True,
    })

    return Response(CustomUserSerializer(user).data)

class AllArtistsAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        artists = Artist.objects.all().select_related('user')
        serializer = ArtistSerializer(artists, many=True, context={'request': request})
        return Response(serializer.data)


class RegisterArtistView(APIView):
    def post(self, request):
        serializer = ArtistSignupSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response({"message": "Artist registered successfully"}, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class FrontendAppView(View):
    def get(self, request):
        from django.http import JsonResponse
        return JsonResponse({"status": "API running"})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_profile(request):
    try:
        artist = Artist.objects.get(user=request.user)
        serializer = ArtistSerializer(artist)
        return Response({
            "user_id": request.user.id,
            "artist": serializer.data
        }, status=status.HTTP_200_OK)
    except Artist.DoesNotExist:
        return Response(
            {"error": "Artist profile not found"},
            status=status.HTTP_404_NOT_FOUND
        )

@api_view(['GET'])
@permission_classes([AllowAny])
def me(request):
    from .limits import can_post, get_monthly_post_count, is_first_month

    user = request.user

    artist = None
    if hasattr(user, "artist"):
        artist = {
            "id":              user.artist.id,
            "bio":             user.artist.bio,
            "category":        user.artist.category,
            "profile_picture": user.artist.profile_picture.url if user.artist.profile_picture else None
        }

    # Plan info
    plan            = getattr(user, 'plan', 'free')
    plan_expires_at = getattr(user, 'plan_expires_at', None)
    allowed, reason, limit, current = can_post(user) if user.is_authenticated else (False, 'unauthenticated', 0, 0)

    return Response({
        "user": {
            "id":       user.id,
            "username": user.username,
            "email":    user.email,
            "is_collector": user.is_collector,
        },
        "artist": artist,
        "plan": {
            "name":        plan,
            "posts_used":  current,
            "posts_limit": limit,
            "can_post":    allowed,
            "reason":      reason,
            "expires_at":  plan_expires_at,
            "is_first_month": is_first_month(user) if user.is_authenticated else False,
        }
    })

NFT_STORAGE_API_URL = 'https://api.nft.storage/upload'
from rest_framework.permissions import AllowAny
from rest_framework.decorators import api_view, permission_classes
from .emails import send_welcome_email, send_payment_status_email
from .signals import _ensure_wallet


@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
def google_auth(request):
    import os, traceback, requests as pyrequests
    from google.oauth2 import id_token
    from google.auth.transport import requests as google_requests

    token = request.data.get("token")
    code = request.data.get("code")
    redirect_uri = "https://api.controlledmotives.com/auth/callback"

    client_id = os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("VITE_GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")

    if not client_id:
        return Response({"error": "GOOGLE_CLIENT_ID not set"}, status=500)

    try:
        if token:
            idinfo = id_token.verify_oauth2_token(
                token,
                google_requests.Request(),
                client_id,
            )
        elif code:
            if not redirect_uri:
                return Response({"error": "redirect_uri required"}, status=400)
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
            idinfo = id_token.verify_oauth2_token(
                id_token_str,
                google_requests.Request(),
                client_id,
            )
        else:
            return Response({"error": "token or code required"}, status=400)
    except ValueError as e:
        return Response({"error": f"Token verification failed: {e}"}, status=400)
    except Exception:
        return Response({"error": traceback.format_exc()}, status=500)

    email = idinfo.get("email")
    name  = idinfo.get("name", "")

    if not email:
        return Response({"error": "No email in token"}, status=400)

    user = CustomUser.objects.filter(email=email).first()

    if not user:
        base_username = email.split("@")[0]
        username = base_username
        counter = 1
        while CustomUser.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
        user = CustomUser.objects.create_user(
            username=username,
            email=email,
            first_name=name.split(" ")[0] if name else "",
            last_name=" ".join(name.split(" ")[1:]) if name else "",
        )
        # Welcome email — only for brand new users
        try:
            send_welcome_email(user)
        except Exception as e:
            print(f"Welcome email error: {e}")

    # Ensure wallet exists and wallet_address is synced — covers both new
    # and returning users (post_save signal only fires on create/save, not fetch)
    _ensure_wallet(user)

    refresh = RefreshToken.for_user(user)
    return Response({
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    })


@csrf_exempt
def google_callback(request):
    code = request.GET.get("code")
    if not code:
        return JsonResponse({"error": "No code"}, status=400)

    client_id     = os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("VITE_GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    redirect_uri  = "https://api.controlledmotives.com/auth/callback"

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
        idinfo = id_token.verify_oauth2_token(
            id_token_str,
            google_requests.Request(),
            client_id,
        )
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)

    email = idinfo.get("email")
    name  = idinfo.get("name", "")

    if not email:
        return JsonResponse({"error": "No email in token"}, status=400)

    user = CustomUser.objects.filter(email=email).first()
    if not user:
        base_username = email.split("@")[0]
        username, counter = base_username, 1
        while CustomUser.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
        user = CustomUser.objects.create_user(
            username=username,
            email=email,
            first_name=name.split(" ")[0] if name else "",
            last_name=" ".join(name.split(" ")[1:]) if name else "",
        )
        # Welcome email — only for brand new users
        try:
            send_welcome_email(user)
        except Exception as e:
            print(f"Welcome email error: {e}")

    # Ensure wallet exists and wallet_address is synced — covers both new
    # and returning users (post_save signal only fires on create/save, not fetch)
    _ensure_wallet(user)

    refresh = RefreshToken.for_user(user)
    return redirect(
        f"https://controlledmotives.com/auth/callback"
        f"?access={str(refresh.access_token)}&refresh={str(refresh)}"
    )

@api_view(['GET'])
@permission_classes([AllowAny])
def collector_profile(request, username):
    try:
        user = CustomUser.objects.get(username=username)
    except CustomUser.DoesNotExist:
        return Response({'error': 'User not found'}, status=404)

    if not user.is_collector:
        return Response({'error': 'This collector profile doesn\'t exist.'}, status=404)

    owned = Post.objects.filter(
        buyer=user,
        mint_status="minted"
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
        'username':          user.username,
        'first_name':        user.first_name,
        'last_name':         user.last_name,
        'is_collector':      True,
        'profile_picture':   profile_picture,
        'collection':        PostSerializer(owned, many=True, context={'request': request}).data,
        'total_collected':   owned.count(),
        'following_count':   Follow.objects.filter(follower=user).count(),
        'followers_count':   Follow.objects.filter(following=user).count(),
        'following_artists': ArtistSerializer(following_artists, many=True, context={'request': request}).data,
    })

def get_behance_artworks(request):
    file_path = os.path.join("media", "behance_artworks.json")
    try:
        with open(file_path, "r") as f:
            data = json.load(f)
        return JsonResponse(data, safe=False)
    except FileNotFoundError:
        return JsonResponse({"error": "File not found"}, status=404)


def index(request):
    return render(request, 'frontend/index.html')

w3 = Web3(Web3.HTTPProvider('https://mainnet.infura.io/v3/YOUR_INFURA_PROJECT_ID'))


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


@api_view(['GET'])
def create_ethereum_wallet(request):
    acct = Account.create()
    return Response({
        'address': acct.address,
        'private_key': acct.key.hex(),
    })

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_wallet(request):
    wallet_address = request.data.get('wallet_address')
    if not wallet_address:
        return Response({'detail': 'Wallet address is required.'}, status=status.HTTP_400_BAD_REQUEST)
    user = request.user
    user.wallet_address = wallet_address
    user.save()
    return Response({'detail': 'Wallet address saved successfully.'}, status=status.HTTP_200_OK)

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
        tx = {
            'nonce': nonce,
            'to': recipient,
            'value': value,
            'gas': 21000,
            'gasPrice': w3.toWei('50', 'gwei'),
        }
        signed_tx = w3.eth.account.sign_transaction(tx, private_key=SENDER_PRIVATE_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed_tx.rawTransaction)
        return Response({'detail': 'Transaction sent', 'tx_hash': tx_hash.hex()}, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({'detail': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


#===============================================

import stripe
from django.utils import timezone
from datetime import timedelta

stripe.api_key = os.environ.get('STRIPE_SECRET_KEY', '')

# ── Price IDs from your Stripe dashboard ─────────────────────────
STRIPE_PRICES = {
    'starter_monthly': os.environ.get('STRIPE_STARTER_MONTHLY_PRICE_ID'),
    'starter_annual': os.environ.get('STRIPE_STARTER_ANNUAL_PRICE_ID'),
    'pro_monthly': os.environ.get('STRIPE_PRO_MONTHLY_PRICE_ID'),
    'pro_annual': os.environ.get('STRIPE_PRO_ANNUAL_PRICE_ID'),
}

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_subscription(request):
    """Create a Stripe checkout session for a plan upgrade."""
    plan = request.data.get('plan')

    if plan not in STRIPE_PRICES:
        return Response({'error': 'Invalid plan. Choose starter or pro.'}, status=400)

    if not STRIPE_PRICES[plan]:
        return Response({'error': f'STRIPE_{plan.upper()}_PRICE_ID not configured.'}, status=500)

    user = request.user

    # Create Stripe customer if not exists
    if not getattr(user, 'stripe_customer_id', None):
        customer = stripe.Customer.create(
            email    = user.email,
            metadata = {'user_id': user.id, 'username': user.username},
        )
        user.stripe_customer_id = customer.id
        user.save()

    try:
        session = stripe.checkout.Session.create(
            customer             = user.stripe_customer_id,
            payment_method_types = ['card'],
            line_items=[{
                'price':    STRIPE_PRICES[plan],
                'quantity': 1,
            }],
            mode        = 'subscription',
            success_url = f"{settings.FRONTEND_URL}/pricing?success=true&plan={plan}",
            cancel_url  = f"{settings.FRONTEND_URL}/pricing?cancelled=true",
            metadata    = {'user_id': str(user.id), 'plan': plan},
        )
        return Response({'checkout_url': session.url})


    except Exception as e:

        print("========== STRIPE ERROR ==========")

        traceback.print_exc()

        print("==================================")

        return Response({

            'error': str(e)

        }, status=500)

@api_view(['GET'])
@permission_classes([AllowAny])
def search_users(request):
    q = request.GET.get('q', '').strip()
    if not q:
        return Response({'results': []})

    users = CustomUser.objects.filter(
        username__icontains=q
    ).values('id', 'username', 'profile_image_url')[:10]

    return Response({'results': list(users)})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cancel_plan(request):
    """Cancel active Stripe subscription at period end."""
    user = request.user

    if not getattr(user, 'stripe_customer_id', None):
        return Response({'error': 'No active subscription found.'}, status=400)

    try:
        subscriptions = stripe.Subscription.list(
            customer = user.stripe_customer_id,
            status   = 'active',
            limit    = 1,
        )

        if not subscriptions.data:
            return Response({'error': 'No active subscription found.'}, status=400)

        stripe.Subscription.modify(
            subscriptions.data[0].id,
            cancel_at_period_end=True,
        )
        return Response({'detail': 'Subscription will cancel at end of billing period.'})

    except stripe.error.StripeError as e:
        return Response({'error': str(e)}, status=400)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_plan(request):
    from .limits import can_post, is_first_month
    allowed, reason, limit, current = can_post(request.user)
    return Response({
        'name':           getattr(request.user, 'plan', 'free'),
        'posts_used':     current,
        'posts_limit':    limit,
        'can_post':       allowed,
        'reason':         reason,
        'expires_at':     getattr(request.user, 'plan_expires_at', None),
        'is_first_month': is_first_month(request.user),
    })

@csrf_exempt
def subscription_webhook(request):

    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    secret = os.environ.get('STRIPE_WEBHOOK_SECRET')

    try:
        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            secret
        )

    except ValueError:
        return JsonResponse({'error': 'Invalid payload'}, status=400)

    except stripe.error.SignatureVerificationError:
        return JsonResponse({'error': 'Invalid signature'}, status=400)

    print("STRIPE EVENT:", event['type'])

    # ============================================================
    # CHECKOUT COMPLETED
    # ============================================================

    if event['type'] == 'checkout.session.completed':

        session = event['data']['object']

        user_id = session.get('metadata', {}).get('user_id')
        plan_name = session.get('metadata', {}).get('plan')

        if user_id and plan_name:

            try:

                user = CustomUser.objects.get(id=user_id)

                # Find plan in database
                plan_obj = SubscriptionPlan.objects.get(
                    name=plan_name
                )

                # Create or update user subscription
                subscription, created = UserSubscription.objects.get_or_create(
                    user=user
                )

                subscription.plan = plan_obj
                subscription.is_active = True
                subscription.start_date = timezone.now()

                subscription.end_date = (
                        timezone.now() +
                        timedelta(days=plan_obj.duration_days)
                )

                subscription.stripe_checkout_session_id = session.get('id')

                subscription.stripe_subscription_id = session.get(
                    'subscription'
                )

                subscription.save()

                print(
                    f"SUBSCRIPTION ACTIVATED: "
                    f"{user.username} -> {plan_obj.name}"
                )

            except CustomUser.DoesNotExist:

                print("USER NOT FOUND")

            except SubscriptionPlan.DoesNotExist:

                print("PLAN NOT FOUND:", plan_name)

            except Exception as e:

                print("WEBHOOK ERROR:", str(e))

    # ============================================================
    # SUBSCRIPTION RENEWED
    # ============================================================

    elif event['type'] == 'invoice.payment_succeeded':

        invoice = event['data']['object']

        customer_id = invoice.get('customer')

        if customer_id:

            try:

                user = CustomUser.objects.get(
                    stripe_customer_id=customer_id
                )

                user.plan_expires_at = timezone.now() + timedelta(days=30)

                user.save()

                print(f"PLAN RENEWED: {user.username}")

            except CustomUser.DoesNotExist:
                pass

    # ============================================================
    # SUBSCRIPTION CANCELLED
    # ============================================================

    elif event['type'] in (
        'customer.subscription.deleted',
        'invoice.payment_failed'
    ):

        customer_id = event['data']['object'].get('customer')

        if customer_id:

            try:

                user = CustomUser.objects.get(
                    stripe_customer_id=customer_id
                )

                user.plan = 'free'
                user.plan_expires_at = None

                user.save()

                print(f"PLAN CANCELLED: {user.username}")

            except CustomUser.DoesNotExist:
                pass

    return JsonResponse({'status': 'ok'})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_wallet(request):

    wallet = request.data.get('wallet_address')

    if not wallet:
        return Response(
            {'error': 'Wallet required'},
            status=400
        )

    request.user.wallet_address = wallet
    request.user.save()

    return Response({
        'success': True,
        'wallet_address': request.user.wallet_address
    })


import hmac
import hashlib
import base64
from urllib.parse import urlencode, quote
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def get_moonpay_url(request):
    wallet_address  = request.data.get('wallet_address')
    currency_amount = request.data.get('currency_amount', '0.01')
    post_id         = request.data.get('post_id')

    # ✅ Record the buyer before redirecting to MoonPay
    try:
        post        = Post.objects.get(id=post_id)
        post.buyer  = request.user
        post.save()
    except Post.DoesNotExist:
        return Response({'error': 'Post not found'}, status=404)

    base_url = "https://buy-sandbox.moonpay.com/v2/buy"

    query_params = {
        "apiKey":                  settings.MOONPAY_API_KEY,
        "currencyCode":            "eth",
        "walletAddress":           wallet_address,
        "baseCurrencyCode":        "usd",
        "baseCurrencyAmount":      str(currency_amount),
        "externalTransactionId":   str(post_id),
        "paymentMethod":           "credit_debit_card",
        "lockAmount":              "true",
        "colorCode":               "%23ffffff",
    }

    query_string = urlencode(query_params)

    message_to_sign = f"?{query_string}"

    secret_key = settings.MOONPAY_SECRET_KEY.encode()

    signature = hmac.new(
        secret_key,
        msg=message_to_sign.encode(),
        digestmod=hashlib.sha256
    ).digest()

    signature_b64 = base64.b64encode(signature).decode()

    final_url = f"{base_url}?{query_string}&signature={quote(signature_b64)}"

    return Response({"url": final_url})




from urllib.parse import urlencode, quote
@csrf_exempt
@api_view(['POST'])
def moonpay_webhook(request):
    import json
    from .emails import send_payment_status_email, send_purchase_confirmation_email, send_collector_welcome_email

    print("=== MOONPAY WEBHOOK HIT ===")
    print("METHOD:", request.method)
    print("RAW DATA:")
    print(json.dumps(request.data, indent=2))

    try:
        data     = request.data.get("data", request.data)
        post_id  = data.get("externalTransactionId")
        tx_hash  = data.get("transactionHash")
        token_id = data.get("tokenId")
        status   = data.get("status")

        print("POST ID:", post_id)
        print("TX HASH:", tx_hash)
        print("TOKEN ID:", token_id)
        print("STATUS:", status)

        if not post_id:
            return Response({"error": "Missing externalTransactionId"}, status=400)

        try:
            post = Post.objects.get(id=post_id)
        except Post.DoesNotExist:
            return Response({"error": "Post not found"}, status=404)

        STATUS_MAP = {
            "waitingPayment":       "pending",
            "pending":              "pending",
            "waitingAuthorization": "pending",
            "completed":            "minted",
            "failed":               "failed",
            "cancelled":            "cancelled",
        }

        mapped_status = STATUS_MAP.get(status)

        if not mapped_status:
            print(f"UNKNOWN STATUS RECEIVED: {status} — ignoring")
            return Response({"ok": True, "ignored": True, "status": status})

        if mapped_status == "minted":
            if tx_hash:
                post.transaction_id = tx_hash
            if token_id:
                post.token_id = token_id
            post.mint_date   = timezone.now()
            post.mint_status = "minted"
            post.is_for_sale = False
            post.save()
            print("POST MARKED AS SOLD")

            # ── certify collector + send correct email ──
            buyer = post.buyer
            if buyer and buyer.email:
                try:
                    if not getattr(buyer, 'is_collector', False):
                        # first purchase — certify + special welcome
                        buyer.is_collector = True
                        buyer.save()
                        print(f"COLLECTOR CERTIFIED: {buyer.username}")
                        send_collector_welcome_email(buyer, post)
                    else:
                        # repeat buyer — standard confirmation
                        send_purchase_confirmation_email(buyer, post)
                except Exception as e:
                    print(f"Purchase email error: {e}")

        elif mapped_status in ("failed", "cancelled"):
            post.mint_status = mapped_status
            post.is_for_sale = True
            post.save()
            print(f"PAYMENT {mapped_status.upper()} — artwork re-listed")

            # ── notify buyer: payment failed ──
            buyer = post.buyer
            if buyer and buyer.email:
                try:
                    send_payment_status_email(buyer, post, mapped_status)
                except Exception as e:
                    print(f"Payment failed email error: {e}")

        elif mapped_status == "pending":
            post.mint_status = "pending"
            post.save()
            print("PAYMENT PENDING — no sale status change")

            # ── notify buyer: payment processing ──
            buyer = post.buyer
            if buyer and buyer.email:
                try:
                    send_payment_status_email(buyer, post, "pending")
                except Exception as e:
                    print(f"Payment pending email error: {e}")

        print("POST UPDATED SUCCESSFULLY")

        return Response({
            "ok":          True,
            "post_id":     post.id,
            "status":      status,
            "mint_status": post.mint_status,
            "is_for_sale": post.is_for_sale,
        })

    except Exception as e:
        print("WEBHOOK ERROR:", str(e))
        return Response({"error": str(e)}, status=500)



class VirtualInteractiveArtViewSet(viewsets.ModelViewSet):
    queryset = VirtualInteractiveArt.objects.all()
    serializer_class = VirtualInteractiveArtSerializer
    permission_classes = [IsAuthenticated]

class ArtistViewSet(viewsets.ModelViewSet):
    queryset = Artist.objects.filter(
        user__is_artist=True
    ).select_related('user').order_by('-created_at')
    serializer_class = ArtistSerializer
    permission_classes = [AllowAny]


from rest_framework.mixins import ListModelMixin, CreateModelMixin
from rest_framework.viewsets import GenericViewSet

class ArtworkViewSet(ListModelMixin, CreateModelMixin, GenericViewSet):
    queryset = Artwork.objects.all().order_by('-created_at')
    serializer_class = ArtworkSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['art_type', 'is_for_sale', 'is_featured', 'is_trending', 'blockchain']
    search_fields = ['title', 'description', 'artist__username']
    ordering_fields = ['created_at', 'price']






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

class ConceptualMixedMediaViewSet(viewsets.ModelViewSet):
    queryset = ConceptualMixedMedia.objects.all()
    serializer_class = ConceptualMixedMediaSerializer
    permission_classes = [IsAuthenticated]

class FashionArtViewSet(viewsets.ModelViewSet):
    queryset = FashionArt.objects.all()
    serializer_class = FashionArtSerializer
    permission_classes = [IsAuthenticated]

class SubscriptionPlanViewSet(viewsets.ModelViewSet):
    queryset = SubscriptionPlan.objects.all()
    serializer_class = SubscriptionPlanSerializer
    permission_classes = [IsAuthenticated]


from .minting import pin_image_to_ipfs, pin_metadata_to_ipfs, create_lazy_voucher
from .limits import can_post
from django.utils import timezone
import time

class PostViewSet(viewsets.ModelViewSet):
    serializer_class   = PostSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Post.objects.all().order_by('-created_at')\
            .select_related('user')\
            .prefetch_related('post_images', 'likes')

    def list(self, request, *args, **kwargs):
        username = request.query_params.get('username')
        qs = self.get_queryset()
        if username:
            qs = qs.filter(user__username=username)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):

        # ── Plan gate ─────────────────────────────────────────────
        allowed, reason, limit, current = can_post(request.user)
        if not allowed:
            messages = {
                'free_limit': (
                    f'You have used all {limit} free posts this month. '
                    'Upgrade to keep posting.'
                ),
                'free_renewal_limit': (
                    'Free plan allows 1 post per month after your first month. '
                    'Upgrade for more.'
                ),
                'monthly_limit': (
                    f'You have posted {current}/{limit} times this month. '
                    'Upgrade to Pro for unlimited posts.'
                ),
            }
            return Response({
                'error':       'Post limit reached.',
                'detail':      messages.get(reason, 'Upgrade your plan to post more.'),
                'current':     current,
                'limit':       limit,
                'plan':        getattr(request.user, 'plan', 'free'),
                'reason':      reason,
                'upgrade_url': '/pricing',
            }, status=403)

        # ── Inputs ────────────────────────────────────────────────
        title       = request.data.get('title', '').strip()
        description = request.data.get('description', '').strip()
        art_type    = request.data.get('art_type', '')
        price       = request.data.get('price', '0.001')
        blockchain  = request.data.get('blockchain', 'ethereum')
        is_nft      = str(request.data.get('is_nft',     'false')).lower() == 'true'
        is_for_sale = str(request.data.get('is_for_sale', 'true')).lower()  == 'true'
        files       = request.FILES.getlist('images')

        if not title:
            return Response({'error': 'Title is required.'}, status=400)
        if not files:
            return Response({'error': 'At least one image is required.'}, status=400)

        # ── Save post ─────────────────────────────────────────────
        post = Post.objects.create(
            user        = request.user,
            title       = title,
            content     = description,
            art_type    = art_type,
            blockchain  = blockchain,
            is_nft      = is_nft,
            is_for_sale = is_for_sale,
            mint_status = 'pending',
        )

        for i, f in enumerate(files):
            PostImage.objects.create(post=post, image=f, order=i)

        # ── Lazy mint if NFT ──────────────────────────────────────
        if is_nft:
            try:
                image_url = pin_image_to_ipfs(files[0])
                token_uri = pin_metadata_to_ipfs(
                    title           = title,
                    description     = description,
                    image_url       = image_url,
                    artist_username = request.user.username,
                    art_type        = art_type,
                )
                artist_wallet = getattr(request.user, 'wallet_address', None) \
                                or settings.PLATFORM_WALLET_ADDRESS
                nonce   = int(time.time())
                voucher = create_lazy_voucher(
                    token_uri     = token_uri,
                    artist_wallet = artist_wallet,
                    min_price_eth = float(price) if price else 0.001,
                    nonce         = nonce,
                )
                post.token_uri          = token_uri
                post.voucher_signature  = voucher['signature']
                post.voucher_nonce      = nonce
                post.min_price_eth      = voucher['minPrice']
                post.blockchain_address = settings.NFT_CONTRACT_ADDRESS
                post.mint_status        = 'voucher_ready'
                post.save()

            except Exception as e:
                post.mint_status = 'failed'
                post.save()
                serializer = PostSerializer(post, context={'request': request})
                return Response({
                    **serializer.data,
                    'mint_error': str(e)
                }, status=201)

        serializer = PostSerializer(post, context={'request': request})
        return Response(serializer.data, status=201)

    def destroy(self, request, *args, **kwargs):
        post = self.get_object()
        if post.user != request.user:
            return Response({'error': 'Not your post.'}, status=403)
        post.delete()
        return Response(status=204)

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


@api_view(['POST'])
def artist_signup(request):
    username = request.data.get('username')
    email = request.data.get('email')
    password = request.data.get('password')
    bio = request.data.get('bio', '')
    category = request.data.get('category', 'upcoming')
    profile_picture = request.FILES.get('profile_picture')
    try:
        user = User.objects.create_user(username=username, email=email, password=password)
        artist = Artist.objects.create(user=user, bio=bio, category=category, profile_picture=profile_picture)
        artist_data = ArtistSerializer(artist)
        return Response({'artist': artist_data.data, 'message': 'Account created successfully!'}, status=status.HTTP_201_CREATED)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

class PhotographyContentViewSet(viewsets.ModelViewSet):
    queryset = PhotographyContent.objects.all()
    serializer_class = PhotographyContentSerializer
    permission_classes = [IsAuthenticated]

class AestheticMomentViewSet(viewsets.ModelViewSet):
    queryset = AestheticMoment.objects.all()
    serializer_class = AestheticMomentSerializer
    permission_classes = [IsAuthenticated]

class ArtworkViewSet(viewsets.ModelViewSet):
    queryset = Artwork.objects.all()
    serializer_class = ArtworkSerializer
    permission_classes = [AllowAny]


class ArtistSignupView(APIView):
    def post(self, request, *args, **kwargs):
        data = request.data
        serializer = ArtistSignupSerializer(data=data)
        if serializer.is_valid():
            serializer.save()
            return Response({'message': 'Signup successful.', 'user': serializer.data}, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class LoginView(APIView):
    throttle_classes = [UserRateThrottle]

    def post(self, request, *args, **kwargs):
        username = request.data.get('username', '').strip().lower()
        password = request.data.get('password', '')
        if not username or not password:
            return Response({"error": "Username and password are required"}, status=status.HTTP_400_BAD_REQUEST)
        user = authenticate(username=username, password=password)
        if user is not None:
            token, created = Token.objects.get_or_create(user=user)
            return Response({"token": token.key, "message": "Login successful", "user": {"id": user.id, "username": user.username, "email": user.email}})
        return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)


class ArtistLoginView(APIView):
    def post(self, request, *args, **kwargs):
        username = request.data.get('username')
        password = request.data.get('password')
        if not username or not password:
            return Response({"error": "Username and password are required"}, status=status.HTTP_400_BAD_REQUEST)
        user = authenticate(username=username, password=password)
        if user is not None:
            return Response({"message": "Login successful"})
        return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)


class ArtworkListAPIView(ListAPIView):
    queryset = Artwork.objects.all()
    serializer_class = ArtworkSerializer


@api_view(['GET'])
def artist_profile(request, artist_id):
    try:
        artist = Artist.objects.get(id=artist_id)
        artist_data = ArtistSerializer(artist)
        return Response(artist_data.data, status=status.HTTP_200_OK)
    except Artist.DoesNotExist:
        return Response({"error": "Artist not found"}, status=status.HTTP_404_NOT_FOUND)


@api_view(['POST'])
def create_post(request):
    if 'title' not in request.data or 'content' not in request.data:
        return Response({"error": "Title and content are required"}, status=status.HTTP_400_BAD_REQUEST)
    title = request.data['title']
    content = request.data['content']
    author = request.user
    post = Post.objects.create(title=title, content=content, user=author)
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


@api_view(['POST'])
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
    else:
        post.flowers.add(request.user)
        return Response({"message": "Flower added to post"}, status=status.HTTP_200_OK)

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
            return Response({'detail': 'Metamask transaction or contract address missing.'}, status=status.HTTP_400_BAD_REQUEST)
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
        return Response({'usd_price': price, 'eth_price': eth_price, 'eth_amount': eth_amount}, status=status.HTTP_200_OK)
    except requests.exceptions.RequestException as e:
        return Response({'detail': f'Error: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CustomPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100

@api_view(['GET'])
def search(request):
    query = request.GET.get('q', '')
    if not query:
        return Response({'detail': 'Search query parameter is required.'}, status=status.HTTP_400_BAD_REQUEST)
    search_query = Q(title__icontains=query)
    artworks = Artwork.objects.filter(search_query)
    users = CustomUser.objects.filter(username__icontains=query)
    paginator = CustomPagination()
    artwork_page = paginator.paginate_queryset(artworks, request)
    user_page = paginator.paginate_queryset(users, request)
    result = {
        'artworks': [{'id': a.id, 'title': a.title} for a in artwork_page],
        'users': [{'id': u.id, 'username': u.username} for u in user_page]
    }
    return paginator.get_paginated_response(result)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def artist_dashboard(request):
    try:
        artworks = Artwork.objects.filter(artist=request.user)
        data = {
            'total_artworks': artworks.count(),
            'artworks': [{'id': a.id, 'title': a.title} for a in artworks]
        }
        return Response(data, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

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
        from datetime import timedelta
        plan = ExhibitionPlan.objects.get(id=plan_id)
        end_date = timezone.now() + timedelta(days=plan.duration_days)
        UserSubscription.objects.create(user=request.user, plan=plan, end_date=end_date, is_active=True)
        return Response({'detail': 'Successfully subscribed.'}, status=status.HTTP_201_CREATED)
    except ExhibitionPlan.DoesNotExist:
        return Response({'detail': 'Exhibition plan not found.'}, status=status.HTTP_404_NOT_FOUND)



@api_view(['GET'])
def home(request):
    return Response({"message": "Welcome to Controlled Motives Home", "status": "success"})

@api_view(['GET'])
def about_page(request):
    return Response({"platform": "Controlled Motives"}, status=status.HTTP_200_OK)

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


import requests
from django.http import HttpResponse
from rest_framework.permissions import AllowAny

from .task import load_catalogue, start_ingestion_thread, _JOB, _JOB_LOCK


class CatalogueView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, artwork_id=None):
        if artwork_id:
            items = load_catalogue()
            match = next((i for i in items if i.get("id") == artwork_id), None)
            if not match:
                return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)
            category = match.get("category")
            same  = [i for i in items if i.get("id") != artwork_id and i.get("category") == category]
            other = [i for i in items if i.get("id") != artwork_id and i.get("category") != category]
            recs  = (same + other)[:20]
            return Response({**match, "recommendations": recs})

        page     = int(request.GET.get("page", 1))
        per_page = min(int(request.GET.get("per_page", 24)), 100)
        category = request.GET.get("category", "All")
        q        = request.GET.get("q", "").strip().lower()
        items = load_catalogue()

        if q:
            items = [i for i in items if q in (i.get("title") or "").lower() or q in (i.get("artist") or "").lower()]
        elif category != "All":
            cat_lower = category.lower()
            items = [i for i in items if cat_lower in (i.get("category") or "").lower()]

        total       = len(items)
        total_pages = max(1, -(-total // per_page))
        start       = (page - 1) * per_page
        paged       = items[start : start + per_page]
        return Response({"total": total, "page": page, "per_page": per_page, "total_pages": total_pages, "items": paged})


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
        done  = _JOB.get("done") or 0
        pct   = round(done / total * 100, 1) if total else 0
        return Response({**_JOB, "pct": pct})


from .models import Follow
from django.contrib.auth import get_user_model

User = get_user_model()


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def suggested_users(request):
    already_following = Follow.objects.filter(follower=request.user).values_list('following_id', flat=True)
    suggestions = User.objects.exclude(id__in=already_following).exclude(id=request.user.id).order_by('?')[:5]
    data = [{'id': u.id, 'username': u.username, 'profile_image_url': getattr(u, 'profile_image_url', None)} for u in suggestions]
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


import random
from random import choices

@api_view(['GET'])
@permission_classes([AllowAny])
def pexels_videos(request):
    api_key = getattr(settings, 'PEXELS_API_KEY', None)
    if not api_key:
        return Response({'error': 'Pexels API key not configured'}, status=500)

    user = request.user if request.user.is_authenticated else None
    art_variants = ["digital art", "abstract art", "painting", "aesthetic", "creative visuals", "design", "colorful art"]
    default_queries = ["nature", "fitness", "food", "travel"]
    query_pool = ["art"] + art_variants + default_queries
    weights = [5] + [3]*len(art_variants) + [1]*len(default_queries)
    query = choices(query_pool, weights=weights, k=1)[0]

    per_page = int(request.GET.get('per_page', 10))
    page     = int(request.GET.get('page', 1))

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


from .notifications import notify_flower, notify_follow


@api_view(['POST'])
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


from rest_framework.decorators import action

class NotificationViewSet(viewsets.ModelViewSet):
    serializer_class   = NotificationSerializer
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


from .models import CustomUser, Artist, Artwork, Follow

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_profile_by_username(request, username):
    try:
        user = CustomUser.objects.get(username=username)
    except CustomUser.DoesNotExist:
        return Response({'detail': 'Not found.'}, status=404)

    artist = Artist.objects.filter(user=user).first()
    is_following = Follow.objects.filter(follower=request.user, following=user).exists()

    profile_picture_url = None
    if artist and artist.profile_picture:
        profile_picture_url = request.build_absolute_uri(artist.profile_picture.url)

    return Response({
        'user': {'id': user.id, 'username': user.username, 'date_joined': user.date_joined},
        'artist': {
            'bio':             artist.bio if artist else None,
            'profile_picture': profile_picture_url,
            'category':        artist.category if artist else None,
            'medium':          artist.medium if artist else None,
            'location':        None,
        },
        'is_following':    is_following,
        'followers_count': Follow.objects.filter(following=user).count(),
        'following_count': Follow.objects.filter(follower=user).count(),
    })


# ✅ Returns Artwork objects for a user (kept for backwards compat)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_artworks_by_username(request, username):
    try:
        user = CustomUser.objects.get(username=username)
    except CustomUser.DoesNotExist:
        return Response({'detail': 'Not found.'}, status=404)
    artworks = Artwork.objects.filter(artist=user)
    return Response(ArtworkSerializer(artworks, many=True, context={'request': request}).data)


# ✅ NEW — Returns Post objects for a user (used by Profile & ViewProfile)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_posts_by_username(request, username):
    try:
        user = CustomUser.objects.get(username=username)
    except CustomUser.DoesNotExist:
        return Response({'detail': 'Not found.'}, status=404)

    posts = Post.objects.filter(
        user=user, is_active=True
    ).order_by('-created_at').select_related('user').prefetch_related('post_images', 'likes')

    return Response(PostSerializer(posts, many=True, context={'request': request}).data)


from .models import SavedArtwork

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