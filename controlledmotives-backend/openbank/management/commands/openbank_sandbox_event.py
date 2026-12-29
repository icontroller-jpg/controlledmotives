import uuid

from django.core.management.base import BaseCommand, CommandError

from openbank import services
from openbank.models import ApiClient


class Command(BaseCommand):
    help = "Pretend to be the bank in the sandbox: apply funds_cleared / payment_settled / application status. Refuses when live payments are on."

    def add_arguments(self, p):
        p.add_argument("client")
        p.add_argument("event", choices=["funds_cleared", "payment_settled", "payment_failed", "application"])
        p.add_argument("reference")
        p.add_argument("--amount", default="0")
        p.add_argument("--currency", default="USD")
        p.add_argument("--status", default="under_review")

    def handle(self, *a, **o):
        if services.live_payments():
            raise CommandError("OPENBANK_LIVE is on. Sandbox events are refused.")
        c = ApiClient.objects.get(name=o["client"])
        e = o["event"]
        data = {"reference": o["reference"]}
        if e == "application":
            t, data["status"] = "application.status_changed", o["status"]
        else:
            t = {"funds_cleared": "escrow.funds_cleared", "payment_settled": "payment.settled", "payment_failed": "payment.failed"}[e]
            data.update(amount=o["amount"], currency=o["currency"], bank_ref="SBX-" + uuid.uuid4().hex[:8])
        self.stdout.write(str(services.apply_bank_event(c, {"id": "sbx-" + uuid.uuid4().hex, "type": t, "data": data})))
