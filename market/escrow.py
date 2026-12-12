"""Escrow ledger for simulated credits (Slice A).

Credits are simulated integers; no real payments occur. The lifecycle of
an award's price is::

    fund(buyer, amount)                 # mint simulated credits to buyer
    deposit(task_id, buyer, seller, amount)   # buyer -> held for task
    release(task_id)                    # held -> seller (verified result)
    # or
    refund(task_id)                     # held -> buyer (failure / timeout)

Balances start at 0 and a deposit may not drive the buyer negative: the
caller funds the buyer first. ``total_credits()`` counts every credit in
the system (all balances plus all held amounts); it grows only when
:meth:`EscrowLedger.fund` mints new credits and is conserved across
deposit, release, and refund, so credits can neither be created nor
destroyed by moving them through escrow.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

__all__ = ["EscrowLedger"]


@dataclass
class _EscrowEntry:
    buyer: str
    seller: str
    amount: int
    # "held" while the credits are locked, then "released" or "refunded".
    state: str = "held"


class EscrowLedger:
    """Holds award prices between deposit and release/refund."""

    def __init__(self) -> None:
        self._balances: Dict[str, int] = {}
        self._entries: Dict[str, _EscrowEntry] = {}

    # -- funding ---------------------------------------------------------

    def fund(self, agent: str, amount: int) -> None:
        """Mint ``amount`` simulated credits into ``agent``'s balance."""
        self._require_positive_int(amount)
        self._balances[agent] = self._balances.get(agent, 0) + amount

    # -- escrow lifecycle ------------------------------------------------

    def deposit(self, task_id: str, buyer: str, seller: str, amount: int) -> None:
        """Move ``amount`` from ``buyer`` into escrow for ``task_id``.

        Raises :class:`ValueError` on a non-positive amount, a second
        deposit for the same task (including after it has settled), or
        insufficient buyer balance.
        """
        self._require_positive_int(amount)
        if task_id in self._entries:
            raise ValueError(f"task {task_id!r} already has an escrow deposit")
        if self.balance(buyer) < amount:
            raise ValueError(
                f"buyer {buyer!r} has insufficient balance: "
                f"{self.balance(buyer)} < {amount} (fund the buyer first)"
            )
        self._balances[buyer] = self.balance(buyer) - amount
        self._entries[task_id] = _EscrowEntry(buyer=buyer, seller=seller, amount=amount)

    def release(self, task_id: str) -> int:
        """Pay the held amount for ``task_id`` to its seller; return it.

        Raises :class:`ValueError` for an unknown task or one that has
        already been released or refunded (double-spend).
        """
        entry = self._require_held(task_id, "release")
        entry.state = "released"
        self._balances[entry.seller] = self.balance(entry.seller) + entry.amount
        return entry.amount

    def refund(self, task_id: str) -> int:
        """Return the held amount for ``task_id`` to its buyer; return it.

        Raises :class:`ValueError` for an unknown task or one that has
        already been released or refunded (double-spend).
        """
        entry = self._require_held(task_id, "refund")
        entry.state = "refunded"
        self._balances[entry.buyer] = self.balance(entry.buyer) + entry.amount
        return entry.amount

    # -- queries ---------------------------------------------------------

    def balance(self, agent: str) -> int:
        """Return ``agent``'s spendable balance (0 if never funded)."""
        return self._balances.get(agent, 0)

    def held(self, task_id: str) -> int:
        """Return the amount currently held for ``task_id``.

        0 once the task has been released or refunded. Raises
        :class:`ValueError` for a task with no escrow deposit.
        """
        entry = self._entries.get(task_id)
        if entry is None:
            raise ValueError(f"unknown task {task_id!r}: no escrow deposit")
        return entry.amount if entry.state == "held" else 0

    def total_credits(self) -> int:
        """Return all credits in the system: balances plus held amounts."""
        held_total = sum(
            entry.amount for entry in self._entries.values() if entry.state == "held"
        )
        return sum(self._balances.values()) + held_total

    # -- internals -------------------------------------------------------

    @staticmethod
    def _require_positive_int(amount: int) -> None:
        # bool is a subclass of int; reject it so True is not 1 credit.
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise ValueError(f"amount must be an integer number of credits: {amount!r}")
        if amount <= 0:
            raise ValueError(f"amount must be positive: {amount}")

    def _require_held(self, task_id: str, action: str) -> _EscrowEntry:
        entry = self._entries.get(task_id)
        if entry is None:
            raise ValueError(f"cannot {action} unknown task {task_id!r}")
        if entry.state != "held":
            raise ValueError(
                f"cannot {action} task {task_id!r}: already {entry.state}"
            )
        return entry
