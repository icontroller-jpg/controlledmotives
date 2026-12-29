"""
artwork_intelligence/services/fingerprint.py

Two kinds of fingerprint:
  * SHA-256 (exact): changes if even one byte of the file changes. Proves the file
    is the same file. Reuses profiles.services.hashing.sha256_of_file.
  * dHash (visual): a 64-bit "what does it look like" hash. A resized or
    re-compressed copy of the same picture gets a very similar hash.

Limits: dHash catches resizes, re-compression and small colour changes. It does NOT
catch heavy crops, rotations or mirrored copies, and neither fingerprint says who
made the work. Both only help staff notice things worth a human look.
"""
from django.conf import settings
from PIL import Image, ImageOps

from ..models import ArtworkIdentity

DEFAULT_NEAR_DUPLICATE_DISTANCE = 6  # out of 64 bits


def dhash_of_image(file_obj):
    """Returns a 16-character hex string. Raises ValueError for files that are not readable images."""
    try:
        file_obj.seek(0)
        with Image.open(file_obj) as img:
            img = ImageOps.exif_transpose(img)
            gray = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
            pixels = gray.tobytes()
    except Exception as exc:  # corrupt file, decompression bomb, unsupported format
        raise ValueError(f"Could not compute a visual fingerprint: {exc}")
    finally:
        try:
            file_obj.seek(0)
        except Exception:
            pass

    value = 0
    for row in range(8):
        for col in range(8):
            value = (value << 1) | (1 if pixels[row * 9 + col] > pixels[row * 9 + col + 1] else 0)
    return f"{value:016x}"


def hamming(hash_a, hash_b):
    return bin(int(hash_a, 16) ^ int(hash_b, 16)).count("1")


def is_low_information(phash):
    """All-black / all-white / flat images give a meaningless hash that would match everything."""
    return int(phash, 16) in (0, 2 ** 64 - 1)


def near_duplicate_distance():
    return int(getattr(settings, "AI_NEAR_DUPLICATE_DISTANCE", DEFAULT_NEAR_DUPLICATE_DISTANCE))


def find_duplicates(file_sha256, perceptual_hash, exclude_identity_id=None):
    """
    Returns (exact_matches, near_matches).
      exact_matches: ArtworkIdentity rows with the identical file fingerprint.
      near_matches:  [(ArtworkIdentity, distance), ...] closest first.
    Scans every registered hash in Python, which is fine for tens of thousands of
    artworks; revisit if the catalogue grows far beyond that.
    """
    candidates = ArtworkIdentity.objects.all()
    if exclude_identity_id:
        candidates = candidates.exclude(pk=exclude_identity_id)

    exact = list(candidates.filter(file_sha256=file_sha256).select_related("artwork"))
    exact_ids = {identity.pk for identity in exact}

    near = []
    if perceptual_hash and not is_low_information(perceptual_hash):
        limit = near_duplicate_distance()
        for pk, other in candidates.exclude(perceptual_hash="").values_list("pk", "perceptual_hash"):
            if pk in exact_ids or is_low_information(other):
                continue
            distance = hamming(perceptual_hash, other)
            if distance <= limit:
                near.append((pk, distance))
        near.sort(key=lambda pair: pair[1])
        found = ArtworkIdentity.objects.select_related("artwork").in_bulk([pk for pk, _ in near])
        near = [(found[pk], distance) for pk, distance in near]
    return exact, near