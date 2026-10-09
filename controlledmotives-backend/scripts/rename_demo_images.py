"""
One-off helper: renames the pictures in stories/demo_images/ to the demo
usernames, which is what seed_demo_stories.py looks for.

    python scripts/rename_demo_images.py            # DRY RUN: only prints the plan
    python scripts/rename_demo_images.py --apply    # actually renames

How it picks: image files are sorted by name, files matching EXCLUDE_KEYWORDS
are skipped, and the first 17 remaining files are paired with the usernames
in order. Files already named after a username are left alone. Edit
EXCLUDE_KEYWORDS, or rename a couple of files by hand afterwards, to change
which picture ends up on which account.
"""
import argparse
from pathlib import Path

USERNAMES = [
    'maya.okonkwo', 'liam_castellano', 'priya.nair.art', 'tomas_ferreira',
    'elena.vasquez', 'jun.park.studio', 'amara.diallo', 'noah_lindqvist',
    'sofia.rinaldi', 'kwame.asante', 'hana.mori', 'oliver_reyes',
    'zara.hussain', 'mateo.silva.art', 'ingrid_holm', 'dev.malhotra',
    'chloe.bennett',
]

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp'}

# Case-insensitive substrings. Matching files are skipped, not deleted.
#   lorre      -> archive photo of a real, identifiable person
#   facebook   -> saved from a Facebook page
#   gibzmedia  -> carries another company's branding
EXCLUDE_KEYWORDS = ['lorre', 'facebook', 'gibzmedia']


def main():
    default_dir = Path(__file__).resolve().parents[1] / 'stories' / 'demo_images'
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', type=Path, default=default_dir)
    ap.add_argument('--apply', action='store_true', help='rename for real (default is a dry run)')
    args = ap.parse_args()

    if not args.dir.is_dir():
        raise SystemExit(f'Folder not found: {args.dir}')

    files = sorted(
        (p for p in args.dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS),
        key=lambda p: p.name.lower(),
    )

    already = {p.stem for p in files if p.stem in USERNAMES}
    todo_names = [u for u in USERNAMES if u not in already]

    skipped, candidates = [], []
    for p in files:
        if p.stem in USERNAMES:
            continue
        if any(k in p.name.lower() for k in EXCLUDE_KEYWORDS):
            skipped.append(p)
        else:
            candidates.append(p)

    plan = list(zip(candidates, todo_names))
    unused = candidates[len(todo_names):]

    print(f'Folder: {args.dir}')
    print(f'Already named correctly: {len(already)}')
    for src, username in plan:
        dst = src.with_name(username + src.suffix.lower())
        print(f'  {src.name!r}  ->  {dst.name}')
    if skipped:
        print('\nSkipped (matched EXCLUDE_KEYWORDS):')
        for p in skipped:
            print(f'  {p.name!r}')
    if unused:
        print('\nNot needed (more pictures than accounts):')
        for p in unused:
            print(f'  {p.name!r}')
    missing = todo_names[len(candidates):]
    if missing:
        print(f'\nStill without a picture (will use the gradient): {", ".join(missing)}')

    if not args.apply:
        print('\nDry run only. Re-run with --apply to rename.')
        return

    for src, username in plan:
        dst = src.with_name(username + src.suffix.lower())
        if dst.exists():
            print(f'SKIP (target exists): {dst.name}')
            continue
        src.rename(dst)
    print('\nDone.')


if __name__ == '__main__':
    main()