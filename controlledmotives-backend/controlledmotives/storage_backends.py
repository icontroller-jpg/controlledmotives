import os
from urllib.parse import quote

import boto3  # noqa: F401  (kept: the B2 storage below still uses it)
import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from storages.backends.s3boto3 import S3Boto3Storage


# ─────────────────────────────────────────────────────────────────────────────
# Backblaze B2 (the original storage, unchanged). Kept as the rollback path.
# ─────────────────────────────────────────────────────────────────────────────

class B2MediaStorage(S3Boto3Storage):
    bucket_name = settings.AWS_STORAGE_BUCKET_NAME
    file_overwrite = False
    default_acl = None
    querystring_auth = True
    querystring_expire = 3600
    custom_domain = None

    def _save(self, name, content):
        print(f"MediaStorage._save called: {name}")
        return super()._save(name, content)


# ─────────────────────────────────────────────────────────────────────────────
# Cloudinary
#
# The name stored in the database is the same key it always was
# ("stories/x.jpg"), so no data migration is needed. Files are addressed as:
#     images  -> public_id "stories/x"        (extension dropped)
#     video   -> public_id "stories/x"        (extension dropped)
#     other   -> public_id "docs/file.pdf"    (extension kept, resource "raw")
# This must stay in step with migrate_b2_to_cloudinary.py.
#
# Credentials come from the CLOUDINARY_URL environment variable.
# ─────────────────────────────────────────────────────────────────────────────

IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.avif', '.bmp', '.tif', '.tiff', '.heic', '.svg'}
VIDEO_EXT = {'.mp4', '.mov', '.webm', '.m4v', '.avi', '.mkv', '.mp3', '.wav', '.m4a', '.ogg'}
# Animated / vector formats are served as stored, not through f_auto.
UNTRANSFORMED_EXT = {'.gif', '.svg'}

LARGE_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_WIDTH = int(os.environ.get('CLOUDINARY_MAX_WIDTH', '1600'))


def _clean(name):
    return str(name).replace('\\', '/').lstrip('/')


def _classify(name):
    """(resource_type, public_id, extension) for a stored name."""
    name = _clean(name)
    root, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext in IMAGE_EXT:
        return 'image', root, ext
    if ext in VIDEO_EXT:
        return 'video', root, ext
    return 'raw', name, ext


@deconstructible
class CloudinaryMediaStorage(Storage):
    """Drop-in replacement for the B2 media storage."""

    def _cloud_name(self):
        import cloudinary
        return cloudinary.config().cloud_name

    def _base(self, resource_type):
        return f'https://res.cloudinary.com/{self._cloud_name()}/{resource_type}/upload'

    # ── reading ──────────────────────────────────────────────────────────────

    def url(self, name):
        if not name:
            return ''
        name = str(name)
        if name.startswith(('http://', 'https://')):
            return name

        resource_type, public_id, ext = _classify(name)
        pid = quote(public_id, safe='/')

        if resource_type == 'image':
            if ext in UNTRANSFORMED_EXT:
                return f'{self._base("image")}/{pid}{ext}'
            # Smaller, modern format, capped width: this is what makes it fast.
            return f'{self._base("image")}/f_auto,q_auto,c_limit,w_{MAX_WIDTH}/{pid}'

        if resource_type == 'video':
            return f'{self._base("video")}/{pid}{ext}'

        return f'{self._base("raw")}/{pid}'

    def original_url(self, name):
        """Untransformed original. Use this for anything that must receive the
        exact uploaded bytes (e.g. NFT minting / IPFS pinning)."""
        resource_type, public_id, ext = _classify(name)
        pid = quote(public_id, safe='/')
        if resource_type == 'raw':
            return f'{self._base("raw")}/{pid}'
        return f'{self._base(resource_type)}/{pid}{ext}'

    def _open(self, name, mode='rb'):
        resp = requests.get(self.original_url(name), timeout=60)
        resp.raise_for_status()
        return ContentFile(resp.content, name=_clean(name))

    def exists(self, name):
        import cloudinary.api
        from cloudinary.exceptions import NotFound
        resource_type, public_id, _ = _classify(name)
        try:
            cloudinary.api.resource(public_id, resource_type=resource_type)
            return True
        except NotFound:
            return False

    def size(self, name):
        import cloudinary.api
        resource_type, public_id, _ = _classify(name)
        return cloudinary.api.resource(public_id, resource_type=resource_type).get('bytes', 0)

    # ── writing ──────────────────────────────────────────────────────────────

    def _save(self, name, content):
        import cloudinary.uploader

        name = _clean(name)
        resource_type, public_id, _ = _classify(name)

        try:
            content.seek(0)
        except Exception:  # noqa: BLE001
            pass

        options = dict(
            public_id=public_id,
            resource_type=resource_type,
            overwrite=False,
            unique_filename=False,
            use_filename=False,
        )

        size = getattr(content, 'size', None)
        if size and size > LARGE_UPLOAD_BYTES:
            cloudinary.uploader.upload_large(content, chunk_size=6_000_000, **options)
        else:
            cloudinary.uploader.upload(content, **options)

        return name  # the key stays what Django stores in the database

    def delete(self, name):
        import cloudinary.uploader
        resource_type, public_id, _ = _classify(name)
        cloudinary.uploader.destroy(public_id, resource_type=resource_type, invalidate=True)


# ─────────────────────────────────────────────────────────────────────────────
# settings.STORAGES["default"] points at "MediaStorage". It resolves to
# Cloudinary only when USE_CLOUDINARY=True; otherwise nothing changes.
# ─────────────────────────────────────────────────────────────────────────────

if getattr(settings, 'USE_CLOUDINARY', False):
    MediaStorage = CloudinaryMediaStorage
else:
    MediaStorage = B2MediaStorage