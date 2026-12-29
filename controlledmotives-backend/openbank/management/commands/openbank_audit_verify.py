from django.core.management.base import BaseCommand, CommandError

from openbank import audit


class Command(BaseCommand):
    help = "Check the audit trail's hash chain. Exits non-zero if any row was altered or removed."

    def handle(self, *a, **o):
        ok, n = audit.verify_chain()
        if not ok:
            raise CommandError(f"Audit chain BROKEN at sequence {n}.")
        self.stdout.write(f"Audit chain intact: {n} events.")
