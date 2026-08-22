"""
profiles/services/enhancement.py

Modular platform-enhancement layer (spec items 3, 6, 16). Nothing here
ever touches the artist's original file -- every backend returns a new
derivative that the pipeline stores separately (AssetProvenance.
enhanced_image). Swap ENABLE_SUPER_RESOLUTION / the backend classes
below to change what runs without touching pipeline.py or the models.
"""
import io
import os
import logging
from dataclasses import dataclass
from typing import Optional

from PIL import Image, ImageFilter, ImageEnhance, ImageOps, ImageStat

logger = logging.getLogger(__name__)


@dataclass
class EnhancementResult:
    success: bool
    image_bytes: Optional[bytes] = None
    content_type: str = 'image/jpeg'
    model_name: str = ''
    model_version: str = ''
    scale: Optional[float] = None
    method: str = 'none'
    error: Optional[str] = None


class BaseEnhancer:
    """Interface every enhancement backend implements."""
    name = 'base'
    version = '0'

    def enhance(self, image_bytes: bytes) -> EnhancementResult:
        raise NotImplementedError


class UnsharpMaskEnhancer(BaseEnhancer):
    """
    Default, dependency-light backend. Now handles both of the common
    cases quality.py flags:

    - poor_exposure (too dark/bright, or flat/low-contrast) -- corrected
      with a gamma adjustment (computed from the image's own mean
      brightness) followed by a mild autocontrast stretch.
    - low_sharpness -- corrected with an unsharp mask, as before.

    Both corrections run unconditionally on whatever image is handed
    in; there is no dependency on quality.py's specific thresholds
    here, so this stays correct even if those thresholds are tuned
    later. Still no multi-gigabyte ML model -- this is what actually
    runs unless ENABLE_SUPER_RESOLUTION=true AND the real-esrgan
    backend imports successfully.
    """
    name = 'pillow-unsharp-mask'
    version = '2.0'

    # Target midpoint for mean brightness on a 0-255 scale. Images
    # measured well below/above this get a gamma correction pulling
    # them back toward it; images already close to it are left alone
    # (gamma stays ~1.0, i.e. a no-op).
    _TARGET_MEAN_BRIGHTNESS = 128.0
    # Gamma correction is capped so a single pass can't overshoot into
    # a blown-out or crushed result on an extreme input.
    _MIN_GAMMA = 0.5
    _MAX_GAMMA = 2.0

    def _correct_exposure(self, img: Image.Image) -> Image.Image:
        grayscale = img.convert('L')
        mean_brightness = ImageStat.Stat(grayscale).mean[0]

        if mean_brightness <= 0 or mean_brightness >= 255:
            # Degenerate (pure black/white) image -- nothing a gamma
            # curve can recover.
            gamma = 1.0
        else:
            # Solve for the gamma that maps the image's current mean
            # brightness to the target midpoint: target = 255 * (mean/255)^gamma
            import math
            gamma = math.log(self._TARGET_MEAN_BRIGHTNESS / 255.0) / math.log(mean_brightness / 255.0)
            gamma = max(self._MIN_GAMMA, min(self._MAX_GAMMA, gamma))

        if abs(gamma - 1.0) > 0.02:
            lut = [min(255, max(0, int((v / 255.0) ** (1.0 / gamma) * 255.0))) for v in range(256)]
            img = img.point(lut * len(img.getbands()))

        # Mild autocontrast to stretch a flat/low-contrast histogram --
        # cutoff clips a small percentile of outlier pixels on each end
        # so a few stray bright/dark specks don't dominate the stretch.
        img = ImageOps.autocontrast(img, cutoff=1)
        return img

    def enhance(self, image_bytes: bytes) -> EnhancementResult:
        try:
            img = Image.open(io.BytesIO(image_bytes)).convert('RGB')

            img = self._correct_exposure(img)

            img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=3))
            img = ImageEnhance.Contrast(img).enhance(1.05)

            out = io.BytesIO()
            img.save(out, format='JPEG', quality=92)
            return EnhancementResult(
                success=True,
                image_bytes=out.getvalue(),
                content_type='image/jpeg',
                model_name=self.name,
                model_version=self.version,
                scale=1.0,
                method='sharpen',
            )
        except Exception as e:
            logger.exception("UnsharpMaskEnhancer failed")
            return EnhancementResult(success=False, error=str(e))


class RealESRGANEnhancer(BaseEnhancer):
    """
    Optional super-resolution backend. Heavy deps (`realesrgan`,
    `basicsr`, `torch`) are only imported at call time, so a deployment
    that hasn't installed them never fails to boot -- get_enhancer()
    just falls back to UnsharpMaskEnhancer.
    """
    name = 'realesrgan'
    version = os.environ.get('REALESRGAN_MODEL_VERSION', 'x4plus')

    def enhance(self, image_bytes: bytes) -> EnhancementResult:
        try:
            from realesrgan import RealESRGANer  # noqa: heavy optional dep
            from basicsr.archs.rrdbnet_arch import RRDBNet
        except ImportError as e:
            return EnhancementResult(success=False, error=f"realesrgan not installed: {e}")

        try:
            scale = 4
            model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32, scale=scale)
            upsampler = RealESRGANer(
                scale=scale,
                model_path=os.environ.get('REALESRGAN_MODEL_PATH', 'weights/RealESRGAN_x4plus.pth'),
                model=model,
                tile=int(os.environ.get('REALESRGAN_TILE', 400)),
                half=os.environ.get('REALESRGAN_HALF', 'false').lower() == 'true',
            )
            import numpy as np
            img = Image.open(io.BytesIO(image_bytes)).convert('RGB')
            arr = np.array(img)[:, :, ::-1]  # RGB -> BGR
            output, _ = upsampler.enhance(arr, outscale=scale)
            out_img = Image.fromarray(output[:, :, ::-1])  # BGR -> RGB
            out = io.BytesIO()
            out_img.save(out, format='JPEG', quality=95)
            return EnhancementResult(
                success=True,
                image_bytes=out.getvalue(),
                content_type='image/jpeg',
                model_name=self.name,
                model_version=self.version,
                scale=float(scale),
                method='super_resolution',
            )
        except Exception as e:
            logger.exception("RealESRGANEnhancer failed")
            return EnhancementResult(success=False, error=str(e))


def get_enhancer() -> BaseEnhancer:
    """
    Backend selection point. Real-ESRGAN only runs if explicitly
    enabled AND its dependencies actually import -- otherwise silently
    falls back to the lightweight default rather than failing the
    pipeline (spec item 6: "handle model failures gracefully and fall
    back to the original/previous derivative").
    """
    if os.environ.get('ENABLE_SUPER_RESOLUTION', 'false').lower() == 'true':
        try:
            import realesrgan  # noqa
            return RealESRGANEnhancer()
        except ImportError:
            logger.warning("ENABLE_SUPER_RESOLUTION=true but realesrgan is not installed; falling back to UnsharpMaskEnhancer.")
    return UnsharpMaskEnhancer()


def run_enhancement(image_bytes: bytes) -> EnhancementResult:
    """
    Entry point used by the pipeline. Any backend exception is caught
    inside enhance() and returned as a failed EnhancementResult -- the
    pipeline falls back to the original/previous derivative on failure
    and never crashes or blocks the upload.
    """
    backend = get_enhancer()
    return backend.enhance(image_bytes)