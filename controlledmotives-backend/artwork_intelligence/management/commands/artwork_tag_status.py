from django.core.management.base import BaseCommand, CommandError

from artwork_intelligence.models_physical import PhysicalTag


class Command(BaseCommand):
    help = 'artwork_tag_status <UID> --lost|--revoke|--active [--note "why"]  (lost/revoked chips show a warning on the public page)'

    def add_arguments(self, p):
        p.add_argument('uid')
        g = p.add_mutually_exclusive_group(required=True)
        g.add_argument('--lost', action='store_true')
        g.add_argument('--revoke', action='store_true')
        g.add_argument('--active', action='store_true')
        p.add_argument('--note', default='')

    def handle(self, *a, **o):
        try:
            tag = PhysicalTag.objects.get(uid=o['uid'].upper())
        except PhysicalTag.DoesNotExist:
            raise CommandError('No such chip.')
        tag.status = 'lost' if o['lost'] else 'revoked' if o['revoke'] else 'active'
        tag.status_note = o['note'][:255]
        tag.save(update_fields=['status', 'status_note'])
        self.stdout.write(f'Chip {tag.uid} is now {tag.status}.')