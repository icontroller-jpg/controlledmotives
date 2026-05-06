# profiles/management/commands/ingest_catalogue.py
# Usage: python manage.py ingest_catalogue
#
# Place this file at:
#   profiles/
#     management/
#       __init__.py          (empty)
#       commands/
#         __init__.py        (empty)
#         ingest_catalogue.py  ← this file

from django.core.management.base import BaseCommand
from profiles.task import run_ingestion


class Command(BaseCommand):
    help = "Fetch 500 AIC + 200 MET artworks, mirror images to B2, save catalogue.json"

    def handle(self, *args, **options):
        self.stdout.write("Starting ingestion …")
        run_ingestion()   # runs synchronously in the management command context
        self.stdout.write(self.style.SUCCESS("Done — catalogue.json written."))