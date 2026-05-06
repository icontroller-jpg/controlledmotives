from django.apps import AppConfig


class ProfilesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'profiles'

    def ready(self):
        from pathlib import Path
        from django.conf import settings
        import threading

        catalogue = Path(settings.BASE_DIR) / "catalogue.json"

        # Auto-ingest if catalogue missing or older than 7 days
        import time
        needs_ingest = (
                not catalogue.exists() or
                (time.time() - catalogue.stat().st_mtime) > 7 * 24 * 3600
        )

        if needs_ingest:
            # Delay 5s to let Django finish starting up first
            def delayed_ingest():
                time.sleep(5)
                from task import run_ingestion
                run_ingestion()

            threading.Thread(target=delayed_ingest, daemon=True).start()

class ArtistsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'artist'

  
