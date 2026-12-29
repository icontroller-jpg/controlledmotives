from django.core.management.base import BaseCommand
from profiles.models import Artwork

from desk.models import CatalogueExclusion


class Command(BaseCommand):
    help = ('Advisors are offered every marketplace artwork that is for sale and unsold. '
            'desk_catalogue --hide 12 15 withholds specific ones; --show 12 offers them again; no arguments shows what is withheld.')

    def add_arguments(self, p):
        p.add_argument('--hide', nargs='*', type=int, default=[])
        p.add_argument('--show', nargs='*', type=int, default=[])

    def handle(self, *a, **o):
        hid = sum(CatalogueExclusion.objects.get_or_create(artwork_id=i)[1] for i in o['hide']
                  if Artwork.objects.filter(pk=i).exists())
        shown = CatalogueExclusion.objects.filter(artwork_id__in=o['show']).delete()[0]
        self.stdout.write(f'Withheld {hid} more, offered {shown} again. Now withheld: {CatalogueExclusion.objects.count()}.')