#!/usr/bin/env python
"""
Fetch the public API responses and store them on Cloudinary as permanent JSON
snapshots (https://res.cloudinary.com/<cloud>/raw/upload/snapshots/<name>.json).

The frontend reads these when the backend is cold, so the site always has
something to show. Run on a schedule by GitHub Actions (also keeps Render awake).

A snapshot is only overwritten by a VALID response, so a failed or empty fetch
never destroys the last good backup.

Env: CLOUDINARY_URL
"""
import io
import json
import os
import sys
import time
import urllib.request

import cloudinary
import cloudinary.uploader

API = os.environ.get('API_BASE', 'https://api.controlledmotives.com')

# name -> (path, validator)
TARGETS = {
    # home feed (Home.jsx -> api.getArtworks()): list, or {results: [...]}
    'artworks': (
        '/api/artworks/',
        lambda d: len(d) > 0 if isinstance(d, list)
        else isinstance(d, dict) and len(d.get('results') or []) > 0,
    ),
    'catalogue-default': (
        '/api/catalogue/?page=1&per_page=24&category=All&q=',
        lambda d: isinstance(d, dict) and len(d.get('items') or []) > 0,
    ),
    'stories': ('/api/stories/public/', lambda d: isinstance(d, (dict, list)) and len(d) > 0),
}


def fetch(path, attempts=3, timeout=180):
    """Cold Render can take minutes to answer, so wait patiently."""
    url = API + path
    last = None
    for i in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': 'controlledmotives-snapshot/1.0',
                'Accept': 'application/json',
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.status != 200:
                    raise RuntimeError(f'HTTP {r.status}')
                return r.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            print(f'  attempt {i} failed: {exc}', file=sys.stderr)
            time.sleep(5 * i)
    raise last


def main():
    if not os.environ.get('CLOUDINARY_URL'):
        sys.exit('Missing CLOUDINARY_URL')
    cloudinary.config(secure=True)
    failures = 0
    for name, (path, valid) in TARGETS.items():
        print(f'{name}: {path}')
        try:
            body = fetch(path)
            data = json.loads(body)
            if not valid(data):
                raise ValueError('response failed validation; keeping previous snapshot')
            res = cloudinary.uploader.upload(
                io.BytesIO(body),
                public_id=f'snapshots/{name}.json',
                resource_type='raw',
                overwrite=True,
                invalidate=True,
            )
            print(f'  ok {len(body)} bytes -> {res["secure_url"]}')
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f'  SKIPPED {name}: {exc}', file=sys.stderr)
    sys.exit(1 if failures == len(TARGETS) else 0)


if __name__ == '__main__':
    main()