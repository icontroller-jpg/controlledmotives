from pathlib import Path
import os
from decouple import config
import dj_database_url
import warnings

warnings.filterwarnings("ignore", message=".*USERNAME_REQUIRED is deprecated.*", module="dj_rest_auth.registration.serializers")
warnings.filterwarnings("ignore", message=".*EMAIL_REQUIRED is deprecated.*", module="dj_rest_auth.registration.serializers")

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('SECRET_KEY', default='skdummy123')
DEBUG = True

FRONTEND_URL = os.environ.get(
    "FRONTEND_URL",
    "https://controlledmotives.com"
)


ALLOWED_HOSTS = [
    'controlledmotives-jpg.onrender.com',
    'controlledmotives-ui.onrender.com',
    'controlledmotives-play-ui.onrender.com'
    'localhost',
    '127.0.0.1',
    'https://controlledmotives.com',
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
    'https://controlledmotives-play-ui.onrender.com'
]

SESSION_COOKIE_SAMESITE = 'None'
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = 'None'
CSRF_COOKIE_SECURE = True

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'frontend/static')]
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY")

# ── CSP ────────────────────────────────────────────────────────────────────
CSP_SCRIPT_SRC = ("'self'", "'unsafe-eval'")
CSP_IMG_SRC = (
    "'self'",
    "data:",
    "https://s3.us-east-005.backblazeb2.com",
    "https://controlledmotives.s3.us-east-005.backblazeb2.com",
)

# ── REST Framework ─────────────────────────────────────────────────────────

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],

    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],

    # ------------------------------------------------------------------ #
    # Throttling                                                         #
    # ------------------------------------------------------------------ #

    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.UserRateThrottle",
    ],

    "DEFAULT_THROTTLE_RATES" : {
    "user": "200/hour",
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
    "auditlog"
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
        'AUTH_PARAMS': {'access_type': 'online'}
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

DEFAULT_FROM_EMAIL = config(
    "DEFAULT_FROM_EMAIL",
    default=EMAIL_HOST_USER,
)


# ── Storage (Backblaze B2) ─────────────────────────────────────────────────
STORAGES = {
    "default": {
        "BACKEND": "controlledmotives.storage_backends.MediaStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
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

# ── Database — PostgreSQL only ─────────────────────────────────────────────
DATABASES = {
    'default': dj_database_url.config(
        default=config('DATABASE_URL', default=''),
        conn_max_age=600,
        conn_health_checks=True,
        ssl_require=True,
    )
}


SESSION_ENGINE = 'django.contrib.sessions.backends.db'

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "controlled-motives-cache",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

Q_CLUSTER = {
    'name': 'controlled-motives',
    'workers': 4,
    'retry': 3600,
    'timeout': 3000,
    'queue_limit': 50,
    'bulk': 10,
    'orm': 'default',
}

ACCOUNT_ADAPTER = 'allauth.account.adapter.DefaultAccountAdapter'
REST_AUTH_REGISTER_SERIALIZERS = {
    'REGISTER_SERIALIZER': 'controlledmotives.serializers.UserSerializer'
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
ADMIN_URL = config('ADMIN_URL', default='admin/')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'level': 'DEBUG', 'class': 'logging.StreamHandler'}},
    'loggers': {'django': {'handlers': ['console'], 'level': 'DEBUG', 'propagate': True}},
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_L10N = True
USE_TZ = True

PINATA_JWT           = os.environ.get('PINATA_JWT')
PLATFORM_WALLET_PRIVATE_KEY = os.environ.get('PLATFORM_WALLET_PRIVATE_KEY')
PLATFORM_WALLET_ADDRESS     = os.environ.get('PLATFORM_WALLET_ADDRESS')
INFURA_WSS_URL = os.environ.get('INFURA_WSS_URL', '')
TOKEN_CONTRACT_ADDRESS = os.environ.get('TOKEN_CONTRACT_ADDRESS')
NFT_CONTRACT_ADDRESS        = os.environ.get('NFT_CONTRACT_ADDRESS')
ETHEREUM_RPC_URL = os.environ.get("ETHEREUM_RPC_URL", "")
PAYNOW_INTEGRATION_ID = os.environ.get('PAYNOW_INTEGRATION_ID')
PAYNOW_INTEGRATION_KEY = os.environ.get('PAYNOW_INTEGRATION_KEY')

# Where Paynow sends the user back after a card payment
PAYNOW_RETURN_URL = f"{FRONTEND_URL}/wallet/deposit/return"
PAYNOW_RESULT_URL = "https://api.controlledmotives.com/api/wallet/deposit/paynow/webhook/"
PAYNOW_MERCHANT_LOGIN_EMAIL = os.environ.get('PAYNOW_MERCHANT_LOGIN_EMAIL')


RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', '')
RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', '')
RAZORPAYX_ACCOUNT_NUMBER = os.environ.get('RAZORPAYX_ACCOUNT_NUMBER', '')
RAZORPAYX_WEBHOOK_SECRET = os.environ.get('RAZORPAYX_WEBHOOK_SECRET', '')




# settings.py
import os

RESEND_API_KEY = os.getenv("RESEND_API_KEY")
MOONPAY_API_KEY = os.getenv("MOONPAY_API_KEY")
MOONPAY_SECRET_KEY = os.getenv("MOONPAY_SECRET_KEY")
MOONPAY_WEBHOOK_KEY = os.getenv("MOONPAY_WEBHOOK_KEY")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")

BINANCE_PAY_API_KEY    = os.environ.get("BINANCE_PAY_API_KEY", "")
BINANCE_PAY_SECRET_KEY = os.environ.get("BINANCE_PAY_SECRET_KEY", "")
BINANCE_API_KEY    = os.environ.get('BINANCE_API_KEY', '')
BINANCE_API_SECRET = os.environ.get('BINANCE_API_SECRET', '')