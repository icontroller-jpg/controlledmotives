import os
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),

    path('api/', include('profiles.profile_urls')),

    path('api/v1/', include('openbank.urls')),
    # ── AUTH / USERS / PROFILES (ALL CORE API HERE) ───────
    path('api/', include('profiles.urls')),
    path('api/verify/', include('artwork_intelligence.verify_urls')),
    # ── STORIES ────────────────────────────────────────────
    path('api/stories/', include('stories.urls')),

    # ── WALLET ────────────────────────────────────────────
    path('api/wallet/', include('wallet.urls')),


]

# Serve media in development or on Render
if settings.DEBUG or os.environ.get('RENDER'):
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
