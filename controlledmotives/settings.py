from pathlib import Path
import os
import warnings

from decouple import config
import dj_database_url


# ─────────────────────────────────────────────────────────────────────────
# ENVIRONMENT
# ─────────────────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent.parent

DJANGO_ENV = os.getenv("DJANGO_ENV", "development").strip().lower()
IS_PRODUCTION = DJANGO_ENV == "production"

SECRET_KEY = os.getenv("SECRET_KEY") or config(
    "SECRET_KEY",
    default="" if IS_PRODUCTION else "dev-only-change-this-secret-key",
)
if IS_PRODUCTION and not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be configured in production.")

DEBUG = config(
    "DEBUG",
    default=not IS_PRODUCTION,
    cast=bool,
)

FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "https://controlledmotives.com",
).rstrip("/")

API_URL = os.getenv("API_URL", "https://api.controlledmotives.com").rstrip("/")

warnings.filterwarnings(
    "ignore",
    message=".*USERNAME_REQUIRED is deprecated.*",
    module="dj_rest_auth.registration.serializers",
)
warnings.filterwarnings(
    "ignore",
    message=".*EMAIL_REQUIRED is deprecated.*",
    module="dj_rest_auth.registration.serializers",
)


# ─────────────────────────────────────────────────────────────────────────
# HOSTS, URLS, CSRF AND SECURITY
# ─────────────────────────────────────────────────────────────────────────

ALLOWED_HOSTS = [
    "api.controlledmotives.com",
    "controlledmotives.com",
    "www.controlledmotives.com",
    "controlledmotives.vestro263.workers.dev",
    "localhost",
    "127.0.0.1",
]

# Retain legacy hosts only when explicitly needed for a migration.
LEGACY_ALLOWED_HOSTS = os.getenv("LEGACY_ALLOWED_HOSTS", "")
ALLOWED_HOSTS.extend(
    host.strip()
    for host in LEGACY_ALLOWED_HOSTS.split(",")
    if host.strip()
)

CSRF_TRUSTED_ORIGINS = [
    "https://controlledmotives.com",
    "https://www.controlledmotives.com",
    "https://api.controlledmotives.com",
]

CORS_ALLOWED_ORIGINS = [
    "https://controlledmotives.com",
    "https://www.controlledmotives.com",
    "http://localhost:5173",
    "http://localhost:3000",
]

CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/.*$"

SESSION_COOKIE_SAMESITE = "None" if IS_PRODUCTION else "Lax"
SESSION_COOKIE_SECURE = IS_PRODUCTION
CSRF_COOKIE_SAMESITE = "None" if IS_PRODUCTION else "Lax"
CSRF_COOKIE_SECURE = IS_PRODUCTION

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = False
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

LOGIN_REDIRECT_URL = FRONTEND_URL
LOGOUT_REDIRECT_URL = FRONTEND_URL


# ─────────────────────────────────────────────────────────────────────────
# MEDIA AND STATIC FILES
# ─────────────────────────────────────────────────────────────────────────

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Only register this directory if it exists in the current checkout.
FRONTEND_STATIC_DIR = BASE_DIR / "frontend" / "static"
STATICFILES_DIRS = [FRONTEND_STATIC_DIR] if FRONTEND_STATIC_DIR.exists() else []

STATICFILES_STORAGE = (
    "whitenoise.storage.CompressedManifestStaticFilesStorage"
    if IS_PRODUCTION
    else "django.contrib.staticfiles.storage.StaticFilesStorage"
)

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")


# ─────────────────────────────────────────────────────────────────────────
# CONTENT SECURITY POLICY
# ─────────────────────────────────────────────────────────────────────────

CSP_SCRIPT_SRC = ("'self'", "'unsafe-eval'")
CSP_IMG_SRC = (
    "'self'",
    "data:",
    "https://s3.us-east-005.backblazeb2.com",
    "https://controlledmotives.s3.us-east-005.backblazeb2.com",
)


# ─────────────────────────────────────────────────────────────────────────
# DJANGO APPLICATIONS
# ─────────────────────────────────────────────────────────────────────────

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "rest_framework",
    "rest_framework.authtoken",
    "dj_rest_auth",
    "dj_rest_auth.registration",
    "storages",
    "profiles",
    "stories",
    "django_q",
    'artwork_intelligence.apps.ArtworkIntelligenceConfig',
    "django_extensions",
    "wallet.apps.WalletConfig",
    "auditlog",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "profiles.urls"
WSGI_APPLICATION = "controlledmotives.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "templates",
            BASE_DIR / "frontend" / "dist",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


# ─────────────────────────────────────────────────────────────────────────
# REST FRAMEWORK
# ─────────────────────────────────────────────────────────────────────────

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
        "user": "200/hour",
        "otp": "5/hour",
        "withdrawal": "7/hour",
        "login_ip": "10/min",
        "login_identity": "5/min",
        "signup_ip": "5/hour",
        "google_auth_ip": "20/min",
    },
}


# ─────────────────────────────────────────────────────────────────────────
# AUTHENTICATION
# ─────────────────────────────────────────────────────────────────────────

AUTH_USER_MODEL = "profiles.CustomUser"

ACCOUNT_LOGIN_METHODS = {"email", "username"}
ACCOUNT_SIGNUP_FIELDS = [
    "username",
    "email",
    "password1",
    "password2",
]
ACCOUNT_EMAIL_VERIFICATION = "optional"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

SITE_ID = 1
ACCOUNT_ADAPTER = "allauth.account.adapter.DefaultAccountAdapter"

REST_AUTH_REGISTER_SERIALIZERS = {
    "REGISTER_SERIALIZER": "controlledmotives.serializers.UserSerializer",
}

# These are injected into the Cloudflare container environment by the Worker.
# Locally, they may be supplied through the .env file.
GOOGLE_CLIENT_ID = config(
    "GOOGLE_CLIENT_ID",
    default=os.getenv("GOOGLE_CLIENT_ID", ""),
).strip()
GOOGLE_CLIENT_SECRET = config(
    "GOOGLE_CLIENT_SECRET",
    default=os.getenv("GOOGLE_CLIENT_SECRET", ""),
).strip()

SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_EMAIL_REQUIRED = True

SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": GOOGLE_CLIENT_ID,
            "secret": GOOGLE_CLIENT_SECRET,
            "key": "",
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {
            "access_type": "online",
        },
    },
}


# ─────────────────────────────────────────────────────────────────────────
# EMAIL
# ─────────────────────────────────────────────────────────────────────────

EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = config(
    "DEFAULT_FROM_EMAIL",
    default=EMAIL_HOST_USER,
)


# ─────────────────────────────────────────────────────────────────────────
# OBJECT STORAGE — BACKBLAZE B2 (S3 COMPATIBLE)
# ─────────────────────────────────────────────────────────────────────────

STORAGES = {
    "default": {
        "BACKEND": "controlledmotives.storage_backends.MediaStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "")
AWS_STORAGE_BUCKET_NAME = os.getenv(
    "AWS_STORAGE_BUCKET_NAME",
    "controlledmotives",
)
AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "us-east-005")
AWS_S3_ENDPOINT_URL = os.getenv(
    "AWS_S3_ENDPOINT_URL",
    "https://s3.us-east-005.backblazeb2.com",
)
AWS_S3_ADDRESSING_STYLE = "path"
AWS_QUERYSTRING_AUTH = True
AWS_QUERYSTRING_EXPIRE = 3600
AWS_DEFAULT_ACL = None
AWS_S3_FILE_OVERWRITE = False

# CLOUDINARY MEDIA STORAGE
USE_CLOUDINARY = config(
    "USE_CLOUDINARY",
    default=False,
    cast=bool,
)

if USE_CLOUDINARY and not os.getenv("CLOUDINARY_URL"):
    raise RuntimeError(
        "Cloudinary is enabled but CLOUDINARY_URL is missing."
    )

# ─────────────────────────────────────────────────────────────────────────
# DATABASE
# Local development defaults to SQLite.
# Production requires DATABASE_URL and uses PostgreSQL via dj-database-url.
# ─────────────────────────────────────────────────────────────────────────

DATABASE_URL = os.getenv("DATABASE_URL") or config("DATABASE_URL", default="")

if IS_PRODUCTION:
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL must be configured in production.")

    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
            ssl_require=True,
        )
    }
    print("DATABASE MODE: PRODUCTION DATABASE_URL")
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
    print("DATABASE MODE: LOCAL SQLITE")


# ─────────────────────────────────────────────────────────────────────────
# CACHE AND SESSIONS
# Use Redis only when REDIS_URL is explicitly supplied. Otherwise use
# process-local memory cache (suitable for local development/single instance).
# ─────────────────────────────────────────────────────────────────────────

FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "https://controlledmotives.com",
)

DEFAULT_FROM_EMAIL = os.getenv(
    "DEFAULT_FROM_EMAIL",
    "Controlled Motives <studio@controlledmotives.com>",
)

REDIS_URL = os.getenv("REDIS_URL") or config("REDIS_URL", default="")

SESSION_ENGINE = "django.contrib.sessions.backends.db"

if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
            },
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "controlledmotives-default-cache",
        }
    }


# ─────────────────────────────────────────────────────────────────────────
# PASSWORD VALIDATION
# ─────────────────────────────────────────────────────────────────────────

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"
    },
]


# ─────────────────────────────────────────────────────────────────────────
# DJANGO-Q
# ─────────────────────────────────────────────────────────────────────────

Q_CLUSTER = {
    "name": "controlled-motives",
    "workers": 4,
    "retry": 3600,
    "timeout": 3000,
    "queue_limit": 50,
    "bulk": 10,
    "orm": "default",
}


# ─────────────────────────────────────────────────────────────────────────
# GENERAL DJANGO SETTINGS
# ─────────────────────────────────────────────────────────────────────────

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
ADMIN_URL = config("ADMIN_URL", default="admin/")

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# ─────────────────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────────────────

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
            "class": "logging.StreamHandler",
        }
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
            "propagate": True,
        }
    },
}


# ─────────────────────────────────────────────────────────────────────────
# OPTIONAL THIRD-PARTY / WEB3 INTEGRATIONS
# ─────────────────────────────────────────────────────────────────────────

PINATA_JWT = os.getenv("PINATA_JWT", "")
PLATFORM_WALLET_PRIVATE_KEY = os.getenv("PLATFORM_WALLET_PRIVATE_KEY", "")
PLATFORM_WALLET_ADDRESS = os.getenv("PLATFORM_WALLET_ADDRESS", "")
INFURA_WSS_URL = os.getenv("INFURA_WSS_URL", "")
TOKEN_CONTRACT_ADDRESS = os.getenv("TOKEN_CONTRACT_ADDRESS", "")
NFT_CONTRACT_ADDRESS = os.getenv("NFT_CONTRACT_ADDRESS", "")


# ─────────────────────────────────────────────────────────────────────────
# PAYNOW
# ─────────────────────────────────────────────────────────────────────────

PAYNOW_INTEGRATION_ID = os.getenv("PAYNOW_INTEGRATION_ID", "")
PAYNOW_INTEGRATION_KEY = os.getenv("PAYNOW_INTEGRATION_KEY", "")
PAYNOW_RETURN_URL = f"{FRONTEND_URL}/wallet/deposit/return"
PAYNOW_RESULT_URL = (
    f"{API_URL}/api/wallet/deposit/paynow/webhook/"
)
PAYNOW_MERCHANT_LOGIN_EMAIL = os.getenv(
    "PAYNOW_MERCHANT_LOGIN_EMAIL",
    "",
)


# ─────────────────────────────────────────────────────────────────────────
# OTHER PAYMENT / API INTEGRATIONS
# ─────────────────────────────────────────────────────────────────────────

RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
MOONPAY_API_KEY = os.getenv("MOONPAY_API_KEY", "")
MOONPAY_SECRET_KEY = os.getenv("MOONPAY_SECRET_KEY", "")
MOONPAY_WEBHOOK_KEY = os.getenv("MOONPAY_WEBHOOK_KEY", "")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")

BINANCE_PAY_API_KEY = os.getenv("BINANCE_PAY_API_KEY", "")
BINANCE_PAY_SECRET_KEY = os.getenv("BINANCE_PAY_SECRET_KEY", "")

