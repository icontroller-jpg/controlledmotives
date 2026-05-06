from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from django.contrib.auth import views as auth_views
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse, JsonResponse
import requests as req
from django.urls import re_path
from django.views.generic import TemplateView

from . import views
from .views import (
    AllArtistsAPIView,
    RegisterArtistView,
    ArtworkViewSet,
    FineArtViewSet,
    ArtistViewSet,
    ThriftStoreItemViewSet,
    PaintingViewSet,
    DrawingViewSet,
    NotificationViewSet,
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
    PhotographyCinematicsViewSet,
    AbstractArtViewSet,
    FashionWearableArtViewSet,
    FineArtsViewSet,
    CatalogueView,
    IngestView,
    IngestStatusView,
    google_auth,
    me,
    pexels_videos,
    user_profile_by_username,
    user_artworks_by_username,
    user_posts_by_username,       # ✅ new import
    saved_artworks,
    toggle_save_artwork,
    google_callback,
)
from dj_rest_auth.registration.views import RegisterView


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


urlpatterns = [

    # ── Admin ─────────────────────────────────────────────────────────────────
    path('admin/', admin.site.urls),
    path("auth/callback", google_callback),

    # ── Auth ──────────────────────────────────────────────────────────────────
    path('api/auth/google/',        google_auth,                   name='google-auth'),
    path('api/google_auth/',        google_auth,                   name='google_auth'),
    path('api/google-signup/',      views.google_signup,           name='google-signup'),
    path('api/token/',              TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/',      TokenRefreshView.as_view(),    name='token_refresh'),
    path('login/',                  LoginView.as_view(),           name='login'),
    path('api/saved-artworks/',                  saved_artworks,       name='saved-artworks'),
    path('api/artworks/<str:artwork_id>/save/',  toggle_save_artwork,  name='toggle-save-artwork'),
    path('api/artist-login/',       ArtistLoginView.as_view(),     name='artist_login'),
    path('api/logout/',             auth_views.LogoutView.as_view(next_page='/'), name='logout'),
    path('api/signup/',             RegisterArtistView.as_view(),  name='register-artist'),
    path('auth/registration/',      RegisterView.as_view(),        name='rest_register'),
    path('api/auth/', include('dj_rest_auth.urls')),
    path('accounts/',               include('allauth.urls')),

    # ── User / Profile ────────────────────────────────────────────────────────
    path('api/me/',                              me,                           name='me'),
    path('api/my-profile/',                      views.my_profile,             name='my_profile'),
    path('api/artist-profile/<int:artist_id>/',  views.artist_profile,         name='artist_profile'),
    path('api/artist-dashboard/',                views.artist_dashboard,       name='artist_dashboard'),
    path('api/artists/',                         AllArtistsAPIView.as_view(),  name='api-all-artists'),
    path('api/suggested-users/',                 views.suggested_users,        name='suggested_users'),
    path('api/follow/<int:user_id>/',            views.toggle_follow,          name='toggle_follow'),

    # ✅ user_posts_by_username now correctly wired to /posts/ endpoint
    path('api/users/<str:username>/',            views.user_profile_by_username, name='user_profile_by_username'),
    path('api/users/<str:username>/posts/',      views.user_posts_by_username,   name='user_posts_by_username'),
    path('api/users/<str:username>/artworks/',   views.user_artworks_by_username, name='user_artworks_by_username'),

    # ── Profile edit ──────────────────────────────────────────────────────────
    path('api/', include('profiles.profile_urls')),

    # ── Posts ─────────────────────────────────────────────────────────────────
    path('api/create-post/',               views.create_post,  name='create_post'),
    path('api/delete-post/<int:post_id>/', views.delete_post,  name='delete_post'),
    path('api/flower-post/<int:post_id>/', views.flower_post,  name='flower_post'),

    # ── Artworks ──────────────────────────────────────────────────────────────
    path('api/artworks/<int:artwork_id>/toggle_flower/', views.toggle_flower, name='toggle_flower'),

    # ── Payments / Subscriptions ──────────────────────────────────────────────
    path('api/process-payment/<int:artwork_id>/<int:price>/', views.process_payment,         name='process_payment'),
    path('api/subscribe/<int:plan_id>/',                      views.subscribe,               name='subscribe'),
    path('api/checkout/subscription/<int:plan_id>/',          views.create_checkout_session, name='checkout_subscription'),
    path('api/subscribe/success/',                            views.subscribe_success,       name='subscribe_success'),
    path('api/cancel-subscription/',                          views.cancel_subscription,     name='cancel_subscription'),
    path('api/create-stripe-product/',                        views.create_stripe_product,   name='create_stripe_product'),
    path('webhook/stripe/',                                   views.stripe_webhook,          name='stripe_webhook'),

    # ── Wallet / Ethereum ─────────────────────────────────────────────────────
    path('api/wallet/',                  views.wallet_page,            name='wallet_page'),
    path('api/create-ethereum-wallet/',  views.create_ethereum_wallet, name='create_ethereum_wallet'),
    path('api/save-wallet/',             views.save_wallet,            name='save_wallet'),
    path('api/send-eth/',                views.send_eth_view,          name='send_eth'),

    # ── Catalogue / Ingest ────────────────────────────────────────────────────
    path('api/catalogue/',                  CatalogueView.as_view(),    name='catalogue'),
    path('api/catalogue/<str:artwork_id>/', CatalogueView.as_view(),    name='catalogue-detail'),
    path('api/ingest/',                     IngestView.as_view(),       name='ingest'),
    path('api/ingest/status/',              IngestStatusView.as_view(), name='ingest_status'),

    # ── Proxies ───────────────────────────────────────────────────────────────
    path('api/met/objects/',  met_proxy,         name='met_object'),
    path('api/met/search/',   met_search_proxy,  name='met_search'),
    path('api/image-proxy/',  image_proxy,       name='image_proxy'),
    path('api/behance/',      views.get_behance_artworks),

    # ── Misc ──────────────────────────────────────────────────────────────────
    path('api/pexels/videos/',    pexels_videos,         name='pexels_videos'),
    path('api/home/',             views.home,            name='api_home'),
    path('api/about/',            views.about_page,      name='about'),
    path('api/search/',           views.search,          name='search'),
    path('api/submit-feedback/',  views.submit_feedback, name='submit_feedback'),

    # ── Stories ───────────────────────────────────────────────────────────────
    path('api/stories/', include('stories.urls')),

    path('api/', include(router.urls)),
    re_path(r'^(?!api/|admin/|auth/|accounts/|webhook/|media/|static/).*$',
            TemplateView.as_view(template_name='index.html')),

] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)