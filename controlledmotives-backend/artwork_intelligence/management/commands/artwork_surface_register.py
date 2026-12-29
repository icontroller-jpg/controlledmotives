import hashlib

from django.core.management.base import BaseCommand, CommandError

from artwork_intelligence import physical
from artwork_intelligence.models import ArtworkIdentity
from artwork_intelligence.models_physical import SurfaceFingerprint


class Command(BaseCommand):
    help = ('Store a surface fingerprint for an artwork from a macro photo of a marked area. '
            'artwork_surface_register <artwork_id> <photo.jpg> --region "lower-right corner, 3 cm from the edge"')

    def add_arguments(self, p):
        p.add_argument('artwork_id', type=int)
        p.add_argument('photo')
        p.add_argument('--region', required=True)

    def handle(self, *a, **o):
        try:
            identity = ArtworkIdentity.objects.get(artwork_id=o['artwork_id'])
        except ArtworkIdentity.DoesNotExist:
            raise CommandError('That artwork has no identity card yet.')
        with open(o['photo'], 'rb') as fh:
            data = fh.read()
        try:
            desc = physical.make_descriptor(data)
        except Exception as e:  # noqa: BLE001
            raise CommandError(f'Could not read that photo: {e}')
        SurfaceFingerprint.objects.create(identity=identity, region_note=o['region'][:200], descriptor=desc,
                                          image_sha256=hashlib.sha256(data).hexdigest())
        self.stdout.write('Stored. Keep the original photo somewhere safe: only the texture signature is kept here.')