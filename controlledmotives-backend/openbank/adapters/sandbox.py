"""A pretend bank for development, tests and the pilot's simulated-settlement phase. It acknowledges everything and moves no money."""
import hashlib

from .base import BankAdapter, Delivery

_PREFIX = {"finance_application": "APP", "escrow_instruction": "ESC", "payment": "PAY"}


class SandboxAdapter(BankAdapter):
    name = "sandbox"

    def deliver(self, kind, payload, dedupe):
        ref = f"SBX-{_PREFIX.get(kind, 'MSG')}-{hashlib.sha1(dedupe.encode()).hexdigest()[:10].upper()}"
        return Delivery(bank_ref=ref, detail={"sandbox": True})
