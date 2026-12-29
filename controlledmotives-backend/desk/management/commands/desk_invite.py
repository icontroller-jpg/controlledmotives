from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from desk.models import Invitation, Member
from desk.security import new_secret, sha256


class Command(BaseCommand):
    help = 'Create a single-use invitation bound to one email address.'

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('--role', choices=[c[0] for c in Member.ROLE_CHOICES], default='art_advisor')
        parser.add_argument('--days', type=int, default=7)

    def handle(self, *args, **o):
        code = new_secret()[:24]
        Invitation.objects.create(code_hash=sha256(code), email=o['email'].lower(), role=o['role'],
                                  expires_at=timezone.now() + timedelta(days=o['days']))
        self.stdout.write(f'Invitation for {o["email"]} (shown once): {code}')