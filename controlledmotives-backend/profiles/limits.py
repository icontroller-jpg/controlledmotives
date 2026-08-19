from django.utils import timezone

PLAN_LIMITS = {
    'free':    {'first_month': 3, 'renewal': 1},
    'starter': {'monthly': 20},
    'pro':     None,
}

def get_monthly_post_count(user):
    from .models import Post
    now = timezone.now()
    return Post.objects.filter(
        user=user,
        created_at__year=now.year,
        created_at__month=now.month,
    ).count()

def get_first_month_post_count(user):
    """Posts made in the same month the user joined"""
    from .models import Post
    joined = user.date_joined
    return Post.objects.filter(
        user=user,
        created_at__year=joined.year,
        created_at__month=joined.month,
    ).count()

def is_first_month(user):
    """True if we're still in the user's signup month"""
    now    = timezone.now()
    joined = user.date_joined
    return now.year == joined.year and now.month == joined.month


def check_plan_expired(user):
    from .models import CustomUser
    # Always fetch fresh from DB, never trust cached user object
    try:
        fresh = CustomUser.objects.get(pk=user.pk)
    except CustomUser.DoesNotExist:
        return 'free'

    plan = getattr(fresh, 'plan', 'free')
    if plan == 'free':
        return 'free'
    expires = getattr(fresh, 'plan_expires_at', None)
    if expires and expires < timezone.now():
        # Auto-downgrade in DB too
        fresh.plan = 'free'
        fresh.plan_expires_at = None
        fresh.save()
        return 'free'
    return plan


def can_post(user):
    """
    Returns (allowed: bool, reason: str, limit: int, current: int)

    Free plan logic:
      - Month 1 (signup month) → 3 posts
      - Every month after      → 1 post per month
    """
    plan = check_plan_expired(user)

    # Pro — unlimited
    if plan == 'pro':
        return True, 'ok', None, None

    # Starter — 20 per month
    if plan == 'starter':
        count = get_monthly_post_count(user)
        limit = PLAN_LIMITS['starter']['monthly']
        return count < limit, 'monthly_limit', limit, count

    # Free — first month 3, renewal 1/month
    if is_first_month(user):
        limit   = PLAN_LIMITS['free']['first_month']   # 3
        count   = get_first_month_post_count(user)
        allowed = count < limit
        return allowed, 'free_limit', limit, count
    else:
        limit   = PLAN_LIMITS['free']['renewal']       # 1
        count   = get_monthly_post_count(user)
        allowed = count < limit
        return allowed, 'free_renewal_limit', limit, count