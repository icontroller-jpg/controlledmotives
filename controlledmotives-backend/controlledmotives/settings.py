
from pathlib import Path
import os
import warnings

from decouple import config
import dj_database_url
from corsheaders.defaults import default_headers

warnings.filterwarnings(
    "ignore",
    message=".*USERNAME_REQUIRED is deprecated.*",
    module="dj_rest_auth.registration.serializers"
)
warnings.filterwarnings(
    "ignore",
    message=".*EMAIL_REQUIRED is deprecated.*",
    module="dj_rest_auth.registration.serializers"
)

BASE_DIR = Path(__file__).resolve().parent.parent

# â”€â”€ Core / environment switches â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

SECRET_KEY = config(
    "SECRET_KEY",
    default="django-insecure-CHANGE-ME-local-only"
)

DEBUG = config("DEBUG", default=False, cast=bool)

FRONTEND_URL = config(
    "FRONTEND_URL",
    default="https://controlledmotives.com"
).rstrip("/")

API_URL = config(
    "API_URL",
    default="https://api.controlledmotives.com"
).rstrip("/")

# Cloudflare Workers deployment hostnames.
CLOUDFLARE_FRONTEND_HOST = "controllemotives-ui.walternyika07.workers.dev"
CLOUDFLARE_BACKEND_HOST = "controlledmotives-backend.walternyika07.workers.dev"

ALLOWED_HOSTS = [
    "localhost",
    "127.0.0.1",
    "container",

    # Production custom domains
    "controlledmotives.com",
    "api.controlledmotives.com",

    # Cloudflare Workers
    CLOUDFLARE_FRONTEND_HOST,
    CLOUDFLARE_BACKEND_HOST,

    # Previous Render domains retained for compatibility
    "controlledmotives-jpg.onrender.com",
    "controlledmotives-ui.onrender.com",
    "controlledmotives-play-ui.onrender.com",
    "controlledmotives-frankfurt.onrender.com",
]

MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")

LOGIN_REDIRECT_URL = FRONTEND_URL

# â”€â”€ CSRF trusted origins â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

CSRF_TRUSTED_ORIGINS = [
    "https://controlledmotives.com",
    "https://api.controlledmotives.com",

    # Cloudflare
    f"https://{CLOUDFLARE_FRONTEND_HOST}",
    f"https://{CLOUDFLARE_BACKEND_HOST}",

    # Previous Render domains
    "https://controlledmotives-ui.onrender.com",
    "https://controlledmotives-jpg.onrender.com",
    "https://controlledmotives-frankfurt.onrender.com",
    "https://controlledmotives-play-ui.onrender.com",

    # Local development
    "http://localhost:5173",
    "http://localhost:3000",
]

# â”€â”€ Session and CSRF cookies â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

SESSION_COOKIE_SAMESITE = "Lax" if DEBUG else "None"
SESSION_COOKIE_SECURE = not DEBUG

CSRF_COOKIE_SAMESITE = "Lax" if DEBUG else "None"
CSRF_COOKIE_SECURE = not DEBUG

# â”€â”€ Production hardening â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

if not DEBUG:
    SECURE_SSL_REDIRECT = config(
        "SECURE_SSL_REDIRECT",
        default=False,
        cast=bool
    )

    # Cloudflare terminates HTTPS at the edge.
    # The container receives internal HTTP traffic.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

# â”€â”€ Static and media files â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

STATIC_URL = "/static/"
STATIC_ROOT = os.path.join(BASE_DIR, "staticfiles")

STATICFILES_DIRS = [
    os.path.join(BASE_DIR, "frontend/static")
]

PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY")

# â”€â”€ CSP â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

CSP_SCRIPT_SRC = ("'self'",)

CSP_IMG_SRC = (
    "'self'",
    "data:",
    "https://s3.us-east-005.backblazeb2.com",
    "https://controlledmotives.s3.us-east-005.backblazeb2.com",
    "https://res.cloudinary.com",
)

# â”€â”€ REST Framework â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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

    "NUM_PROXIES": config("NUM_PROXIES", default=1, cast=int),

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

# â”€â”€ CORS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

CORS_ALLOWED_ORIGINS = [
    "https://controlledmotives.com",
    "https://api.controlledmotives.com",

    # Cloudflare frontend and backend
    f"https://{CLOUDFLARE_FRONTEND_HOST}",
    f"https://{CLOUDFLARE_BACKEND_HOST}",

    # Previous Render domains
    "https://controlledmotives-ui.onrender.com",
    "https://controlledmotives-jpg.onrender.com",
    "https://controlledmotives-frankfurt.onrender.com",
    "https://controlledmotives-play-ui.onrender.com",

    # Local development
    "http://localhost:3000",
    "http://localhost:5173",
]

CORS_ALLOW_CREDENTIALS = True

CORS_ALLOW_HEADERS = (
    *default_headers,
    "x-room-session",
    "idempotency-key",
    "x-cm-key-id",
    "x-cm-timestamp",
    "x-cm-nonce",
    "x-cm-signature",
)

CORS_EXPOSE_HEADERS = (
    "idempotent-replay",
    "x-api-version",
    "retry-after",
)

CORS_URLS_REGEX = r"^/.*$"

# â”€â”€ Installed apps â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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
    "django_extensions",

    "wallet.apps.WalletConfig",
    "auditlog",
    "desk",
    "openbank",
]

# â”€â”€ Middleware â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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

# â”€â”€ Templates â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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

# â”€â”€ Authentication â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

AUTH_USER_MODEL = "profiles.CustomUser"

ACCOUNT_LOGIN_METHODS = {"email", "username"}

ACCOUNT_SIGNUP_FIELDS = [
    "username*",
    "email*",
    "password1*",
    "password2*",
]

ACCOUNT_EMAIL_VERIFICATION = "optional"

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_EMAIL_REQUIRED = True

SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {
            "access_type": "online"
        },
    }
}

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

SITE_ID = 1

ACCOUNT_ADAPTER = "allauth.account.adapter.DefaultAccountAdapter"

REST_AUTH_REGISTER_SERIALIZERS = {
    "REGISTER_SERIALIZER": "controlledmotives.serializers.UserSerializer"
}

# â”€â”€ Email â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

EMAIL_HOST = config(
    "EMAIL_HOST",
    default="smtp.gmail.com"
)

EMAIL_PORT = config(
    "EMAIL_PORT",
    default=587,
    cast=int
)

EMAIL_USE_TLS = config(
    "EMAIL_USE_TLS",
    default=True,
    cast=bool
)

EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")

DEFAULT_FROM_EMAIL = config(
    "DEFAULT_FROM_EMAIL",
    default=EMAIL_HOST_USER
)

# â”€â”€ Storage: Backblaze B2 for media, WhiteNoise for static â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

STORAGES = {
    "default": {
        "BACKEND": "controlledmotives.storage_backends.MediaStorage",
    },

    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

AWS_ACCESS_KEY_ID = config("AWS_ACCESS_KEY_ID", default="")
AWS_SECRET_ACCESS_KEY = config("AWS_SECRET_ACCESS_KEY", default="")

AWS_STORAGE_BUCKET_NAME = "controlledmotives"
AWS_S3_REGION_NAME = "us-east-005"
AWS_S3_ENDPOINT_URL = "https://s3.us-east-005.backblazeb2.com"
AWS_S3_ADDRESSING_STYLE = "path"

AWS_QUERYSTRING_AUTH = True
AWS_QUERYSTRING_EXPIRE = 3600
AWS_DEFAULT_ACL = None
AWS_S3_FILE_OVERWRITE = False

# â”€â”€ Private advisor desk â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

DESK_LINK_KEY = config("DESK_LINK_KEY", default="")
DESK_PRIVATE_ROOT = config("DESK_PRIVATE_ROOT", default="")
DESK_S3_BUCKET = config("DESK_S3_BUCKET", default="")

if DESK_S3_BUCKET:
    STORAGES["desk_private"] = {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
        "OPTIONS": {
            "bucket_name": DESK_S3_BUCKET,
            "default_acl": None,
            "querystring_auth": True,
            "file_overwrite": False,
        },
    }

# â”€â”€ Cloudinary â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

USE_CLOUDINARY = config(
    "USE_CLOUDINARY",
    default=False,
    cast=bool
)

# â”€â”€ Database: Neon PostgreSQL in production â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

# â”€â”€ Database: Neon PostgreSQL in production â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

from django.core.exceptions import ImproperlyConfigured

DATABASE_URL = config("DATABASE_URL", default="")

if DEBUG:
    print("DATABASE MODE: LOCAL SQLITE")

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

elif DATABASE_URL:
    print("DATABASE MODE: PRODUCTION POSTGRESQL")

    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=0,
            conn_health_checks=True,
            ssl_require=True,
        )
    }

    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True

elif config("BUILDING_IMAGE", default=False, cast=bool):
    # Temporary database configuration for Docker image build only.
    print("DATABASE MODE: IMAGE BUILD")

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "build.sqlite3",
        }
    }

else:
    raise ImproperlyConfigured(
        "DATABASE_URL is required in production. "
        "Configure the Neon PostgreSQL connection string."
    )


# â”€â”€ Cache and sessions: no Redis dependency â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "controlled-motives-cache",
        "TIMEOUT": 300,
    }
}

# Persistent sessions are stored in PostgreSQL.
# This is important because the container may stop when idle.
SESSION_ENGINE = "django.contrib.sessions.backends.db"

# â”€â”€ Authentication / registration â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

ADMIN_URL = config(
    "ADMIN_URL",
    default="admin/"
)

# â”€â”€ Logging â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,

    "handlers": {
        "console": {
            "level": "DEBUG" if DEBUG else "INFO",
            "class": "logging.StreamHandler",
        }
    },

    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": True,
        },
    },
}

# â”€â”€ Internationalization â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"

USE_I18N = True
USE_TZ = True

# â”€â”€ Third-party integrations â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

PINATA_JWT = os.environ.get("PINATA_JWT")

PLATFORM_WALLET_PRIVATE_KEY = os.environ.get(
    "PLATFORM_WALLET_PRIVATE_KEY"
)

PLATFORM_WALLET_ADDRESS = os.environ.get(
    "PLATFORM_WALLET_ADDRESS"
)

INFURA_WSS_URL = os.environ.get("INFURA_WSS_URL", "")

TOKEN_CONTRACT_ADDRESS = os.environ.get(
    "TOKEN_CONTRACT_ADDRESS"
)

NFT_CONTRACT_ADDRESS = os.environ.get(
    "NFT_CONTRACT_ADDRESS"
)

ETHEREUM_RPC_URL = os.environ.get(
    "ETHEREUM_RPC_URL",
    ""
)

PAYNOW_INTEGRATION_ID = os.environ.get("PAYNOW_INTEGRATION_ID")
PAYNOW_INTEGRATION_KEY = os.environ.get("PAYNOW_INTEGRATION_KEY")

PAYNOW_RETURN_URL = f"{FRONTEND_URL}/wallet/deposit/return"

PAYNOW_RESULT_URL = (
    "https://api.controlledmotives.com/api/wallet/deposit/paynow/webhook/"
)

PAYNOW_MERCHANT_LOGIN_EMAIL = os.environ.get(
    "PAYNOW_MERCHANT_LOGIN_EMAIL"
)

# â”€â”€ PlusPesa â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

PLUSPESA_BASE_URL = os.environ.get(
    "PLUSPESA_BASE_URL",
    "https://app.pluspesa.com/api/v1"
)

PLUSPESA_PUBLIC_KEY = os.environ.get("PLUSPESA_PUBLIC_KEY", "")
PLUSPESA_SECRET_KEY = os.environ.get("PLUSPESA_SECRET_KEY", "")

PLUSPESA_CALLBACK_SECRET = os.environ.get(
    "PLUSPESA_CALLBACK_SECRET",
    ""
)

PLUSPESA_CALLBACK_URL = (
    "https://api.controlledmotives.com/api/wallet/deposit/pluspesa/webhook/"
)

PLUSPESA_USD_TZS_RATE = os.environ.get(
    "PLUSPESA_USD_TZS_RATE",
    ""
)

PLUSPESA_PROMPT_TTL_SECONDS = int(
    os.environ.get("PLUSPESA_PROMPT_TTL_SECONDS", "300")
)

# â”€â”€ Binance Pay â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

BINANCE_PAY_ENABLED = config(
    "BINANCE_PAY_ENABLED",
    default=False,
    cast=bool
)

BINANCE_PAY_API_KEY = os.environ.get("BINANCE_PAY_API_KEY", "")
BINANCE_PAY_SECRET_KEY = os.environ.get("BINANCE_PAY_SECRET_KEY", "")

BINANCE_API_KEY = os.environ.get("BINANCE_API_KEY", "")
BINANCE_API_SECRET = os.environ.get("BINANCE_API_SECRET", "")

# â”€â”€ Razorpay â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "")

RAZORPAYX_ACCOUNT_NUMBER = os.environ.get(
    "RAZORPAYX_ACCOUNT_NUMBER",
    ""
)

RAZORPAYX_WEBHOOK_SECRET = os.environ.get(
    "RAZORPAYX_WEBHOOK_SECRET",
    ""
)

# â”€â”€ Other payment / API integrations â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

RESEND_API_KEY = os.getenv("RESEND_API_KEY")

MOONPAY_API_KEY = os.getenv("MOONPAY_API_KEY")
MOONPAY_SECRET_KEY = os.getenv("MOONPAY_SECRET_KEY")
MOONPAY_WEBHOOK_KEY = os.getenv("MOONPAY_WEBHOOK_KEY")

STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")

# â”€â”€ Open banking API headers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

# Browser requests to /bank pages use these additional headers.
# CORS_ALLOW_HEADERS was defined above and is extended here only once.

# â”€â”€ Open banking sandbox â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

# The demo mode is permitted only during local development.
# It cannot be enabled on a production server by an environment variable.

OPENBANK_SANDBOX_DEMO = (
    DEBUG
    and config(
        "OPENBANK_SANDBOX_DEMO",
        default=False,
        cast=bool
    )
)

