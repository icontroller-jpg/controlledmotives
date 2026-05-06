"""
profiles/task.py
Ingestion job: fetch works from Cleveland Museum of Art + MET
filtered by specific art categories matching the gallery UI.
"""

import json
import os
import threading
import time
from pathlib import Path
from typing import Optional

import boto3
import requests
from django.conf import settings
from dotenv import load_dotenv

load_dotenv()

CATALOGUE_PATH = Path(settings.BASE_DIR) / "catalogue.json"

# ── Category mapping: CMA type → our UI category ─────────────────────────────
CATEGORY_MAP = {
    "Painting":              "Paintings",
    "Oil Painting":          "Paintings",
    "Watercolor":            "Paintings",
    "Gouache":               "Paintings",
    "Photograph":            "Photography",
    "Photography":           "Photography",
    "Drawing":               "Drawing",
    "Pastel":                "Drawing",
    "Charcoal":              "Drawing",
    "Sketch":                "Drawing",
    "Print":                 "Abstract",
    "Woodblock Print":       "Abstract",
    "Lithograph":            "Abstract",
    "Etching":               "Abstract",
    "Textile":               "Fashion",
    "Costume":               "Fashion",
    "Fashion":               "Fashion",
    "Jewelry":               "Fashion",
    "Lace":                  "Fashion",
    "Embroidery":            "Fashion",
    "Sculpture":             "Sculpture",
    "Relief":                "Sculpture",
    "Bronze":                "Sculpture",
    "Ceramic":               "Sculpture",
    "Digital":               "Digital",
    "Video":                 "Digital",
    "New Media":             "Digital",
}

# CMA types to fetch — mapped to our categories
CMA_TYPES = list(CATEGORY_MAP.keys())

TARGET_PER_CATEGORY = 130   # 130 × 7 categories ≈ 910 from CMA
MET_TARGET          = 100
PAGE_SIZE           = 100
PRESIGN_TTL         = 604800  # 7 days

_JOB: dict = {
    "running":  False,
    "done":     0,
    "total":    0,
    "errors":   0,
    "started":  None,
    "finished": None,
}
_JOB_LOCK = threading.Lock()


# ─── Catalogue I/O ────────────────────────────────────────────────────────────

def load_catalogue() -> list:
    if CATALOGUE_PATH.exists():
        try:
            return json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []

def save_catalogue(items: list):
    CATALOGUE_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ─── B2 helpers ───────────────────────────────────────────────────────────────

def _b2_client():
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get('AWS_S3_ENDPOINT_URL', settings.AWS_S3_ENDPOINT_URL),
        aws_access_key_id=os.environ.get('AWS_ACCESS_KEY_ID', settings.AWS_ACCESS_KEY_ID),
        aws_secret_access_key=os.environ.get('AWS_SECRET_ACCESS_KEY', settings.AWS_SECRET_ACCESS_KEY),
        region_name=os.environ.get('AWS_S3_REGION_NAME', settings.AWS_S3_REGION_NAME),
    )

def _upload_to_b2(b2, image_bytes: bytes, key: str) -> str:
    b2.put_object(
        Bucket=settings.AWS_STORAGE_BUCKET_NAME,
        Key=key,
        Body=image_bytes,
        ContentType="image/jpeg",
    )
    return b2.generate_presigned_url(
        'get_object',
        Params={'Bucket': settings.AWS_STORAGE_BUCKET_NAME, 'Key': key},
        ExpiresIn=PRESIGN_TTL,
    )


# ─── Image downloading ────────────────────────────────────────────────────────

def _download_image(url: str) -> Optional[bytes]:
    try:
        r = requests.get(url, timeout=30, headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        })
        if r.status_code == 200 and len(r.content) > 10_000:
            return r.content
    except Exception:
        pass
    return None


# ─── Mirror to B2 ─────────────────────────────────────────────────────────────

def _mirror_b2(b2, artwork: dict) -> dict:
    if artwork.get("b2"):
        return artwork

    image_bytes = _download_image(artwork["image_url"])
    if image_bytes:
        key = f"artworks/{artwork['id']}.jpg"
        try:
            url = _upload_to_b2(b2, image_bytes, key)
            return {**artwork, "image_url": url, "b2": True}
        except Exception as e:
            print(f"[b2] upload failed for {artwork['id']}: {e}")

    return artwork


# ─── Cleveland Museum of Art ──────────────────────────────────────────────────

def _cma_page(session: requests.Session, skip: int, art_type: str) -> list:
    try:
        r = session.get(
            "https://openaccess-api.clevelandart.org/api/artworks/",
            params={
                "has_image": 1,
                "cc0":       1,
                "type":      art_type,
                "limit":     PAGE_SIZE,
                "skip":      skip,
            },
            timeout=20,
        )
        return r.json().get("data", [])
    except Exception:
        return []

def _cma_to_artwork(item: dict, ui_category: str) -> Optional[dict]:
    images = item.get("images") or {}
    img    = images.get("web") or images.get("print") or {}
    url    = img.get("url")
    if not url:
        return None
    creators = item.get("creators") or []
    artist   = creators[0].get("description") if creators else "Unknown Artist"
    return {
        "id":        f"cma_{item['id']}",
        "title":     item.get("title") or "Untitled",
        "artist":    artist or "Unknown Artist",
        "date":      item.get("creation_date") or "",
        "medium":    item.get("technique") or "",
        "category":  ui_category,
        "image_url": url,
        "thumbnail": "",
        "source":    "cma",
        "price":     None,
        "b2":        False,
    }


# ─── MET fetchers ─────────────────────────────────────────────────────────────

MET_CATEGORY_QUERIES = {
    "Paintings":    "painting",
    "Photography":  "photograph",
    "Drawing":      "drawing",
    "Abstract":     "print",
    "Fashion":      "textile costume",
    "Sculpture":    "sculpture",
}

def _met_ids(session: requests.Session, query: str, n: int) -> list:
    try:
        r = session.get(
            "https://collectionapi.metmuseum.org/public/collection/v1/search",
            params={"hasImages": "true", "isPublicDomain": "true", "q": query},
            timeout=20,
        )
        return (r.json().get("objectIDs") or [])[:n]
    except Exception:
        return []

def _met_object(session: requests.Session, obj_id: int, ui_category: str) -> Optional[dict]:
    try:
        r = session.get(
            f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{obj_id}",
            timeout=15,
        )
        item = r.json()
        if not item.get("primaryImageSmall"):
            return None
        return {
            "id":        f"met_{item['objectID']}",
            "title":     item.get("title") or "Untitled",
            "artist":    item.get("artistDisplayName") or "Unknown Artist",
            "date":      item.get("objectDate") or "",
            "medium":    item.get("medium") or "",
            "category":  ui_category,
            "image_url": item["primaryImageSmall"],
            "thumbnail": "",
            "source":    "met",
            "price":     None,
            "b2":        False,
        }
    except Exception:
        return None


# ─── Main ingestion ───────────────────────────────────────────────────────────

def run_ingestion():
    global _JOB

    # Group CMA types by UI category
    ui_categories = {}
    for cma_type, ui_cat in CATEGORY_MAP.items():
        ui_categories.setdefault(ui_cat, []).append(cma_type)

    total = TARGET_PER_CATEGORY * len(ui_categories) + MET_TARGET
    with _JOB_LOCK:
        if _JOB["running"]:
            print("[ingest] already running")
            return
        _JOB = {
            "running":  True,
            "done":     0,
            "total":    total,
            "errors":   0,
            "started":  time.time(),
            "finished": None,
        }

    print("[ingest] starting...")
    results = []
    seen_ids = set()
    b2      = _b2_client()
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
    })

    try:
        # ── CMA by category ───────────────────────────────────────────────────
        for ui_cat, cma_types in ui_categories.items():
            collected = 0
            for cma_type in cma_types:
                if collected >= TARGET_PER_CATEGORY:
                    break
                skip = 0
                while collected < TARGET_PER_CATEGORY:
                    raw_items = _cma_page(session, skip, cma_type)
                    if not raw_items:
                        break
                    for raw in raw_items:
                        if collected >= TARGET_PER_CATEGORY:
                            break
                        artwork = _cma_to_artwork(raw, ui_cat)
                        if not artwork or artwork["id"] in seen_ids:
                            continue
                        artwork = _mirror_b2(b2, artwork)
                        results.append(artwork)
                        seen_ids.add(artwork["id"])
                        collected += 1
                        _JOB["done"] += 1
                        print(f"[ingest] {ui_cat} {collected}/{TARGET_PER_CATEGORY} — {artwork['id']}")
                    skip += PAGE_SIZE
                    time.sleep(0.1)

        # ── MET by category ───────────────────────────────────────────────────
        met_per_cat = MET_TARGET // len(MET_CATEGORY_QUERIES)
        for ui_cat, query in MET_CATEGORY_QUERIES.items():
            met_ids  = _met_ids(session, query, met_per_cat * 3)
            collected = 0
            for oid in met_ids:
                if collected >= met_per_cat:
                    break
                obj = _met_object(session, oid, ui_cat)
                if not obj or obj["id"] in seen_ids:
                    _JOB["errors"] += 1
                    continue
                obj = _mirror_b2(b2, obj)
                results.append(obj)
                seen_ids.add(obj["id"])
                collected += 1
                _JOB["done"] += 1
                print(f"[ingest] MET {ui_cat} {collected}/{met_per_cat} — {obj['id']}")
            time.sleep(0.1)

        save_catalogue(results)
        print(f"[ingest] done — {len(results)} works saved")

    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"[ingest] fatal error: {exc}")
    finally:
        with _JOB_LOCK:
            _JOB["running"]  = False
            _JOB["finished"] = time.time()


def start_ingestion_thread():
    threading.Thread(target=run_ingestion, daemon=True).start()