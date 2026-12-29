from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from profiles.models import Artwork
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from . import catalogue, intelligence
from .models import CatalogueExclusion, Work
from .security import DeskView, audit
from .serializers import WorkSerializer
from .views_admin import OperatorView


class Catalogue(DeskView):
    """What the platform offers. Advisors see only listed works that are still for sale."""

    def get(self, request):
        mine = set(Work.objects.filter(owner=request.user, source_artwork_id__isnull=False)
                   .values_list('source_artwork_id', flat=True))
        q = request.query_params.get('q', '').strip().lower()
        out = []
        rows = catalogue.available()[:400]
        info = intelligence.summaries([a.id for a in rows], operator=request.user.is_operator)
        for a in rows:
            r = catalogue.row(a)
            if q and q not in f"{r['title']} {r['artist_name']} {r['art_type']}".lower():
                continue
            r['added'] = a.id in mine
            del r['price']  # advisors are shown a range; the exact price is only copied when they add the work
            r['intelligence'] = info[a.id]
            out.append(r)
        return Response(out)


class CatalogueImage(DeskView):
    def get(self, request, pk):
        a = get_object_or_404(catalogue.available(), pk=pk)
        return HttpResponse(catalogue.thumbnail(a), content_type='image/jpeg')


class CatalogueAdd(DeskView):
    @transaction.atomic
    def post(self, request, pk):
        a = get_object_or_404(catalogue.available(), pk=pk)
        work, created = catalogue.add_to_works(request.user, a)
        if created:
            audit(request.user, 'catalogue.add', f'{a.id}:{work.id}')
        return Response({'created': created, 'work': WorkSerializer(work).data}, status=201 if created else 200)


class AdminCatalogue(OperatorView):
    """Operator: see what advisors are offered and withhold individual artworks."""

    def get(self, request):
        hidden = set(CatalogueExclusion.objects.values_list('artwork_id', flat=True))
        rows = []
        for a in Artwork.objects.filter(is_for_sale=True, is_sold=False).select_related('artist').order_by('-id')[:300]:
            r = catalogue.row(a)
            r['listed'] = a.id not in hidden
            rows.append(r)
        return Response(rows)


class AdminCatalogueToggle(OperatorView):
    def post(self, request, pk):
        a = get_object_or_404(Artwork, pk=pk, is_for_sale=True, is_sold=False)
        want = request.data.get('listed')
        if not isinstance(want, bool):
            raise ValidationError('Say whether this should be offered.')
        if want:
            CatalogueExclusion.objects.filter(artwork_id=a.id).delete()
        else:
            CatalogueExclusion.objects.get_or_create(artwork_id=a.id, defaults={'hidden_by': request.user})
        audit(request.user, 'catalogue.show' if want else 'catalogue.hide', a.id)
        return Response({'id': a.id, 'listed': want})