"""
artwork_intelligence/physical.py

Two independent ways to tie a physical artwork to its ledger identity.

1. NFC (NXP NTAG 424 DNA "Secure Unique NFC" messages).
   The chip is set up to open  <verify page>?e=<32 hex>&c=<16 hex>  on every tap, where
     e = AES-128-CBC(meta key, [0xC7, UID(7), read counter(3, little-endian), padding])
     c = the chip's CMAC over that read, using a key only the chip and we know.
   The counter goes up on every read, so a link copied from an earlier tap can be recognised and refused. This follows
   NXP application note AN12196 and is tested against NXP's own published sample (see tests_physical.py).
   Keys are derived from one master secret (settings.ARTWORK_TAG_MASTER_KEY) so we never store a per-chip key.

2. Surface fingerprint.
   A macro photo of a marked area is reduced to a texture signature (high-pass, normalised). A later photo is matched by
   cross-correlation over a few scales and the four right-angle rotations. It is supporting evidence only: it cannot
   tell the real work from a high-quality print of the same area, and it depends on lighting and focus.
"""
import hashlib
import hmac
import io

import numpy as np
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.cmac import CMAC
from django.conf import settings
from PIL import Image, ImageFilter, ImageOps


class NotConfigured(Exception):
    """ARTWORK_TAG_MASTER_KEY is missing or too short."""


# --------------------------------------------------------------------------- #
#  NFC
# --------------------------------------------------------------------------- #

def _master():
    raw = getattr(settings, "ARTWORK_TAG_MASTER_KEY", "") or ""
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        key = b""
    if len(key) < 32:
        raise NotConfigured("Set ARTWORK_TAG_MASTER_KEY to at least 64 hex characters (32 random bytes).")
    return key


def meta_key():
    """Key the chip uses to encrypt its UID and counter (NTAG 424 key slot 2). Same for every chip."""
    return hmac.new(_master(), b"cm-nfc-meta-v1", hashlib.sha256).digest()[:16]


def file_key(uid_hex):
    """Key the chip uses to sign its reads (NTAG 424 key slot 3). Different for every chip."""
    return hmac.new(_master(), b"cm-nfc-mac-v1|" + bytes.fromhex(uid_hex), hashlib.sha256).digest()[:16]


def _cmac(key, data):
    c = CMAC(algorithms.AES(key))
    c.update(data)
    return c.finalize()


def sun_mac(file_key_bytes, uid, ctr_le):
    """The 8-byte truncated CMAC the chip appends (AN12196: session key from SV2, empty MAC input, odd bytes kept)."""
    sv2 = bytes.fromhex("3CC300010080") + uid + ctr_le
    session = _cmac(file_key_bytes, sv2)
    full = _cmac(session, b"")
    return bytes(full[i] for i in range(1, 16, 2))


def check_sun(meta_key_bytes, e_hex, c_hex, key_for_uid):
    """Return (uid_hex, counter) for a genuine read, or None. `key_for_uid(uid_hex)` gives that chip's signing key."""
    try:
        e, c = bytes.fromhex(e_hex), bytes.fromhex(c_hex)
    except (ValueError, TypeError):
        return None
    if len(e) != 16 or len(c) != 8:
        return None
    plain = Cipher(algorithms.AES(meta_key_bytes), modes.CBC(bytes(16))).decryptor().update(e)
    if plain[0] != 0xC7:  # UID and counter mirrored, 7-byte UID
        return None
    uid, ctr_le = plain[1:8], plain[8:11]
    expected = sun_mac(key_for_uid(uid.hex().upper()), uid, ctr_le)
    if not hmac.compare_digest(expected, c):
        return None
    return uid.hex().upper(), int.from_bytes(ctr_le, "little")


def verify_tap(e_hex, c_hex):
    return check_sun(meta_key(), e_hex, c_hex, file_key)


def url_plan(base_url):
    """What to program into a chip: the NDEF URL and the offsets NXP's tools ask for (counted from the start of the file)."""
    if not base_url.startswith("https://"):
        raise ValueError("The verify URL must start with https://")
    rest = base_url[len("https://"):]
    sep = "&" if "?" in rest else "?"
    prefix = f"{rest}{sep}e="
    e_off = 2 + 4 + 1 + len(prefix)           # NLEN(2) + record header(4) + URI code(1) + text before the value
    c_prefix = prefix + "0" * 32 + "&c="
    c_off = 2 + 4 + 1 + len(c_prefix)
    return {"url": f"https://{c_prefix}{'0' * 16}", "picc_data_offset": e_off, "mac_offset": c_off,
            "mac_input_offset": c_off}


# --------------------------------------------------------------------------- #
#  Surface fingerprint
# --------------------------------------------------------------------------- #

SIDE = 384
TEMPLATE = 256
MAX_PIXELS = 40_000_000


def _prepare(data):
    """Bytes of a photo -> zero-mean, unit-variance high-pass SIDE x SIDE float array."""
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img).convert("L")
    w, h = img.size
    s = min(w, h)
    img = img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)).resize((SIDE, SIDE), Image.LANCZOS)
    return _highpass(np.asarray(img, dtype=np.float32), img)


def _highpass(arr, img):
    blur = np.asarray(img.filter(ImageFilter.GaussianBlur(SIDE / 64)), dtype=np.float32)
    hp = arr - blur
    sd = hp.std()
    if sd < 1e-3:
        raise ValueError("That photo has no texture to read. Retake it closer and in even light.")
    return (hp - hp.mean()) / sd


def make_descriptor(data):
    """Texture signature of a reference photo: the centre TEMPLATE x TEMPLATE block, as int8 (value*32)."""
    a = _prepare(data)
    o = (SIDE - TEMPLATE) // 2
    t = a[o:o + TEMPLATE, o:o + TEMPLATE]
    t = (t - t.mean()) / (t.std() + 1e-6)
    return np.clip(np.rint(t * 32), -127, 127).astype(np.int8).tobytes()


def _template(descriptor):
    t = np.frombuffer(bytes(descriptor), dtype=np.int8).astype(np.float32).reshape(TEMPLATE, TEMPLATE) / 32.0
    return (t - t.mean()) / (t.std() + 1e-6)


def _peak(query, template):
    """Highest normalised correlation of `template` anywhere inside `query` (both zero-mean)."""
    n = query.shape[0]
    pad = np.zeros_like(query)
    pad[:TEMPLATE, :TEMPLATE] = template
    corr = np.fft.irfft2(np.fft.rfft2(query) * np.conj(np.fft.rfft2(pad)), s=query.shape)
    # Only positions where the template lies fully inside the photo are valid.
    valid = corr[: n - TEMPLATE + 1, : n - TEMPLATE + 1]
    return float(valid.max() / (TEMPLATE * TEMPLATE))


def match_score(data, descriptor):
    """Best similarity (about -1..1; unrelated textures sit near 0).

    Searches a coarse grid of scales and rotations, then refines around the best cell, so a photo that falls between
    grid steps is not penalised.
    """
    t = _template(descriptor)
    base = Image.open(io.BytesIO(data))
    base = ImageOps.exif_transpose(base).convert("L")
    w, h = base.size
    s = min(w, h)
    base = base.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))

    def field(zoom):
        side = max(TEMPLATE + 8, int(SIDE * zoom))
        scaled = base.resize((side, side), Image.LANCZOS)
        arr = np.asarray(scaled, dtype=np.float32)
        if arr.std() < 1e-3:
            raise ValueError("That photo has no texture to read. Retake it closer and in even light.")
        hp = arr - np.asarray(scaled.filter(ImageFilter.GaussianBlur(side / 64)), dtype=np.float32)
        return (hp - hp.mean()) / (hp.std() + 1e-6)

    def score(hp, k, deg):
        rot = np.rot90(hp, k).copy()
        if deg:
            rot = np.asarray(Image.fromarray(rot, mode="F").rotate(deg, resample=Image.BILINEAR), dtype=np.float32)
        return _peak(rot, t)

    best, where = -1.0, (1.0, 0, 0)
    for zoom in (0.85, 0.93, 1.0, 1.08, 1.18):
        hp = field(zoom)
        for k in range(4):
            for deg in (0, -9, -6, -3, 3, 6, 9):
                v = score(hp, k, deg)
                if v > best:
                    best, where = v, (zoom, k, deg)
    zoom0, k0, deg0 = where
    if best > INCONCLUSIVE * 0.6:  # only worth refining when there is something to refine
        for zoom in (zoom0 * 0.97, zoom0, zoom0 * 1.03):
            hp = field(zoom)
            for deg in (deg0 - 1.5, deg0, deg0 + 1.5):
                best = max(best, score(hp, k0, deg))
    return best


# Bands were set from synthetic tests (same texture re-photographed vs different textures). They are a guide, not a ruling.
CONSISTENT = 0.40
INCONCLUSIVE = 0.22


def verdict(score):
    if score >= CONSISTENT:
        return "consistent"
    if score >= INCONCLUSIVE:
        return "inconclusive"
    return "no_match"


# --------------------------------------------------------------------------- #
#  Combining the two checks
# --------------------------------------------------------------------------- #

def combine(chip_ok, surface):
    """Overall reading from a verified fresh chip tap (True/False) and the surface verdict.

    The chip carries the weight because it cannot be copied; the surface can only confirm or contradict it. A partial
    surface match is lifted by a genuine chip, and a clear mismatch against a genuine chip is flagged as a conflict
    (the chip may have been moved to another work), never averaged away.
    """
    table = {
        (True, "consistent"): ("strong", "Strong match", "A genuine chip tap and a matching surface agree."),
        (True, "inconclusive"): ("likely", "Likely the registered artwork",
                                 "The chip is genuine and the surface is a partial match. Retake the photo for a firmer result."),
        (True, "no_match"): ("conflict", "Conflict: do not rely on this yet",
                             "The chip is genuine but the surface does not match. The chip may have been moved to another work. Ask the seller to explain."),
        (False, "consistent"): ("supporting", "Surface matches, no chip check",
                                "The surface resembles the record, but without a chip tap this is supporting evidence only."),
        (False, "inconclusive"): ("weak", "Not enough to say", "A partial surface match with no chip tap. Tap the chip or retake the photo."),
        (False, "no_match"): ("against", "Does not match the record", "The surface does not match and there is no chip tap to explain it."),
    }
    return dict(zip(("level", "label", "text"), table[(bool(chip_ok), surface)]))