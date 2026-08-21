"""
profiles/services/quality.py

Lightweight, dependency-minimal image quality analysis. This module
deliberately does NOT attempt to infer whether an image is AI-generated
-- see provenance_service.py's module docstring and spec item 5/16.
These are purely technical signals used to decide whether generating a
platform display derivative is worth doing.
"""
from PIL import Image, ImageFilter
import numpy as np


def analyze_quality(file_obj):
    file_obj.seek(0)
    img = Image.open(file_obj).convert('L')  # grayscale for these metrics
    arr_u8 = np.asarray(img)          # uint8, mode-safe for PIL round-trips
    arr = arr_u8.astype(np.float32)   # float32, for the numpy math below
    file_obj.seek(0)

    width, height = img.size

    # Sharpness/blur proxy: variance of an edge-detected version of the
    # image. Low variance -> few strong edges -> likely blurry. This is
    # a heuristic for "would upscaling/sharpening help", not a forensic
    # signal -- never treat it as evidence of anything about how the
    # artwork was made.
    edges = np.array(Image.fromarray(arr_u8).filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    sharpness_score = float(edges.var())

    # Exposure
    mean_brightness = float(arr.mean())
    brightness_std = float(arr.std())

    # Noise proxy: high-frequency residual after a light blur.
    blurred = np.array(Image.fromarray(arr_u8).filter(ImageFilter.GaussianBlur(radius=2)), dtype=np.float32)
    noise_score = float(np.abs(arr - blurred).mean())

    resolution_px = width * height
    low_resolution = resolution_px < (1000 * 1000)  # under ~1MP
    low_sharpness = sharpness_score < 80  # empirical threshold -- tune against real corpus
    poor_exposure = mean_brightness < 25 or mean_brightness > 230 or brightness_std < 10

    needs_enhancement = low_resolution or low_sharpness

    return {
        'width': width,
        'height': height,
        'resolution_px': resolution_px,
        'sharpness_score': round(sharpness_score, 2),
        'noise_score': round(noise_score, 2),
        'mean_brightness': round(mean_brightness, 2),
        'brightness_std': round(brightness_std, 2),
        'low_resolution': low_resolution,
        'low_sharpness': low_sharpness,
        'poor_exposure': poor_exposure,
        'needs_enhancement': needs_enhancement,
    }