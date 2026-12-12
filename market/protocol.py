"""Core protocol messages and deterministic result verification.

Slice A of the Agent Market Protocol (see CONTRACT.md). Credits are
simulated integers; there are no real payments.

Flow: a seller publishes a :class:`CapabilityAd`, a buyer posts a
:class:`Task`, sellers submit :class:`Bid`\\ s, the auction (market.auction)
produces an :class:`Award`, the seller returns a :class:`Result`, and
:func:`verify_result` checks that result deterministically.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Callable, Optional, Tuple, Union

__all__ = [
    "CapabilityAd",
    "Task",
    "Bid",
    "Award",
    "Result",
    "Verification",
    "expected_output",
    "make_proof",
    "verify_result",
]

# "a+b" with integer operands (negatives and surrounding whitespace allowed).
_ADD_RE = re.compile(r"^\s*(-?\d+)\s*\+\s*(-?\d+)\s*$")
_UPPER_PREFIX = "upper:"


@dataclass
class CapabilityAd:
    """A seller's advertisement of what it can do and at what base price."""

    agent_id: str
    skills: Tuple[str, ...]
    capacity: int
    base_price: int

    def __post_init__(self) -> None:
        # Normalise skills to a tuple so callers may pass any iterable of
        # skill names (a bare string is treated as a single skill).
        if isinstance(self.skills, str):
            self.skills = (self.skills,)
        else:
            self.skills = tuple(self.skills)


@dataclass
class Task:
    """A unit of work posted by a buyer."""

    task_id: str
    skill: str
    payload: str
    budget: int
    deadline_ticks: int


@dataclass
class Bid:
    """A seller's offer to execute a task for ``price`` credits."""

    task_id: str
    seller_id: str
    price: int
    eta_ticks: int


@dataclass
class Award:
    """The winning bid of a cleared auction (first-price: winner pays bid)."""

    task_id: str
    seller_id: str
    price: int
    score: float


@dataclass
class Result:
    """A seller's claimed output for a task, with a proof of that output."""

    task_id: str
    seller_id: str
    output: str
    proof: str


@dataclass
class Verification:
    """Outcome of checking a :class:`Result` against its :class:`Task`."""

    ok: bool
    reason: str


def expected_output(payload: str) -> str:
    """Return the deterministic correct output for ``payload``.

    Rules (per CONTRACT.md):
    - ``"a+b"`` with integer ``a`` and ``b`` -> ``str(a + b)``
    - ``"upper:<text>"`` -> ``<text>.upper()``
    - anything else -> first 12 hex chars of ``sha256(payload)``
    """
    match = _ADD_RE.match(payload)
    if match:
        return str(int(match.group(1)) + int(match.group(2)))
    if payload.startswith(_UPPER_PREFIX):
        return payload[len(_UPPER_PREFIX):].upper()
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def make_proof(output: str) -> str:
    """Return the proof for ``output``: first 16 hex chars of its sha256."""
    return hashlib.sha256(output.encode("utf-8")).hexdigest()[:16]


# A custom checker receives the task and the result and returns either a
# bool, a (bool, reason) pair, or a Verification.
Checker = Callable[[Task, Result], Union[bool, Tuple[bool, str], Verification]]


def verify_result(
    task: Task,
    result: Result,
    checker: Optional[Checker] = None,
) -> Verification:
    """Verify ``result`` as the outcome of ``task``.

    Without a custom checker, verification is deterministic: the output
    must equal :func:`expected_output` for the task payload and the proof
    must equal ``make_proof(output)``. A wrong output or a bad proof is
    cheating and fails verification.

    If ``checker`` is supplied it is authoritative instead: it is called
    as ``checker(task, result)`` and may return a bool, a
    ``(bool, reason)`` pair, or a :class:`Verification`. The built-in
    expected-output/proof checks are then skipped (per CONTRACT.md, the
    proof requirement applies "unless a custom checker is supplied").
    A result addressed to a different task always fails.
    """
    if result.task_id != task.task_id:
        return Verification(
            ok=False,
            reason=(
                f"task mismatch: result is for {result.task_id!r}, "
                f"task is {task.task_id!r}"
            ),
        )

    if checker is not None:
        verdict = checker(task, result)
        if isinstance(verdict, Verification):
            return verdict
        if isinstance(verdict, tuple):
            ok, reason = verdict
            return Verification(ok=bool(ok), reason=str(reason))
        if verdict:
            return Verification(ok=True, reason="ok")
        return Verification(ok=False, reason="custom checker rejected result")

    if result.output != expected_output(task.payload):
        return Verification(ok=False, reason="wrong output")
    if result.proof != make_proof(result.output):
        return Verification(ok=False, reason="bad proof")
    return Verification(ok=True, reason="ok")
