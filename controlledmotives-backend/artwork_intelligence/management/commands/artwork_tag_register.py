import os
import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from artwork_intelligence import physical
from artwork_intelligence.models import ArtworkIdentity
from artwork_intelligence.models_physical import PhysicalTag


class Command(BaseCommand):
    help = ("Register an NFC chip against an artwork and print what to program into it. "
            "artwork_tag_register <artwork_id> <UID> (UID is the 14-character serial the chip reports). "
            "The keys printed are secrets: write them to the chip, then clear your terminal.")

    def add_arguments(self, p):
        p.add_argument('artwork_id', type=int)
        p.add_argument('uid')
        p.add_argument('--generate-master', action='store_true', help='Print a new random master key and exit.')

    def handle(self, *a, **o):
        if o['generate_master']:
            self.stdout.write('ARTWORK_TAG_MASTER_KEY=' + secrets.token_hex(32))
            self.stdout.write('Put this in your environment (not in git). Losing it makes every registered chip unverifiable.')
            return
        uid = o['uid'].replace(':', '').replace(' ', '').upper()
        if len(uid) != 14 or any(c not in '0123456789ABCDEF' for c in uid):
            raise CommandError('The UID must be 14 hex characters, for example 04958CAA5C5E80.')
        try:
            identity = ArtworkIdentity.objects.get(artwork_id=o['artwork_id'])
        except ArtworkIdentity.DoesNotExist:
            raise CommandError('That artwork has no identity card yet. Register the artwork first.')
        try:
            meta, mac = physical.meta_key().hex().upper(), physical.file_key(uid).hex().upper()
        except physical.NotConfigured as e:
            raise CommandError(str(e) + ' Create one with: python manage.py artwork_tag_register 0 0 --generate-master')
        tag, created = PhysicalTag.objects.get_or_create(uid=uid, defaults={'identity': identity})
        if tag.identity_id != identity.id:
            raise CommandError('That chip is already registered to a different artwork. Revoke it first.')
        plan = physical.url_plan(getattr(settings, 'ARTWORK_VERIFY_URL', 'https://controlledmotives.com/verify'))
        self.stdout.write(self.style.SUCCESS(f"{'Registered' if created else 'Already registered'}: chip {uid} -> artwork {identity.artwork_id}"))
        self.stdout.write('\nProgram the chip (NXP TapLinx / NTAG 424 DNA TagWriter), then lock it:')
        self.stdout.write(f"  NDEF URI record   {plan['url']}")
        self.stdout.write('  Secure messaging  SUN/SDM on, UID mirror + read counter mirror ENCRYPTED (PICCData), CMAC on')
        self.stdout.write(f"  PICCDataOffset    {plan['picc_data_offset']}")
        self.stdout.write(f"  SDMMACOffset      {plan['mac_offset']}   SDMMACInputOffset {plan['mac_input_offset']}")
        self.stdout.write(f"  Key 2 (SDM meta read key)  {meta}")
        self.stdout.write(f"  Key 3 (SDM file read key)  {mac}")
        self.stdout.write('  Also change key 0 (application master) and the other keys to your own, and set the NDEF file read-only.')
        self.stdout.write('\nTap the programmed chip with a phone, open the link and check you get "Genuine".')