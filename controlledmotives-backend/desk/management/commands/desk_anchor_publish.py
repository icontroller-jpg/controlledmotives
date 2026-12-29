from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from desk import anchoring, chain
from desk.models import Anchor, AnchorBatch


class Command(BaseCommand):
    help = ('Batch every pending sealed record into one Merkle root and publish it. '
            'Without --send it only prepares the batch and prints the root so you can submit it yourself, then '
            'record the result with --confirm. With --send it signs and sends the transaction using '
            'DESK_ANCHOR_RPC_URL, DESK_ANCHOR_CONTRACT and DESK_ANCHOR_PRIVATE_KEY from the environment.')

    def add_arguments(self, p):
        p.add_argument('--send', action='store_true')
        p.add_argument('--confirm', type=int, metavar='BATCH_ID', help='Record a root you submitted yourself.')
        p.add_argument('--tx')
        p.add_argument('--chain-id', type=int)
        p.add_argument('--block', type=int)
        p.add_argument('--contract')

    def handle(self, *a, **o):
        if o['confirm']:
            return self.confirm(o)
        batch = self.prepare()
        if not batch:
            return self.stdout.write('Nothing pending.')
        self.stdout.write(f'Batch {batch.id}: {batch.leaf_count} records\nROOT 0x{batch.root}')
        if not o['send']:
            self.stdout.write('Submit that root to the contract (anchor(root, count)), then run: '
                              f'desk_anchor_publish --confirm {batch.id} --tx 0x… --chain-id N --block N --contract 0x…')
            return
        self.publish(batch)

    @transaction.atomic
    def prepare(self):
        pending = list(Anchor.objects.select_for_update().filter(batch__isnull=True).order_by('created_at', 'id'))
        if not pending:
            return None
        root, paths = anchoring.build([x.leaf for x in pending])
        batch = AnchorBatch.objects.create(root=root, leaf_count=len(pending))
        for x, path in zip(pending, paths):
            x.batch, x.proof = batch, path
            x.save(update_fields=['batch', 'proof'])
        return batch

    def publish(self, batch):
        import os
        try:
            from web3 import Web3
            url, contract, key = (os.environ[k] for k in
                                  ('DESK_ANCHOR_RPC_URL', 'DESK_ANCHOR_CONTRACT', 'DESK_ANCHOR_PRIVATE_KEY'))
        except KeyError as e:
            raise CommandError(f'Missing setting {e}. Batch {batch.id} is prepared; rerun with --confirm after sending.')
        except ImportError:
            raise CommandError('Install web3 (pip install web3) to use --send.')
        try:
            res = chain.send_root(Web3(Web3.HTTPProvider(url)), contract, key, batch.root, batch.leaf_count)
        except Exception as e:  # noqa: BLE001
            raise CommandError(f'Not published: {e}. Batch {batch.id} stays prepared; nothing was recorded as sent.')
        self.record(batch, res['tx_hash'], res['chain_id'], res['block_number'], res['contract'])

    def confirm(self, o):
        batch = AnchorBatch.objects.filter(pk=o['confirm'], status='prepared').first()
        if not batch:
            raise CommandError('No prepared batch with that id.')
        for k in ('tx', 'chain_id', 'block', 'contract'):
            if not o[k]:
                raise CommandError(f'--{k.replace("_", "-")} is required with --confirm.')
        self.record(batch, o['tx'], o['chain_id'], o['block'], o['contract'])

    def record(self, batch, tx, chain_id, block, contract):
        batch.status, batch.tx_hash, batch.chain_id = 'published', tx, chain_id
        batch.block_number, batch.contract, batch.published_at = block, contract, timezone.now()
        batch.save()
        self.stdout.write(f'Batch {batch.id} published in {tx}. {batch.leaf_count} records are now anchored.')