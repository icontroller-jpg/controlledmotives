"""
wallet/ledger.py
----------------
The only sanctioned way to credit/debit an AssetBalance from here on.
Every call writes a matching, immutable LedgerEntry in the SAME atomic
block as the balance mutation, so the ledger can never drift from the
balance it documents — "what happened to this money" becomes a pure
SELECT against LedgerEntry, not a reconstruction from scattered domain
tables (ArtSale, SwapTransaction, DepositOrder, RazorpayXPayout, ...).

Existing AssetBalance.credit()/.debit() calls elsewhere still work —
nothing on those methods changed — but they bypass the ledger. Every
call site touching real money should be migrated to apply_entry()
(or the credit()/debit() wrappers below) over time.
"""

from decimal import Decimal

from .models import AssetBalance, LedgerEntry


def apply_entry(
    *,
    user,
    asset: str,
    entry_type: str,        # LedgerEntry.EntryType.CREDIT / .DEBIT
    amount: Decimal,
    reason: str,             # LedgerEntry.Reason.*
    reference_type: str = "",
    reference_id: str = "",
    idempotency_key: str = "",
    note: str = "",
) -> LedgerEntry:
    """
    Call this from inside a db_transaction.atomic() block that already
    holds (or is about to take) a select_for_update() lock on this
    user+asset's AssetBalance row — the same locking discipline every
    money-moving view here already follows. This function takes that
    lock itself via get_or_create+select_for_update, so it's safe to
    call directly as long as you're inside an atomic() block.

    Raises ValueError (from AssetBalance.debit) on insufficient funds —
    no LedgerEntry is written in that case, since nothing happened.
    """
    amount = Decimal(amount)
    if amount <= 0:
        raise ValueError("Ledger entry amount must be positive.")

    balance = AssetBalance.objects.select_for_update().get_or_create(user=user, asset=asset)[0]

    if entry_type == LedgerEntry.EntryType.CREDIT:
        balance.credit(amount)
    elif entry_type == LedgerEntry.EntryType.DEBIT:
        balance.debit(amount)  # raises ValueError if insufficient — propagates, no entry written
    else:
        raise ValueError(f"Unknown entry_type: {entry_type}")

    return LedgerEntry.objects.create(
        user=user,
        asset=asset,
        entry_type=entry_type,
        amount=amount,
        balance_after=balance.balance,
        reason=reason,
        reference_type=reference_type,
        reference_id=str(reference_id),
        idempotency_key=idempotency_key,
        note=note,
    )


def credit(user, asset, amount, *, reason, **kw) -> LedgerEntry:
    return apply_entry(user=user, asset=asset, amount=amount, entry_type=LedgerEntry.EntryType.CREDIT, reason=reason, **kw)


def debit(user, asset, amount, *, reason, **kw) -> LedgerEntry:
    return apply_entry(user=user, asset=asset, amount=amount, entry_type=LedgerEntry.EntryType.DEBIT, reason=reason, **kw)