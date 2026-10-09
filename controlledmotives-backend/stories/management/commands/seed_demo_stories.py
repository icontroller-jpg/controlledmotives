"""
Seeds 17 placeholder artist accounts, each with one never-expiring story,
so the stories row isn't empty on a fresh/quiet site.

    python manage.py seed_demo_stories            # create (idempotent)
    python manage.py seed_demo_stories --reset    # wipe demo data, recreate
    python manage.py seed_demo_stories --clear    # wipe demo data only

How demo data is identified (since the usernames look like real ones):
  * every demo account has an email ending in DEMO_EMAIL_DOMAIN
    (a reserved .invalid address that can never receive mail), and
  * every demo story has Story.is_demo=True.
--clear/--reset delete by those markers, never by username, so they can't
touch a real account. Demo accounts have an unusable password, so nobody
can log in as them. The feed sorts them after all real users' stories.

Images are generated locally with Pillow (gradients) and saved through
Django's default storage, so this works with S3/Cloudinary/local alike.
"""
import colorsys
from datetime import datetime
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

from profiles.cache_utils import invalidate_namespace
from profiles.models import Artist
from stories.models import Story  # change "stories" if your app label differs

User = get_user_model()

# Curated photos live in stories/demo_images/<username>.jpg (or .jpeg/.png/.webp).
# commands -> management -> stories
IMAGE_DIR = Path(__file__).resolve().parents[2] / 'demo_images'
IMAGE_EXTS = ('.jpg', '.jpeg', '.png', '.webp')
STORY_SIZE = (1080, 1920)
AVATAR_SIZE = (600, 600)

DEMO_EMAIL_DOMAIN = 'demo.controlledmotives.invalid'
DEMO_EXPIRY = datetime(2100, 1, 1)

# (username, first_name, last_name, caption, caption_x, caption_y)
DEMO_STORIES = [
    ('maya.okonkwo',     'Maya',   'Okonkwo',   'Studio morning',                 0.5, 0.80),
    ('liam_castellano',  'Liam',   'Castellano', 'Oil on canvas, week 3',          0.5, 0.20),
    ('priya.nair.art',   'Priya',  'Nair',      'Ink and wash',                   0.5, 0.50),
    ('tomas_ferreira',   'Tomás',  'Ferreira',  'Street series #12',              0.5, 0.75),
    ('elena.vasquez',    'Elena',  'Vasquez',   'New piece loading',              0.5, 0.30),
    ('jun.park.studio',  'Jun',    'Park',      'Fresh out of the kiln',          0.5, 0.80),
    ('amara.diallo',     'Amara',  'Diallo',    'Colour study',                   0.5, 0.25),
    ('noah_lindqvist',   'Noah',   'Lindqvist', 'Darkroom day',                   0.5, 0.60),
    ('sofia.rinaldi',    'Sofia',  'Rinaldi',   'Sketchbook page',                0.5, 0.75),
    ('kwame.asante',     'Kwame',  'Asante',    'Mural sketch',                   0.5, 0.20),
    ('hana.mori',        'Hana',   'Mori',      'Watercolour practice',           0.5, 0.50),
    ('oliver_reyes',     'Oliver', 'Reyes',     'Digital paint, work in progress', 0.5, 0.80),
    ('zara.hussain',     'Zara',   'Hussain',   'Textile experiments',            0.5, 0.30),
    ('mateo.silva.art',  'Mateo',  'Silva',     'Charcoal figures',               0.5, 0.70),
    ('ingrid_holm',      'Ingrid', 'Holm',      'Gallery install prep',           0.5, 0.25),
    ('dev.malhotra',     'Dev',    'Malhotra',  'Linocut proofs',                 0.5, 0.80),
    ('chloe.bennett',    'Chloe',  'Bennett',   'Late night collage',             0.5, 0.50),
]


def _gradient_jpeg(index, total, size=(1080, 1920)):
    """Each account gets its own hue so the row doesn't look uniform."""
    hue = index / total
    top = tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hue, 0.55, 1.0))
    bottom = tuple(int(c * 255) for c in colorsys.hsv_to_rgb((hue + 0.08) % 1.0, 0.85, 0.35))

    w, h = size
    img = Image.new('RGB', size)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (w, y)], fill=color)
    buf = BytesIO()
    img.save(buf, 'JPEG', quality=85)
    return buf.getvalue()


def _curated_jpeg(username, size=STORY_SIZE):
    """
    Returns JPEG bytes (default story size, 9:16) from
    stories/demo_images/<username>.*, or None if no curated photo exists
    for this account. Any aspect ratio works: the photo is rotated per its
    EXIF, cropped to fill `size`, and re-encoded, so you can drop in
    originals straight from a camera/site. Pass AVATAR_SIZE for a square
    profile picture cut from the same photo.
    """
    for ext in IMAGE_EXTS:
        path = IMAGE_DIR / f'{username}{ext}'
        if path.exists():
            img = Image.open(path)
            img = ImageOps.exif_transpose(img).convert('RGB')
            img = ImageOps.fit(img, size, Image.LANCZOS)
            buf = BytesIO()
            img.save(buf, 'JPEG', quality=85)
            return buf.getvalue()
    return None


class Command(BaseCommand):
    help ='Create (or clear) placeholder accounts with never-expiring demo stories.'

    def add_arguments(self, parser):
        parser.add_argument('--clear', action='store_true',
                            help='Delete all demo stories and demo accounts, then exit.')
        parser.add_argument('--reset', action='store_true',
                            help='Delete demo data, then recreate it.')

    def handle(self, *args, **opts):
        if opts['clear'] or opts['reset']:
            self._clear()
            if opts['clear']:
                invalidate_namespace('story_feed')
                return

        expires_at = timezone.make_aware(DEMO_EXPIRY)
        total = len(DEMO_STORIES)
        created = 0

        for i, (username, first, last, caption, cx, cy) in enumerate(DEMO_STORIES):
            user = User.objects.filter(username=username).first()

            if user is not None and not user.email.endswith('@' + DEMO_EMAIL_DOMAIN):
                # A real person already has this username — never attach
                # a demo story to a real account.
                self.stdout.write(self.style.WARNING(
                    f'  SKIP   {username}: username belongs to a real account'))
                continue

            if user is None:
                user = User.objects.create_user(
                    username=username,
                    email=f'{username}@{DEMO_EMAIL_DOMAIN}',
                    first_name=first,
                    last_name=last,
                    user_type='artist',
                    is_artist=False,  # keeps them out of the artists directory
                    has_chosen_type=True,
                )
                user.set_unusable_password()
                user.save(update_fields=['password'])

            # Profile photo: the same curated picture as the story, cropped
            # square. The stories feed and profile pages read the avatar
            # from Artist.profile_picture, so the account needs an Artist
            # row. get_or_create in case a signal already made one.
            artist, _ = Artist.objects.get_or_create(
                user=user,
                defaults={'bio': caption, 'category': 'upcoming'},
            )
            if not artist.profile_picture:
                avatar_bytes = _curated_jpeg(username, AVATAR_SIZE)
                if avatar_bytes is not None:
                    artist.profile_picture.save(
                        f'demo_{username}_avatar.jpg', ContentFile(avatar_bytes), save=True)

            if Story.objects.filter(user=user, is_demo=True).exists():
                self.stdout.write(f'  skip   {username} (already has a demo story)')
                continue

            story = Story(
                user=user,
                media_type='image',
                caption=caption,
                caption_x=cx,
                caption_y=cy,
                is_active=True,
                is_demo=True,
                expires_at=expires_at,
            )
            curated = _curated_jpeg(username)
            image_bytes = curated if curated is not None else _gradient_jpeg(i, total)
            story.media.save(f'demo_{username}.jpg', ContentFile(image_bytes), save=False)
            story.save()
            created += 1
            self.stdout.write(
                f'  create {username} ({"photo" if curated is not None else "gradient fallback"})')

        invalidate_namespace('story_feed')
        invalidate_namespace('user_profile')
        invalidate_namespace('artist_profile')
        self.stdout.write(self.style.SUCCESS(f'Done. {created} demo stories created.'))

    def _clear(self):
        qs = Story.objects.filter(is_demo=True)
        n = qs.count()
        for story in qs:
            if story.media:
                story.media.delete(save=False)  # remove the stored file too
            story.delete()
        # Remove the stored avatar files first; deleting the user cascades
        # the Artist row but leaves the file behind in storage.
        for artist in Artist.objects.filter(
                user__email__endswith='@' + DEMO_EMAIL_DOMAIN,
                user__is_staff=False, user__is_superuser=False):
            if artist.profile_picture:
                artist.profile_picture.delete(save=False)
        # Matches by the reserved email domain, so it also removes accounts
        # created by the earlier demo_* version of this command.
        deleted_rows, _ = User.objects.filter(
            email__endswith='@' + DEMO_EMAIL_DOMAIN,
            is_staff=False, is_superuser=False,
        ).delete()
        self.stdout.write(f'  cleared {n} demo stories ({deleted_rows} rows incl. accounts)')