"""
NMB Bank adapter: the one file to complete once NMB shares its interface documentation.

Nothing here is guessed. Until NMB specifies its channel (private enterprise API, secure file exchange or other),
this adapter refuses to send and says so, so a mis-set OPENBANK_ADAPTER cannot silently drop a case.

Mapping to fill in during technical discovery:
    finance_application   -> NMB's case intake         (needs: NMB application schema, auth profile, acknowledgement format)
    escrow_instruction    -> NMB's escrow / safeguarded-account instruction  (only after the legal structure is agreed)
    payment               -> NMB's payment initiation  (only after live money movement is approved; see OPENBANK_LIVE)
Inbound: NMB's webhook signature scheme replaces/extends openbank.signing for POST /api/v1/webhooks/nmb/.
"""
from .base import BankAdapter, PermanentError


class NmbAdapter(BankAdapter):
    name = "nmb"

    def deliver(self, kind, payload, dedupe):
        raise PermanentError("The NMB adapter is not configured yet. Complete openbank/adapters/nmb.py from NMB's interface documentation.")
