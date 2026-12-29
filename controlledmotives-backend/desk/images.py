import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont, ImageOps
from rest_framework.exceptions import ValidationError

from .storage import private_storage

MAX_BYTES = 15 * 1024 * 1024
MAX_PIXELS = 36_000_000


def ingest(upload, work):
    """Re-encode every upload. This drops EXIF, including GPS (i.e. where the work hangs)."""
    if upload.size > MAX_BYTES:
        raise ValidationError('Images must be 15 MB or smaller.')
    try:
        img = Image.open(upload)
        if img.format not in ('JPEG', 'PNG', 'WEBP', 'TIFF'):
            raise ValidationError('Use a JPEG, PNG, WebP or TIFF image.')
        if img.width * img.height > MAX_PIXELS:
            raise ValidationError('That image has too many pixels (limit 36 megapixels).')
        img = ImageOps.exif_transpose(img)
        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGBA')
            flat = Image.new('RGB', img.size, 'white')
            flat.paste(img, mask=img.split()[-1])
            img = flat
        img = img.convert('RGB')
        img.thumbnail((4000, 4000))
    except ValidationError:
        raise
    except Exception:
        raise ValidationError('That file could not be read as an image.')
    out = io.BytesIO()
    img.save(out, 'JPEG', quality=92)
    path = private_storage().save(f'desk/{work.owner_id}/{uuid.uuid4().hex}.jpg', ContentFile(out.getvalue()))
    return path, img.width, img.height


def render(image, max_edge=2400, watermark=''):
    with private_storage().open(image.path, 'rb') as fh:
        img = Image.open(fh).convert('RGB')
    img.thumbnail((max_edge, max_edge))
    if watermark:
        img = _watermark(img, watermark)
    out = io.BytesIO()
    img.save(out, 'JPEG', quality=88)
    return out.getvalue()


def _watermark(img, text):
    size = max(12, img.width // 48)
    try:
        font = ImageFont.truetype('DejaVuSans.ttf', size)
    except OSError:
        font = ImageFont.load_default(size=size)
    probe = ImageDraw.Draw(img)
    tw = int(probe.textlength(text, font=font)) or 1
    tile = Image.new('RGBA', (tw + size * 6, size * 7), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    d.text((size, size * 3), text, font=font, fill=(255, 255, 255, 46),
           stroke_width=1, stroke_fill=(0, 0, 0, 30))
    tile = tile.rotate(24, expand=True)
    layer = Image.new('RGBA', img.size, (0, 0, 0, 0))
    for y in range(0, img.height, tile.height):
        for x in range(0, img.width, tile.width):
            layer.alpha_composite(tile, (x, y))
    return Image.alpha_composite(img.convert('RGBA'), layer).convert('RGB')