from django.apps import AppConfig

# Headers the browser pages in this app send. Without them in the CORS allow-list the browser blocks the request
# before it is sent and the page just shows "network error".
BROWSER_HEADERS = ["idempotency-key", "x-cm-key-id", "x-cm-timestamp", "x-cm-nonce", "x-cm-signature"]
EXPOSED_HEADERS = ["idempotent-replay", "x-api-version", "retry-after"]


class OpenbankConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "openbank"
    verbose_name = "Open banking integration"

    def ready(self):
        from django.conf import settings
        if "corsheaders" not in settings.INSTALLED_APPS:
            return
        from corsheaders.defaults import default_headers
        allow = [h.lower() for h in getattr(settings, "CORS_ALLOW_HEADERS", default_headers)]
        settings.CORS_ALLOW_HEADERS = tuple(allow + [h for h in BROWSER_HEADERS if h not in allow])
        expose = [h.lower() for h in getattr(settings, "CORS_EXPOSE_HEADERS", [])]
        settings.CORS_EXPOSE_HEADERS = tuple(expose + [h for h in EXPOSED_HEADERS if h not in expose])
