"""
throttles.py — rate limiting for auth endpoints.

Rates live in settings.py's DEFAULT_THROTTLE_RATES, matching the pattern
already used there for "otp" and "withdrawal" — one place to tune limits
instead of hardcoding them per class here. See the settings.py patch for
the four new scope entries these classes need: login_ip, login_identity,
signup_ip, google_auth_ip.

CACHES note: settings.py currently has CACHES pointed at LocMemCache,
which is per-process — with N gunicorn workers a configured rate becomes
effectively N times looser, since each worker counts independently.
REDIS_URL is already defined in settings.py but unused by CACHES (only
Q_CLUSTER references Redis-adjacent config, via the ORM broker, not
actual Redis). See the settings.py patch to point CACHES at it — without
that, these throttles will undercount and the real limit will be higher
than configured.

DESIGN NOTE — rate limiting, not account lockout:
These throttle by IP and by attempted identity (username/email), using a
sliding window. This deliberately does NOT lock an account after N
failed attempts — that would let an attacker lock a victim out of their
own account just by failing their password a few times. Slowing the
attempt rate down protects against brute force without creating that
new denial-of-service vector.
"""

from rest_framework.throttling import SimpleRateThrottle, AnonRateThrottle


class LoginIPThrottle(AnonRateThrottle):
    """Caps login attempts per source IP, regardless of which username is
    being tried. Stops one source spraying credentials across many
    accounts (credential stuffing)."""
    scope = 'login_ip'


class LoginIdentityThrottle(SimpleRateThrottle):
    """Caps login attempts per attempted username, regardless of source
    IP. Stops a distributed brute force against one specific account
    (many IPs, one target)."""
    scope = 'login_identity'

    def get_cache_key(self, request, view):
        identity = (request.data.get('username') or '').strip().lower()
        if not identity:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': identity}


class SignupIPThrottle(AnonRateThrottle):
    """Caps new-account creation per IP. Deliberately tighter than login
    — legitimate signups are rare relative to legitimate logins, so this
    rate can afford to be strict."""
    scope = 'signup_ip'


class GoogleAuthIPThrottle(AnonRateThrottle):
    """Caps calls to google_auth per IP. This endpoint calls out to
    Google's own token endpoint on every request that includes a `code`
    — beyond protecting this server, this also protects the app's
    Google OAuth client from getting rate-limited or flagged by Google
    for excessive token-exchange traffic."""
    scope = 'google_auth_ip'

class PasswordResetThrottle(AnonRateThrottle):
    scope = "password_reset"