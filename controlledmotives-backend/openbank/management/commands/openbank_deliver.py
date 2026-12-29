from django.core.management.base import BaseCommand

from openbank import outbox


class Command(BaseCommand):
    help = "Send (or retry) pending messages to the bank. Run every minute from cron/Celery beat."

    def handle(self, *a, **o):
        done = outbox.deliver_due()
        self.stdout.write(f"{len(done)} attempted; " + ", ".join(f"{m.kind}:{m.status}" for m in done))
