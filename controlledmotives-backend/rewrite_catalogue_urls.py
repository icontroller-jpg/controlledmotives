#!/usr/bin/env python
"""
One-off: rewrite every Backblaze signed URL inside catalogue.json to its
permanent Cloudinary URL.

The files themselves were already copied by migrate_b2_to_cloudinary.py under
the same key, e.g.  artworks/cma_123.jpg  ->  public_id  artworks/cma_123

Run from the backend folder (where catalogue.json lives):
    python rewrite_catalogue_urls.py              # rewrite, keep catalogue.json.bak
    python rewrite_catalogue_urls.py --dry-run    # only report what would change
    python rewrite_catalogue_urls.py --file path/to/catalogue.json --cloud xzqmvsql
"""
import argparse
import json
import os
import re
import shutil
import sys
from urllib.parse import quote, unquote

IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.webp', '.avif', '.bmp', '.tif', '.tiff', '.heic'}
MAX_WIDTH = int(os.environ.get('CLOUDINARY_MAX_WIDTH', '1600'))

# path-style  https://s3.us-east-005.backblazeb2.com/controlledmotives/<key>?...
# vhost-style https://controlledmotives.s3.us-east-005.backblazeb2.com/<key>?...
B2_URL = re.compile(
    r'^https://(?:controlledmotives\.)?s3\.us-east-005\.backblazeb2\.com/'
    r'(?:controlledmotives/)?(?P<key>[^?#]+)(?:[?#].*)?$'
)


def to_cloudinary(url, cloud):
    m = B2_URL.match(url)
    if not m:
        return None
    key = unquote(m.group('key'))
    root, ext = os.path.splitext(key)
    if ext.lower() not in IMAGE_EXT:
        return None
    return (f'https://res.cloudinary.com/{cloud}/image/upload/'
            f'f_auto,q_auto,c_limit,w_{MAX_WIDTH}/{quote(root, safe="/")}')


def walk(node, cloud, stats):
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, str):
                new = to_cloudinary(v, cloud)
                if new:
                    node[k] = new
                    stats['rewritten'] += 1
                elif 'backblazeb2.com' in v:
                    stats['left_alone'] += 1
            else:
                walk(v, cloud, stats)
    elif isinstance(node, list):
        for item in node:
            walk(item, cloud, stats)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', default='catalogue.json')
    ap.add_argument('--cloud', default='xzqmvsql')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    if not os.path.exists(args.file):
        sys.exit(f'{args.file} not found. Run this from the folder that contains it.')

    with open(args.file, encoding='utf-8') as fh:
        data = json.load(fh)

    stats = {'rewritten': 0, 'left_alone': 0}
    walk(data, args.cloud, stats)
    print(f"{stats['rewritten']} URLs rewritten; "
          f"{stats['left_alone']} Backblaze URLs left alone (not an image key).")

    if args.dry_run:
        print('Dry run: nothing written.')
        return
    if not stats['rewritten']:
        print('Nothing to change.')
        return

    shutil.copyfile(args.file, args.file + '.bak')
    with open(args.file, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False)
    print(f'Written. Original saved as {args.file}.bak')


if __name__ == '__main__':
    main()