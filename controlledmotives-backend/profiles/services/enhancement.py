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

from PIL import Image, ImageFilter, ImageEnhance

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
    Default, dependency-light backend. A mild sharpen + contrast lift --
    enough to handle "this thumbnail looked soft" without pulling in a
    multi-gigabyte ML model. This is what actually runs unless
    ENABLE_SUPER_RESOLUTION=true AND the real-esrgan backend imports
    successfully.
    """
    name = 'pillow-unsharp-mask'
    version = '1.0'

    def enhance(self, image_bytes: bytes) -> EnhancementResult:
        try:
            img = Image.open(io.BytesIO(image_bytes)).convert('RGB')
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
