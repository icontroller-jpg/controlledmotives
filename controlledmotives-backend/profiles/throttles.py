
"""
throttles.py — rate limiting for auth endpoints.

Rates live in settings.py's DEFAULT_THROTTLE_RATES, matching the pattern
already used there for "otp" and "withdrawal".

Scopes used:
    login_ip
    login_identity
    signup_ip
    google_auth_ip
    password_reset

CACHE CONFIGURATION:
    Local development (DEBUG=True):
        Uses Django LocMemCache. No local Redis installation required.

    Production (DEBUG=False):
        Uses Redis through django-redis. This provides shared rate-limit
        storage across Gunicorn workers and application instances.

DESIGN NOTE — rate limiting, not account lockout:

These throttles limit requests by IP and attempted username.

They deliberately do NOT lock an account after N failed password attempts.
Account lockout would let an attacker lock a victim out simply by repeatedly
submitting incorrect passwords.

Slowing the attempt rate protects against brute force without creating
that additional denial-of-service vulnerability.
"""

from rest_framework.throttling import SimpleRateThrottle, AnonRateThrottle


class LoginIPThrottle(AnonRateThrottle):
    """
    Caps login attempts per source IP, regardless of which username is
    being tried. Helps prevent credential stuffing.
    """
    scope = 'login_ip'


class LoginIdentityThrottle(SimpleRateThrottle):
    """
    Caps login attempts per attempted username, regardless of source IP.
    Helps prevent distributed brute-force attacks against one account.
    """

    scope = 'login_identity'

    def get_cache_key(self, request, view):
        identity = (request.data.get('username') or '').strip().lower()

        if not identity:
            return None

        return self.cache_format % {
            'scope': self.scope,
            'ident': identity,
        }


class SignupIPThrottle(AnonRateThrottle):
    """
    Caps new-account creation per IP.
    Uses a stricter rate because legitimate signups are less frequent
    than legitimate logins.
    """
    scope = 'signup_ip'


class GoogleAuthIPThrottle(AnonRateThrottle):
    """
    Caps Google authentication calls per IP.

    Helps protect the backend and Google OAuth integration from excessive
    token-exchange requests.
    """
    scope = 'google_auth_ip'


class PasswordResetThrottle(AnonRateThrottle):
    """
    Limits password-reset requests per source IP.
    """
    scope = 'password_reset'
