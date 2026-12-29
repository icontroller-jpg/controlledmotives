import csv
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from desk.models import SanctionsEntry
from desk.vault import name_key


class Command(BaseCommand):
    help = ('Load a sanctions list from a CSV you downloaded from the issuing authority. '
            'Formats: ofac (SDN.CSV, no header, name in column 2) or generic (header: name,ref,aliases; aliases split by ;).')

    def add_arguments(self, p):
        p.add_argument('path')
        p.add_argument('--source', required=True, help='Label shown to advisors, e.g. OFAC-SDN or UK-OFSI')
        p.add_argument('--format', choices=['ofac', 'generic'], default='generic')
        p.add_argument('--list-date', required=True, help='Publication date of the file, YYYY-MM-DD')

    def handle(self, *a, **o):
        try:
            listed = date.fromisoformat(o['list_date'])
        except ValueError:
            raise CommandError('--list-date must look like 2026-12-01')
        rows = []
        try:
            fh = open(o['path'], encoding='utf-8-sig', newline='')
            fh.read(1); fh.seek(0)
        except UnicodeDecodeError:
            fh = open(o['path'], encoding='latin-1', newline='')
        with fh:
            if o['format'] == 'ofac':
                for r in csv.reader(fh):
                    if len(r) > 1 and r[1].strip() and r[1].strip() != '-0-':
                        rows.append((r[0].strip(), r[1].strip()))
            else:
                for r in csv.DictReader(fh):
                    if not (r.get('name') or '').strip():
                        continue
                    rows.append(((r.get('ref') or '').strip(), r['name'].strip()))
                    rows += [((r.get('ref') or '').strip(), x.strip()) for x in (r.get('aliases') or '').split(';') if x.strip()]
        if not rows:
            raise CommandError('No names found. Check --format and the file.')
        with transaction.atomic():
            SanctionsEntry.objects.filter(source=o['source']).delete()
            SanctionsEntry.objects.bulk_create(
                [SanctionsEntry(source=o['source'], ref=ref[:60], name=n[:300], name_key=name_key(n)[:300],
                                list_date=listed) for ref, n in rows], batch_size=2000)
        self.stdout.write(f'Loaded {len(rows):,} names for {o["source"]} (list date {listed}).')