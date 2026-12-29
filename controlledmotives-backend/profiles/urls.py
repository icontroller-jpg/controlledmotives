from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter
from django.contrib.auth import views as auth_views
from .views import SafeTokenRefreshView
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse, JsonResponse
import requests as req
from .views import ThrottledTokenObtainPairView
from . import views, studio_film
from .views import (
    AllArtistsAPIView,
    RegisterArtistView,
    ArtworkViewSet,
    set_account_type,
    create_razorpay_order,
    verify_razorpay_payment,
    razorpay_webhook,
    FineArtViewSet,
    ArtistViewSet,
    ThriftStoreItemViewSet,
    PaintingViewSet,
    DrawingViewSet,
    NotificationViewSet,
    forgot_password,
    reset_password,
    detect_currency,
    SubscriptionPlanViewSet,
    EthereumTransactionViewSet,
    PostViewSet,
    AestheticMomentViewSet,
    CinematographyGalleryViewSet,
    ArtGalleryViewSet,
    ArtCategoryViewSet,
    ConceptualMixedMediaViewSet,
    VirtualInteractiveArtViewSet,
    ArtistLoginView,
    LoginView,
    ShareTrackView,

    PhotographyCinematicsViewSet,
    AbstractArtViewSet,
    FashionWearableArtViewSet,
    FineArtsViewSet,
    CatalogueView,
    IngestView,
    IngestStatusView,
    google_auth,
    update_wallet,
    me,
    cancel_plan,
    create_subscription,
    subscription_webhook,
    ReferralVisitView,
    pexels_videos,
    my_plan,
    user_profile_by_username,
    user_artworks_by_username,
    user_posts_by_username,
    saved_artworks,
    search_users,
    toggle_save_artwork,
    google_callback,
    register,
    gallery_artists,
    gallery_invite,
    gallery_invites_pending,
    gallery_invite_respond,
    gallery_invite_accept,
    gallery_invite_decline,
    CatalogueForYouView,
    catalogue_events,
    InvitationRequestViewSet,
)
from dj_rest_auth.registration.views import RegisterView


# ── Proxies ────────────────────────────────────────────────────────────────

@csrf_exempt
def met_proxy(request):
    object_id = request.GET.get('id')
    if not object_id:
        return HttpResponse(status=400)
    url = f'https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}'
    try:
        r = req.get(url, timeout=15, headers={'User-Agent': 'Mozilla/5.0'})
        return HttpResponse(r.content, content_type='application/json')
    except Exception:
        return HttpResponse(status=504)


@csrf_exempt
def met_search_proxy(request):
    query = request.GET.urlencode()
    url = f'https://collectionapi.metmuseum.org/public/collection/v1/search?{query}'
    try:
        r = req.get(url, timeout=15, headers={'User-Agent': 'Mozilla/5.0'})
        return HttpResponse(r.content, content_type='application/json')
    except Exception:
        return HttpResponse(status=504)


@csrf_exempt
def image_proxy(request):
    url = request.GET.get('url')
    if not url:
        return HttpResponse(status=400)
    from urllib.parse import urlparse
    allowed = (
        'www.artic.edu',
        'images.metmuseum.org',
        's3.us-east-005.backblazeb2.com',
        'openaccess-cdn.clevelandart.org',
    )
    if urlparse(url).hostname not in allowed:
        return HttpResponse(status=403)
    try:
        r = req.get(url, timeout=15, headers={
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            'Referer': 'https://www.artic.edu/',
            'Origin': 'https://www.artic.edu',
            'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8',
        })
        content_type = r.headers.get('Content-Type', 'image/jpeg')
        if 'image' not in content_type:
            content_type = 'image/jpeg'
        response = HttpResponse(r.content, content_type=content_type)
        response['Access-Control-Allow-Origin'] = '*'
        response['Cross-Origin-Resource-Policy'] = 'cross-origin'
        return response
    except Exception:
        return HttpResponse(status=504)


def robots_txt(request):
    return HttpResponse("User-agent: *\nAllow: /\n", content_type="text/plain")


def root(request):
    return JsonResponse({"status": "ok"})


# ── Router ─────────────────────────────────────────────────────────────────
app_name = 'profiles'

router = DefaultRouter()
router.register(r'artworks',           ArtworkViewSet,               basename='artwork')
router.register(r'fine-arts',          FineArtViewSet,               basename='fine-art')
router.register(r'artists',            ArtistViewSet,                basename='artist')
router.register(r'thrift-items',       ThriftStoreItemViewSet,       basename='thrift-item')
router.register(r'paintings',          PaintingViewSet,              basename='painting')
router.register(r'drawings',           DrawingViewSet,               basename='drawing')
router.register(r'notifications',      NotificationViewSet,          basename='notification')
router.register(r'subscription-plans', SubscriptionPlanViewSet,      basename='subscription-plan')
router.register(r'transactions',       EthereumTransactionViewSet,   basename='transaction')
router.register(r'posts',              PostViewSet,                  basename='post')
router.register(r'moments',            AestheticMomentViewSet,       basename='moment')
router.register(r'cinematography',     CinematographyGalleryViewSet, basename='cinematography')
router.register(r'art-galleries',      ArtGalleryViewSet,            basename='art-gallery')
router.register(r'categories',         ArtCategoryViewSet,           basename='category')
router.register(r'conceptual-media',   ConceptualMixedMediaViewSet,  basename='conceptual-media')
router.register(r'virtual-art',        VirtualInteractiveArtViewSet, basename='virtual-art')
router.register(r'photography',        PhotographyCinematicsViewSet, basename='photography')
router.register(r'abstract-art',       AbstractArtViewSet,           basename='abstract-art')
router.register(r'conceptual-mixed',   ConceptualMixedMediaViewSet,  basename='conceptual-mixed')
router.register(r'fashion-art',        FashionWearableArtViewSet,    basename='fashion-art')
router.register(r'fine-arts-type',     FineArtsViewSet,              basename='fine-arts')
router.register(r'invitations',        InvitationRequestViewSet,     basename='invitation')


# ── URL patterns ───────────────────────────────────────────────────────────
urlpatterns = [

    path('', root, name='root'),
    path('robots.txt', robots_txt, name='robots_txt'),

    # ── Admin ─────────────────────────────────────────────────────────────
    path('admin/', admin.site.urls),
    path('auth/callback', google_callback),

    # ── Auth ──────────────────────────────────────────────────────────────
    path('api/auth/google/',        google_auth,                   name='google-auth'),
    path('api/google_auth/',        google_auth,                   name='google_auth'),
    path('api/google-signup/',      views.google_signup,           name='google-signup'),
    path('api/token/',              ThrottledTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/',      SafeTokenRefreshView.as_view(), name='token_refresh'),
    path('login/',                  LoginView.as_view(),           name='login'),
    path('api/artist-login/',       ArtistLoginView.as_view(),     name='artist_login'),
    path('api/gallery-artists/<int:gallery_id>/', views.gallery_artists, name='gallery_artists'),
    path('api/gallery-invites/', views.gallery_invite, name='gallery_invite'),
    path('api/gallery-invites/pending/', views.gallery_invites_pending, name='gallery_invites_pending'),
    path('api/auth/forgot-password/', views.forgot_password, name='forgot_password'),
    path('api/auth/reset-password/',  views.reset_password,  name='reset_password'),
    path('api/gallery-invites/<int:invite_id>/accept/',
         views.gallery_invite_accept,  name='gallery_invite_accept'),
    path('api/gallery-invites/<int:invite_id>/decline/',
         views.gallery_invite_decline, name='gallery_invite_decline'),

    path('api/logout/',             auth_views.LogoutView.as_view(next_page='/'), name='logout'),
    path('api/signup/',             RegisterArtistView.as_view(),  name='register-artist'),
    path('auth/registration/',      RegisterView.as_view(),        name='rest_register'),
    path('api/auth/',               include('dj_rest_auth.urls')),
    path('accounts/',               include('allauth.urls')),

    # ── Settings ─────────────────────────────────────────────────────────
    path('api/settings/music-preference/', views.music_preference, name='music_preference'),
    path('api/settings/music-preference/record/', views.record_music_selection,
         name='record_music_selection'),
    path('api/settings/',                       views.user_settings,       name='user_settings'),
    path('api/auth/change-password/',           views.change_password,     name='change_password'),
    path('api/auth/sessions/revoke-all/',       views.revoke_all_sessions, name='revoke_all_sessions'),
    path('api/settings/deactivate/',            views.deactivate_account,  name='deactivate_account'),
    path('api/settings/delete-account/',        views.delete_account,      name='delete_account'),

    # ── User search — MUST be before the username wildcard re_paths ────────
    path('api/users/search/', search_users, name='search_users'),
    path('auth/register',     views.register, name='register'),

    # ── User / Profile ─────────────────────────────────────────────────────
    path('api/me/',                             me,                           name='me'),
    path('api/set-account-type/',               views.set_account_type,       name='set_account_type'),
    path('api/my-profile/',                     views.my_profile,             name='my_profile'),
    path('api/artist-profile/<int:artist_id>/', views.artist_profile,         name='artist_profile'),
    path('api/artist-dashboard/',               views.artist_dashboard,       name='artist_dashboard'),
    path('api/artists/',                        AllArtistsAPIView.as_view(),  name='api-all-artists'),
    path('api/suggested-users/',                views.suggested_users,        name='suggested_users'),
    path('api/follow/<int:user_id>/',           views.toggle_follow,          name='toggle_follow'),

    # ── Username wildcards — AFTER the specific /users/search/ path ────────
    re_path(r'^api/users/(?P<username>[\w.@+-]+)/$',
            views.user_profile_by_username,  name='user_profile_by_username'),
    re_path(r'^api/users/(?P<username>[\w.@+-]+)/posts/$',
            views.user_posts_by_username,    name='user_posts_by_username'),
    re_path(r'^api/users/(?P<username>[\w.@+-]+)/artworks/$',
            views.user_artworks_by_username, name='user_artworks_by_username'),

    # ── Collector ──────────────────────────────────────────────────────────
    re_path(r'^api/collector/(?P<username>[\w.@+-]+)/$',
            views.collector_profile, name='collector_profile'),

    # ── Saved artworks ─────────────────────────────────────────────────────
    path('api/saved-artworks/',                 saved_artworks,       name='saved-artworks'),
    path('api/artworks/<str:artwork_id>/save/', toggle_save_artwork,  name='toggle-save-artwork'),

    # ── Profile edit ───────────────────────────────────────────────────────
    path('api/', include('profiles.profile_urls')),
    path('api/update-wallet/',                  views.update_wallet,  name='update_wallet'),

    # ── Posts ──────────────────────────────────────────────────────────────
    path('api/create-post/',               views.create_post,  name='create_post'),
    path('api/delete-post/<int:post_id>/', views.delete_post,  name='delete_post'),
    path('api/flower-post/<int:post_id>/', views.flower_post,  name='flower_post'),

    # ── Artworks ───────────────────────────────────────────────────────────
    path('api/artworks/<int:artwork_id>/toggle_flower/', views.toggle_flower, name='toggle_flower'),

    # ── Payments / Subscriptions ───────────────────────────────────────────
    path('api/subscribe/',        views.create_subscription,  name='create_subscription'),
    path('api/cancel-plan/',      views.cancel_plan,          name='cancel_plan'),
    path('api/webhooks/stripe/',  views.subscription_webhook, name='stripe_webhook'),
    path('api/my-plan/',          views.my_plan,              name='my_plan'),
    path('api/razorpay/order/',   views.create_razorpay_order),
    path('api/razorpay/verify/',  views.verify_razorpay_payment),
    path('api/razorpay/webhook/', views.razorpay_webhook),
    path('deposits/create',       views.create_deposit, name='create_deposit'),
    path('deposits/<str:reference>/status', views.deposit_status, name='deposit_status'),
    path('deposits/paynow/webhook', views.paynow_result_webhook, name='paynow_webhook'),
    path('wallet/balance',        views.my_balance, name='my_balance'),

    # ── Wallet / Ethereum ──────────────────────────────────────────────────
    path('api/create-ethereum-wallet/',  views.create_ethereum_wallet, name='create_ethereum_wallet'),
    path('api/save-wallet/',             views.save_wallet,            name='save_wallet'),
    path('api/send-eth/',                views.send_eth_view,          name='send_eth'),

    # ── Catalogue / Ingest ─────────────────────────────────────────────────
    path('api/catalogue/for-you/',          CatalogueForYouView.as_view(),   name='catalogue-for-you'),   # new
    path('api/catalogue/events/',           catalogue_events,                name='catalogue-events'),    # new
    path('api/catalogue/',                  CatalogueView.as_view(),    name='catalogue'),
    path('api/catalogue/<str:artwork_id>/', CatalogueView.as_view(),    name='catalogue-detail'),
    path('api/ingest/',                     IngestView.as_view(),       name='ingest'),
    path('api/ingest/status/',              IngestStatusView.as_view(), name='ingest_status'),

    # ── Proxies ────────────────────────────────────────────────────────────
    path('api/met/objects/',  met_proxy,        name='met_object'),
    path('api/met/search/',   met_search_proxy, name='met_search'),
    path('api/image-proxy/',  image_proxy,      name='image_proxy'),
    path('api/behance/',      views.get_behance_artworks),

    # ── Misc ───────────────────────────────────────────────────────────────
    path('api/pexels/videos/',   pexels_videos,         name='pexels_videos'),
    path('api/home/',            views.home,            name='api_home'),
    path('api/about/',           views.about_page,      name='about'),
    path('api/search/',          views.search,          name='search'),
    path('api/submit-feedback/', views.submit_feedback, name='submit_feedback'),
    path('api/currency/detect/', views.detect_currency, name='detect_currency'),

    # ── Stories ────────────────────────────────────────────────────────────
    path('api/stories/', include('stories.urls')),

    # ── Profile URLs ───────────────────────────────────────────────────────
    path('', include('profiles.profile_urls')),

    # ── Wallet ─────────────────────────────────────────────────────────────
    path('api/wallet/', include('wallet.urls')),

    path("share/track/", ShareTrackView.as_view(), name="share-track"),
    path("share/visit/", ReferralVisitView.as_view(), name="share-visit"),

    # ── Private advisor desk (own auth; see desk/) ─────────────────────────
    path('api/desk/', include('desk.urls')),

    # ── Open banking API (escrow, finance, tax estimate) ────────────────────
    path('api/v1/', include('openbank.urls')),
    path('api/studio-film/', studio_film.StudioFilm.as_view()),
    path('api/studio-film/<str:username>/', studio_film.StudioFilmRead.as_view()),

    # ── Router ─────────────────────────────────────────────────────────────
    path('api/', include(router.urls)),

] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# NOTE: the old production-only catch-all that rendered index.html was
# removed on purpose. The React frontend is hosted separately, so this API
# server has no index.html; unknown URLs now return a normal 404 instead of
# a 500 (TemplateDoesNotExist).