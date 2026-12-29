"""
Gives every existing artwork a permanent identity (and its first ledger events).

    python manage.py register_artwork_identities --dry-run
    python manage.py register_artwork_identities

Artworks uploaded before the provenance pipeline existed have no preserved
original or file hash yet. They are listed as "skipped" and are never given a
made-up fingerprint.
"""
from django.core.management.base import BaseCommand

from profiles.models import Artwork

from artwork_intelligence.models import ArtworkIdentity
from artwork_intelligence.services.authenticity import IdentityNotReady, register_identity


class Command(BaseCommand):
    help = "Create ArtworkIdentity rows for artworks that do not have one yet."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Show what would happen, change nothing.")

    def handle(self, *args, **options):
        dry = options["dry_run"]
        done = skipped = flagged = failed = 0
        pending = Artwork.objects.exclude(pk__in=ArtworkIdentity.objects.values("artwork_id")).select_related("artist")
        for artwork in pending.iterator():
            record = getattr(artwork, "provenance", None)
            if not record or not record.original_file_hash or not record.original_image:
                skipped += 1
                self.stdout.write(f"skipped  #{artwork.pk} {artwork.title!r}: original file not preserved/hashed yet")
                continue
            if dry:
                done += 1
                self.stdout.write(f"would register #{artwork.pk} {artwork.title!r}")
                continue
            try:
                identity, _ = register_identity(artwork)
            except IdentityNotReady:
                skipped += 1
                continue
            except Exception as exc:
                failed += 1
                self.stderr.write(f"FAILED   #{artwork.pk} {artwork.title!r}: {exc}")
                continue
            done += 1
            if identity.duplicate_of_id:
                flagged += 1
                self.stdout.write(f"registered #{artwork.pk} {artwork.title!r} (possible duplicate flagged)")
            else:
                self.stdout.write(f"registered #{artwork.pk} {artwork.title!r}")

        self.stdout.write(self.style.SUCCESS(
            f"{'Would register' if dry else 'Registered'}: {done}  skipped: {skipped}  "
            f"flagged duplicates: {flagged}  failed: {failed}"
        ))