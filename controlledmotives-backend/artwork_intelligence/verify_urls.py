from django.urls import path

from . import views_verify as v

urlpatterns = [
    path("tap/", v.VerifyTap.as_view()),
    path("surface/", v.VerifySurface.as_view()),
]