"""The platform's own collection, offered to advisors and galleries who have no inventory of their own.

The platform offers the artworks that artists have put up for sale (the same ones as the public feed). An advisor adds one to their works, which makes a
private copy (details and image) they can put in rooms like any other work. The original is never changed, and
an advisor only sees works that are for sale, not sold and not withheld by an operator.
"""
import io

import requests
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageOps
from profiles.models import Artwork
from rest_framework.exceptions import ValidationError

from . import images
from .models import CatalogueExclusion, Work, WorkImage


def currency():
    return getattr(settings, 'DESK_CATALOGUE_CURRENCY', 'INR')


def available():
    """Everything the marketplace has for sale and unsold (what the public feed shows), minus what an operator withheld."""
    hidden = CatalogueExclusion.objects.values_list('artwork_id', flat=True)
    return (Artwork.objects.filter(is_for_sale=True, is_sold=False).exclude(pk__in=hidden)
            .select_related('artist').order_by('-is_featured', '-id'))


def artist_name(a):
    u = a.artist
    return (u.get_full_name() or u.username or 'Artist').strip()


def price_band(price):
    """A rounded range around the asking price (two significant figures, about -10% to +10%), so advisors quote a range."""
    from decimal import Decimal
    if price is None or Decimal(price) <= 0:
        return None, None
    p = Decimal(price)
    step = Decimal(10) ** max(p.adjusted() - 1, 0)
    low = ((p * Decimal('0.9')) / step).to_integral_value(rounding='ROUND_FLOOR') * step
    high = ((p * Decimal('1.1')) / step).to_integral_value(rounding='ROUND_CEILING') * step
    return low, high


def row(a):
    low, high = price_band(a.price)
    return {'id': a.id, 'title': a.title, 'artist_name': artist_name(a), 'art_type': a.get_art_type_display(),
            'price': a.price, 'price_low': low, 'price_high': high, 'currency': currency(),
            'edition': f'Edition of {a.edition_total}' if a.sale_type == 'edition' and a.edition_total else 'Unique',
            'description': (a.description or '')[:400]}


def cover_bytes(a, limit=images.MAX_BYTES):
    """The artwork's cover image from wherever the marketplace stores it."""
    cover = a.images.filter(is_cover=True).first() or a.images.first()
    field = cover.image if cover else a.image
    if not field:
        raise ValidationError('This artwork has no image.')
    try:
        with field.open('rb') as fh:
            data = fh.read(limit + 1)
    except Exception:  # noqa: BLE001 - remote storages raise many different errors
        data = b''
    if not data:
        try:
            url = field.url
            if not url.startswith('https://'):
                raise ValueError
            r = requests.get(url, timeout=10, stream=True)
            r.raise_for_status()
            data = r.raw.read(limit + 1, decode_content=True)
        except Exception:  # noqa: BLE001
            raise ValidationError('The image for this artwork could not be loaded right now.')
    if len(data) > limit:
        raise ValidationError('That artwork image is too large to copy.')
    return data


def thumbnail(a, edge=600):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(cover_bytes(a)))).convert('RGB')
    img.thumbnail((edge, edge))
    out = io.BytesIO()
    img.save(out, 'JPEG', quality=84)
    return out.getvalue()


def add_to_works(member, a):
    existing = Work.objects.filter(owner=member, source_artwork_id=a.id).first()
    if existing:
        return existing, False
    work = Work.objects.create(
        owner=member, artist_name=artist_name(a)[:160], title=a.title[:240], medium=a.get_art_type_display()[:240],
        edition=(f'Edition of {a.edition_total}' if a.sale_type == 'edition' and a.edition_total else '')[:120],
        description=a.description or '', price_amount=a.price, price_currency=currency(), source_artwork_id=a.id)
    try:
        path, w, h = images.ingest(SimpleUploadedFile('cover.jpg', cover_bytes(a)), work)
    except ValidationError:
        work.delete()
        raise
    WorkImage.objects.create(work=work, path=path, width=w, height=h)
    return work, True