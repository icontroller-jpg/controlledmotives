from django.conf import settings


def problems():
    if settings.DEBUG:
        return []
    found = []
    key = getattr(settings, 'DESK_LINK_KEY', '')
    if len(key) < 32:
        found.append(('W001', 'Set DESK_LINK_KEY to a random value of at least 32 characters.'))
    if 'desk_private' not in settings.STORAGES and not getattr(settings, 'DESK_PRIVATE_ROOT', ''):
        found.append(('W002', 'Set DESK_S3_BUCKET (a private bucket) or DESK_PRIVATE_ROOT (a persistent disk).'))
    return found