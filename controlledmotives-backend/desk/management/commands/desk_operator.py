from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from desk.models import Member


class Command(BaseCommand):
    help = ('Make a member an operator (may invite and verify others). Also verifies them. '
            'Operators can only be created here, never from the app. Use --revoke to remove the right.')

    def add_arguments(self, p):
        p.add_argument('email')
        p.add_argument('--revoke', action='store_true')

    def handle(self, *a, **o):
        m = Member.objects.filter(email__iexact=o['email']).first()
        if not m:
            raise CommandError('No member with that email. Create the account first (desk_invite, then sign up).')
        if o['revoke']:
            m.is_operator = False
        else:
            m.is_operator = True
            m.status = 'verified'
            m.verified_at = m.verified_at or timezone.now()
        m.save()
        self.stdout.write(f'{m.email}: operator={m.is_operator}, status={m.status}')