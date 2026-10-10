#!/usr/bin/env python
"""
Copy every object in the Backblaze B2 bucket to Cloudinary, without
downloading anything to your machine: Cloudinary fetches each file itself from
a short-lived signed B2 URL.

Safe to re-run: finished keys are logged to a manifest file and skipped, and
Cloudinary is told never to overwrite an existing public_id.

Naming convention (the Django storage class relies on this):
    B2 key                      Cloudinary public_id            resource_type
    stories/demo_chloe.jpg  ->  stories/demo_chloe              image
    stories/clip.mp4        ->  stories/clip                    video
    docs/file.pdf           ->  docs/file.pdf  (extension kept)  raw
The B2 key itself is what Django already stores in the database, so no
database change is needed.

Setup:
    pip install boto3 cloudinary
    set AWS_ACCESS_KEY_ID=...            (same B2 key your Django app uses)
    set AWS_SECRET_ACCESS_KEY=...
    set CLOUDINARY_URL=cloudinary://<api_key>:<api_secret>@<cloud_name>

Run (Windows cmd; use export on bash):
    python migrate_b2_to_cloudinary.py --dry-run
    python migrate_b2_to_cloudinary.py --prefix stories/       # try one folder
    python migrate_b2_to_cloudinary.py                         # everything
"""
import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import boto3
import cloudinary
import cloudinary.uploader
from botocore.config import Config

BUCKET = 'controlledmotives'
ENDPOINT = 'https://s3.us-east-005.backblazeb2.com'
REGION = 'us-east-005'

IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.avif', '.bmp', '.tif', '.tiff', '.heic', '.svg'}
VIDEO_EXT = {'.mp4', '.mov', '.webm', '.m4v', '.avi', '.mkv', '.mp3', '.wav', '.m4a', '.ogg'}

lock = threading.Lock()


def classify(key):
    """Return (resource_type, public_id) for a B2 key."""
    root, ext = os.path.splitext(key)
    ext = ext.lower()
    if ext in IMAGE_EXT:
        return 'image', root
    if ext in VIDEO_EXT:          # Cloudinary stores audio under "video"
        return 'video', root
    return 'raw', key             # raw assets keep their extension


def load_done(path):
    done = set()
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if line:
                    done.add(json.loads(line)['key'])
    return done


def list_keys(s3, prefix):
    paginator = s3.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=BUCKET, Prefix=prefix):
        for obj in page.get('Contents', []):
            if obj['Key'].endswith('/'):
                continue
            yield obj['Key'], obj['Size']


def copy_one(s3, key, retries=4):
    resource_type, public_id = classify(key)
    url = s3.generate_presigned_url(
        'get_object',
        Params={'Bucket': BUCKET, 'Key': key},
        ExpiresIn=3600,
    )
    delay = 2
    for attempt in range(1, retries + 1):
        try:
            res = cloudinary.uploader.upload(
                url,
                public_id=public_id,
                resource_type=resource_type,
                overwrite=False,
                unique_filename=False,
                use_filename=False,
                timeout=300,
            )
            return {
                'key': key,
                'public_id': res.get('public_id'),
                'resource_type': res.get('resource_type'),
                'existing': bool(res.get('existing')),
                'bytes': res.get('bytes'),
            }
        except Exception as exc:  # noqa: BLE001
            if attempt == retries:
                raise
            time.sleep(delay)
            delay *= 2
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prefix', default='', help='only keys starting with this, e.g. stories/')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--manifest', default='cloudinary_migration.jsonl')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    for var in ('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY'):
        if not os.environ.get(var):
            sys.exit(f'Missing environment variable {var}')
    if not os.environ.get('CLOUDINARY_URL'):
        sys.exit('Missing environment variable CLOUDINARY_URL')

    cloudinary.config(secure=True)
    s3 = boto3.client(
        's3',
        endpoint_url=ENDPOINT,
        region_name=REGION,
        config=Config(signature_version='s3v4', s3={'addressing_style': 'path'}),
    )

    done = load_done(args.manifest)
    todo, total_bytes, by_type = [], 0, {}
    for key, size in list_keys(s3, args.prefix):
        if key in done:
            continue
        todo.append(key)
        total_bytes += size
        rt = classify(key)[0]
        by_type[rt] = by_type.get(rt, 0) + 1

    print(f'{len(todo)} files to copy ({total_bytes / 1_048_576:.1f} MB) {by_type}; '
          f'{len(done)} already done.')
    if args.dry_run or not todo:
        for key in todo[:20]:
            print('  ', key, '->', classify(key))
        if len(todo) > 20:
            print(f'   ... and {len(todo) - 20} more')
        return

    ok = failed = existing = 0
    with open(args.manifest, 'a', encoding='utf-8') as manifest, \
            ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(copy_one, s3, key): key for key in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            key = futures[fut]
            try:
                result = fut.result()
                with lock:
                    manifest.write(json.dumps(result) + '\n')
                    manifest.flush()
                ok += 1
                existing += 1 if result['existing'] else 0
                print(f'[{i}/{len(todo)}] ok   {key}' + ('  (already existed)' if result['existing'] else ''))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print(f'[{i}/{len(todo)}] FAIL {key}: {exc}', file=sys.stderr)

    print(f'\nDone. copied={ok} (of which already existed={existing}) failed={failed}')
    if failed:
        print('Re-run the same command to retry the failures.')


if __name__ == '__main__':
    main()