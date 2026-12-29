"""
The bank adapter is the only place that knows how a particular bank is reached. Everything else in this app speaks the
same neutral language and hands the adapter a message to deliver.

  kind     finance_application | escrow_instruction | payment
  payload  the neutral JSON document (see services.py for each shape)
  dedupe   a stable key. The same key must never cause a second payment or a second case at the bank.
"""
from dataclasses import dataclass, field


class RetryableError(Exception):
    """The bank could not be reached or asked us to try again later."""


class PermanentError(Exception):
    """The bank refused the message or the adapter is not set up. Retrying will not help."""


@dataclass
class Delivery:
    bank_ref: str
    detail: dict = field(default_factory=dict)


class BankAdapter:
    name = "base"

    def deliver(self, kind, payload, dedupe):  # pragma: no cover - interface
        raise NotImplementedError
