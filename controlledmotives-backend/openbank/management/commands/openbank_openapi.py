import json

from django.core.management.base import BaseCommand

from openbank.openapi import build


class Command(BaseCommand):
    help = "Print the OpenAPI document (give it to the bank's integration team)."

    def handle(self, *a, **o):
        self.stdout.write(json.dumps(build(), indent=2))
