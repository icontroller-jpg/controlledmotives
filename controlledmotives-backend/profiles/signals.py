from django.contrib.auth.signals import user_logged_in
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from .models import Artwork, Post, Profile, Artist
from .utils import send_login_email

User = get_user_model()

# --- Redis cache invalidation -------------------------------------------
from django.db.models.signals import post_save, post_delete, m2m_changed
from django.dispatch import receiver

from .models import Artwork, Post, Artist, CustomUser, Follow
from .cache_utils import invalidate_namespace


@receiver([post_save, post_delete], sender=Artwork)
def _invalidate_artwork_caches(sender, instance, **kwargs):
    invalidate_namespace("artwork_list")
    invalidate_namespace("artwork_detail")
    invalidate_namespace("homepage")   # catalogue feed includes artworks
    invalidate_namespace("search")     # artwork titles are searchable


@receiver([post_save, post_delete], sender=Post)
def _invalidate_post_caches(sender, instance, **kwargs):
    invalidate_namespace("post_list")
    invalidate_namespace("homepage")


@receiver([post_save, post_delete], sender=Artist)
def _invalidate_artist_caches(sender, instance, **kwargs):
    invalidate_namespace("artist_profile")
    invalidate_namespace("user_profile")
    invalidate_namespace("search")


@receiver([post_save], sender=CustomUser)
def _invalidate_user_profile_cache(sender, instance, **kwargs):
    invalidate_namespace("user_profile")
    invalidate_namespace("search")


@receiver([post_save, post_delete], sender=Follow)
def _invalidate_follow_counts(sender, instance, **kwargs):
    # follower/following counts live inside the cached user_profile payload
    invalidate_namespace("user_profile")
    
# ── Wallet helper (safe to call multiple times) ────────────────────────────

def _ensure_wallet(user):
    """
    Creates a BlockchainWallet + WalletBalance for `user` if missing,
    then syncs the address into CustomUser.wallet_address.
    Never raises — wallet errors must not break login or signup.
    """
    try:
        from wallet.models import BlockchainWallet, WalletBalance
        from wallet.views import _create_wallet_for_user

        wallet = BlockchainWallet.objects.filter(user=user).first()
        if not wallet:
            wallet = _create_wallet_for_user(user)

        WalletBalance.objects.get_or_create(user=user)

        if hasattr(user, "wallet_address") and user.wallet_address != wallet.address:
            User.objects.filter(pk=user.pk).update(wallet_address=wallet.address)
            user.wallet_address = wallet.address

    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Wallet sync failed for {user.username}: {e}")


# ── 1. Task for Trending Artworks ─────────────────────────────────────────

def update_trending_artworks():
    artworks = Artwork.objects.all()
    for artwork in artworks:
        artwork.is_trending = artwork.flowers > 50
        artwork.save()


# ── 2. Notify on New Artwork ──────────────────────────────────────────────

@receiver(post_save, sender=Artwork)
def notify_new_artwork(sender, instance, created, **kwargs):
    if created:
        print(f"New artwork added: {instance.title}")


# ── 3. Send Email on User Login ───────────────────────────────────────────


# ── 4. Update Post Count (Profile) ───────────────────────────────────────

@receiver(post_save, sender=Post)
@receiver(post_delete, sender=Post)
def update_post_count(sender, instance, **kwargs):
    try:
        profile = instance.user.profile
        profile.update_post_count()
    except Profile.DoesNotExist:
        pass


# ── 5. Create User Profile + Wallet on signup ─────────────────────────────

@receiver(post_save, sender=User)
def create_or_save_user_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.get_or_create(user=instance)
        _ensure_wallet(instance)
    else:
        profile, _ = Profile.objects.get_or_create(user=instance)
        profile.save()
        if hasattr(instance, "wallet_address") and not instance.wallet_address:
            _ensure_wallet(instance)


# ── 6. Create Artist Profile ──────────────────────────────────────────────

@receiver(post_save, sender=User)
def create_artist_profile(sender, instance, created, **kwargs):
    if created:
        Artist.objects.get_or_create(user=instance)


"""
profiles/signals_provenance.py

Single hook point: whenever an Artwork row is first created -- whether
via ArtworkViewSet.create(), or via PostViewSet.partial_update()'s
is_listed promotion path in views.py -- kick off the provenance
pipeline. This is intentionally the ONLY place that starts the
pipeline, so there's one code path to reason about instead of one per
Artwork-creation call site (spec item 18: "smallest clean
architectural change").

INTEGRATION: import this module once, near app startup, e.g. by adding
to the existing signals.py (which already defines _ensure_wallet):

    from . import signals_provenance  # noqa

or, if the project has an AppConfig.ready() hook, import it there
instead. Either is fine -- what matters is that it's imported exactly
once before any Artwork is created.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Artwork
from .services.pipeline import run_provenance_pipeline_async
from .services.provenance_service import ProvenanceService


@receiver(post_save, sender=Artwork)
def ensure_provenance_pipeline(sender, instance, created, **kwargs):
    if not created:
        return
    if not instance.image:
        return  # nothing to process yet -- e.g. a fixture/test artwork with no file

    service = ProvenanceService(instance)
    service.get_or_create_record()
    service.log_event(ProvenanceEvent.EVENT_UPLOADED, actor_label='system')
    run_provenance_pipeline_async(instance.id)



