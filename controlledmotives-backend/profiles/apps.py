
from django.apps import AppConfig


class InvitationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'invitations'


class ProfilesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'profiles'

    def ready(self):
        import profiles.signals  # noqa: F401 — registers all signal handlers

        from pathlib import Path
        from django.conf import settings
        import threading

        catalogue = Path(settings.BASE_DIR) / "catalogue.json"

        import time
        needs_ingest = (
            not catalogue.exists() or
            (time.time() - catalogue.stat().st_mtime) > 7 * 24 * 3600
        )

        if needs_ingest:
            def delayed_ingest():
                time.sleep(5)
                from task import run_ingestion
                run_ingestion()

            threading.Thread(target=delayed_ingest, daemon=True).start()


class ArtistsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'artist'