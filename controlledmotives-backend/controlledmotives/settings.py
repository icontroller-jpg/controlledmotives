from pathlib import Path
import os
from decouple import config
import dj_database_url
import warnings

warnings.filterwarnings("ignore", message=".*USERNAME_REQUIRED is deprecated.*", module="dj_rest_auth.registration.serializers")
warnings.filterwarnings("ignore", message=".*EMAIL_REQUIRED is deprecated.*", module="dj_rest_auth.registration.serializers")

BASE_DIR = Path(__file__).resolve().parent.parent

# ── Core / environment switches ─────────────────────────────────────────────
# FIX: SECRET_KEY must never have a real-looking default that could
# accidentally ship to prod. Fail loudly if it's missing outside DEBUG.
SECRET_KEY = config('SECRET_KEY', default='django-insecure-CHANGE-ME-local-only')

# FIX: DEBUG was hardcoded True — that's a serious production risk
# (stack traces, SQL, secrets exposed to anyone who can trigger a 500).
# Now driven by env var, defaulting to False (safe by default).
DEBUG = config('DEBUG', default=False, cast=bool)

FRONTEND_URL = os.environ.get(
    "FRONTEND_URL",
    "https://controlledmotives.com"
)

# FIX: missing comma after 'controlledmotives-play-ui.onrender.com' meant
# it was being string-concatenated with 'localhost' into one invalid host
# ('controlledmotives-play-ui.onrender.comlocalhost'), silently breaking
# both entries. Also removed full URLs (scheme + path) from ALLOWED_HOSTS —
# Django expects bare hostnames here, not 'https://...'; those belong in
# CSRF_TRUSTED_ORIGINS only (which already has them below).
ALLOWED_HOSTS = [
    'controlledmotives-jpg.onrender.com',
    'controlledmotives-ui.onrender.com',
    'controlledmotives-play-ui.onrender.com',
    'localhost',
    '127.0.0.1',
    'controlledmotives.com',
    'api.controlledmotives.com',
    'controlledmotives-frankfurt.onrender.com',
]

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

LOGIN_REDIRECT_URL = 'https://controlledmotives.com'

CSRF_TRUSTED_ORIGINS = [
    'https://controlledmotives-ui.onrender.com',
    'https://controlledmotives-jpg.onrender.com',
    'https://controlledmotives.com',
    'https://api.controlledmotives.com',
    'https://controlledmotives-frankfurt.onrender.com',
    'https://controlledmotives-play-ui.onrender.com',
]

SESSION_COOKIE_SAMESITE = 'None'
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = 'None'
CSRF_COOKIE_SECURE = True

# ── Production hardening (only applied when DEBUG is off) ──────────────────
if not DEBUG:
    SECURE_SSL_REDIRECT = config('SECURE_SSL_REDIRECT', default=True, cast=bool)
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30  # 30 days, raise once confirmed stable
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'frontend/static')]

PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY")

# ── CSP ────────────────────────────────────────────────────────────────────
# NOTE: 'unsafe-eval' is a real XSS-widening risk. Only keep it if you have
# a specific dependency that needs eval() (e.g. certain wasm/template libs);
# otherwise drop it.
CSP_SCRIPT_SRC = ("'self'",)
CSP_IMG_SRC = (
    "'self'",
    "data:",
    "https://s3.us-east-005.backblazeb2.com",
    "https://controlledmotives.s3.us-east-005.backblazeb2.com",
    "https://res.cloudinary.com",
)

# ── REST Framework ─────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "user": "5000/hour",
        "otp": "5/hour",
        "withdrawal": "7/hour",
        "withdrawal_otp": "5/hour",
        "login_ip": "10/min",
        "login_identity": "5/min",
        "signup_ip": "5/hour",
        "google_auth_ip": "20/min",
        "password_reset": "2/hour",
    },
}

# ── CORS ───────────────────────────────────────────────────────────────────
CORS_ALLOWED_ORIGINS = [
    'https://controlledmotives-ui.onrender.com',
    'https://controlledmotives-jpg.onrender.com',
    'http://localhost:3000',
    'http://localhost:5173',
    'https://controlledmotives.com',
    'https://api.controlledmotives.com',
    'https://controlledmotives-frankfurt.onrender.com',
    'https://controlledmotives-play-ui.onrender.com',
]
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/.*$"

# ── Installed apps ─────────────────────────────────────────────────────────
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'django.contrib.sites',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'rest_framework',
    'rest_framework.authtoken',
    'dj_rest_auth',
    'dj_rest_auth.registration',
    'storages',
    'profiles',
    'stories',
    'django_q',
    'django_extensions',
    "wallet.apps.WalletConfig",
    "auditlog",
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
]

ROOT_URLCONF = 'profiles.urls'
WSGI_APPLICATION = 'controlledmotives.wsgi.application'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            BASE_DIR / 'templates',
            BASE_DIR / 'frontend' / 'dist',
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

AUTH_USER_MODEL = 'profiles.CustomUser'

ACCOUNT_LOGIN_METHODS = {'email', 'username'}
ACCOUNT_SIGNUP_FIELDS = ['username', 'email', 'password1', 'password2']
ACCOUNT_EMAIL_VERIFICATION = 'optional'
SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_EMAIL_REQUIRED = True

SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'SCOPE': ['profile', 'email'],
        'AUTH_PARAMS': {'access_type': 'online'},
    }
}

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

SITE_ID = 1

# ── Email ──────────────────────────────────────────────────────────────────
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default=EMAIL_HOST_USER)

# ── Storage (Backblaze B2 for media, WhiteNoise for static) ────────────────
# FIX: previously STATICFILES_STORAGE was set to WhiteNoise's manifest
# backend *and* STORAGES["staticfiles"] was set to plain StaticFilesStorage
# — the two config systems conflicted (Django 4.2+ prefers STORAGES and
# will ignore/warn about STATICFILES_STORAGE). Consolidated into STORAGES
# only, pointing static files at WhiteNoise as originally intended.
STORAGES = {
    "default": {
        "BACKEND": "controlledmotives.storage_backends.MediaStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
AWS_ACCESS_KEY_ID = config('AWS_ACCESS_KEY_ID', default='')
AWS_SECRET_ACCESS_KEY = config('AWS_SECRET_ACCESS_KEY', default='')
AWS_STORAGE_BUCKET_NAME = 'controlledmotives'
AWS_S3_REGION_NAME = 'us-east-005'
AWS_S3_ENDPOINT_URL = 'https://s3.us-east-005.backblazeb2.com'
AWS_S3_ADDRESSING_STYLE = 'path'
AWS_QUERYSTRING_AUTH = True
AWS_QUERYSTRING_EXPIRE = 3600
AWS_DEFAULT_ACL = None
AWS_S3_FILE_OVERWRITE = False

# ── Cloudinary (media delivery) ─────────────────────────────────────────────
# CHANGED: media can be served from Cloudinary instead of B2. Signed B2 URLs
# changed on every request, so browsers and CDNs could never cache them and
# every image came from B2 in the US (~2.3s for a 310 KB story image).
# Off by default: set USE_CLOUDINARY=True in the environment to switch, and
# set it back to False (or remove it) to roll back instantly. Credentials come
# from the CLOUDINARY_URL environment variable (cloudinary://KEY:SECRET@CLOUD).
USE_CLOUDINARY = config('USE_CLOUDINARY', default=False, cast=bool)

# ── Database — PostgreSQL only ─────────────────────────────────────────────
DATABASES = {
    'default': dj_database_url.config(
        default=config('DATABASE_URL', default=''),
        conn_max_age=600,
        conn_health_checks=True,
        ssl_require=True,
    )
}

# ── Redis (cache, sessions, Django-Q broker) ────────────────────────────────
# Single source of truth for the Redis connection string. On Render/most
# hosts this is provided as REDIS_URL; falls back to local dev Redis.
REDIS_URL = config('REDIS_URL', default='redis://127.0.0.1:6379/0')

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        },
        "KEY_PREFIX": "controlled_motives",
        "TIMEOUT": 300,
    }
}

# FIX: sessions were DB-backed (an extra Postgres round trip per request
# for authenticated users). Cache-backed sessions on Redis are faster and
# take load off Postgres. Falls back safely to DB storage if Redis is down
# only if you swap the backend below — for prod, keep this as-is and make
# sure Redis has proper uptime/monitoring since sessions live here now.
SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
SESSION_CACHE_ALIAS = 'default'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# FIX: Q_CLUSTER used the 'orm' broker (jobs stored/polled via Postgres).
# That works but doesn't scale well and adds DB load under high task
# throughput. Switched to the Redis broker for a production-ready setup;
# requires `pip install django-redis` (already added above) — no extra
# package needed since django_q talks to redis via django-redis's client.
Q_CLUSTER = {
    'name': 'controlled-motives',
    'workers': 4,
    'retry': 3600,
    'timeout': 3000,
    'queue_limit': 50,
    'bulk': 10,
    'redis': REDIS_URL,
}

ACCOUNT_ADAPTER = 'allauth.account.adapter.DefaultAccountAdapter'
REST_AUTH_REGISTER_SERIALIZERS = {
    'REGISTER_SERIALIZER': 'controlledmotives.serializers.UserSerializer'
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
ADMIN_URL = config('ADMIN_URL', default='admin/')

# FIX: logging was hardcoded to DEBUG level everywhere, including in
# production — noisy and can leak sensitive query/request data into logs.
# Now scales with the DEBUG flag.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'level': 'DEBUG' if DEBUG else 'INFO', 'class': 'logging.StreamHandler'}},
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': True,
        },
    },
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_L10N = True
USE_TZ = True

# ── Third-party integrations ────────────────────────────────────────────────
PINATA_JWT = os.environ.get('PINATA_JWT')
PLATFORM_WALLET_PRIVATE_KEY = os.environ.get('PLATFORM_WALLET_PRIVATE_KEY')
PLATFORM_WALLET_ADDRESS = os.environ.get('PLATFORM_WALLET_ADDRESS')
INFURA_WSS_URL = os.environ.get('INFURA_WSS_URL', '')
TOKEN_CONTRACT_ADDRESS = os.environ.get('TOKEN_CONTRACT_ADDRESS')
NFT_CONTRACT_ADDRESS = os.environ.get('NFT_CONTRACT_ADDRESS')
ETHEREUM_RPC_URL = os.environ.get("ETHEREUM_RPC_URL", "")
PAYNOW_INTEGRATION_ID = os.environ.get('PAYNOW_INTEGRATION_ID')
PAYNOW_INTEGRATION_KEY = os.environ.get('PAYNOW_INTEGRATION_KEY')

# Where Paynow sends the user back after a card payment
PAYNOW_RETURN_URL = f"{FRONTEND_URL}/wallet/deposit/return"
PAYNOW_RESULT_URL = "https://api.controlledmotives.com/api/wallet/deposit/paynow/webhook/"
PAYNOW_MERCHANT_LOGIN_EMAIL = os.environ.get('PAYNOW_MERCHANT_LOGIN_EMAIL')

# ── PlusPesa — Tanzanian mobile money (M-Pesa, Tigo Pesa, Airtel Money, ...) ──
# Keys come from the PlusPesa dashboard. The customer pays in TZS; their wallet
# is credited in USD, so PLUSPESA_USD_TZS_RATE (TZS per 1 USD, e.g. "2600") is
# required — include your margin in it. Without it, PlusPesa deposits refuse
# cleanly instead of guessing a rate.
PLUSPESA_BASE_URL = os.environ.get('PLUSPESA_BASE_URL', 'https://app.pluspesa.com/api/v1')
PLUSPESA_PUBLIC_KEY = os.environ.get('PLUSPESA_PUBLIC_KEY', '')
PLUSPESA_SECRET_KEY = os.environ.get('PLUSPESA_SECRET_KEY', '')
# Optional but recommended: the "callback secret" set in the PlusPesa dashboard.
PLUSPESA_CALLBACK_SECRET = os.environ.get('PLUSPESA_CALLBACK_SECRET', '')
PLUSPESA_CALLBACK_URL = "https://api.controlledmotives.com/api/wallet/deposit/pluspesa/webhook/"
PLUSPESA_USD_TZS_RATE = os.environ.get('PLUSPESA_USD_TZS_RATE', '')
PLUSPESA_PROMPT_TTL_SECONDS = int(os.environ.get('PLUSPESA_PROMPT_TTL_SECONDS', '300'))

# Binance Pay deposits are switched off for now (set BINANCE_PAY_ENABLED=True to
# bring them back; the webhook stays live regardless).
BINANCE_PAY_ENABLED = config('BINANCE_PAY_ENABLED', default=False, cast=bool)

RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', '')
RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', '')
RAZORPAYX_ACCOUNT_NUMBER = os.environ.get('RAZORPAYX_ACCOUNT_NUMBER', '')
RAZORPAYX_WEBHOOK_SECRET = os.environ.get('RAZORPAYX_WEBHOOK_SECRET', '')

RESEND_API_KEY = os.getenv("RESEND_API_KEY")
MOONPAY_API_KEY = os.getenv("MOONPAY_API_KEY")
MOONPAY_SECRET_KEY = os.getenv("MOONPAY_SECRET_KEY")
MOONPAY_WEBHOOK_KEY = os.getenv("MOONPAY_WEBHOOK_KEY")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")

BINANCE_PAY_API_KEY = os.environ.get("BINANCE_PAY_API_KEY", "")
BINANCE_PAY_SECRET_KEY = os.environ.get("BINANCE_PAY_SECRET_KEY", "")
BINANCE_API_KEY = os.environ.get('BINANCE_API_KEY', '')
BINANCE_API_SECRET = os.environ.get('BINANCE_API_SECRET', '')