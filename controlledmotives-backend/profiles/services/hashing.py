"""
profiles/services/hashing.py

Original-asset integrity helpers: SHA-256 hashing plus dimension/size/
type extraction. Kept dependency-light (Pillow only) since this runs
inline as part of the async pipeline, once per upload.
"""
import hashlib
from PIL import Image


def sha256_of_file(file_obj):
    """Streams a Django File/UploadedFile in chunks and returns the hex
    SHA-256 digest, without loading the whole file into memory."""
    hasher = hashlib.sha256()
    file_obj.seek(0)
    if hasattr(file_obj, 'chunks'):
        for chunk in file_obj.chunks():
            hasher.update(chunk)
    else:
        for chunk in iter(lambda: file_obj.read(65536), b''):
            hasher.update(chunk)
    file_obj.seek(0)
    return hasher.hexdigest()


def extract_image_metadata(file_obj):
    """
    Returns (width, height, file_size, content_type) for an uploaded
    image. Uses Pillow's verify() first to reject corrupt or malicious
    files before trusting anything it reports (spec item 12: image
    decoding validation / malicious file protection). verify() leaves
    the file object unusable for further reads, so we re-open it
    afterwards to actually read width/height.
    """
    file_obj.seek(0, 2)
    file_size = file_obj.tell()
    file_obj.seek(0)

    try:
        img = Image.open(file_obj)
        img.verify()
    except Exception as e:
        raise ValueError(f"Uploaded file failed image validation: {e}")

    file_obj.seek(0)
    img = Image.open(file_obj)
    width, height = img.size
    content_type = (img.format or '').lower()
    file_obj.seek(0)

    return width, height, file_size, content_type
