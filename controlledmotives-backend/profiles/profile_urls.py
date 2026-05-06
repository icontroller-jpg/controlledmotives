from django.urls import path
from .profile_views import (
    ProfileMeView,
    ProfileUpdateView,
    ChangeEmailView,
    ChangePasswordView,
    saved_artworks,
    toggle_save_artwork,
)

urlpatterns = [
    path('profile/me/',              ProfileMeView.as_view()),
    path('profile/update/',          ProfileUpdateView.as_view()),
    path('profile/change-email/',    ChangeEmailView.as_view()),
    path('profile/change-password/', ChangePasswordView.as_view()),
    path('api/saved-artworks/', saved_artworks),
    path('api/artworks/<str:artwork_id>/save/', toggle_save_artwork),
]