"""
Desk images NEVER use the public media storage. They are only ever streamed
through an authenticated view.

Production: define STORAGES['desk_private'] (see settings.py, DESK_S3_BUCKET)
or point DESK_PRIVATE_ROOT at a persistent disk.
"""
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage, storages


def private_storage():
    if 'desk_private' in settings.STORAGES:
        return storages['desk_private']
    root = getattr(settings, 'DESK_PRIVATE_ROOT', '') or str(Path(settings.BASE_DIR) / 'private_media')
    return FileSystemStorage(location=root, base_url=None)