"""Reputation book: per-agent scores in [0.01, 1.0] (Slice A).

Every agent starts at the book's default reputation (0.5 unless
overridden). Updates, per CONTRACT.md:

- success:  ``r += 0.1 * (1 - r)``   (diminishing gains near the top)
- failure:  ``r *= 0.7``             (timeout / honest failure)
- cheated:  ``r *= 0.35``            (wrong output or bad proof)

Scores are clamped to ``[0.01, 1.0]`` after every update, so no agent is
ever quite beyond redemption or above perfect.
"""

from __future__ import annotations

from typing import Dict

__all__ = ["ReputationBook"]

MIN_REPUTATION = 0.01
MAX_REPUTATION = 1.0


def _clamp(value: float) -> float:
    return min(MAX_REPUTATION, max(MIN_REPUTATION, value))


class _ScoresDict(dict):
    """A dict copy of the scores that is also callable.

    CONTRACT.md lists ``scores`` as a "dict copy" without saying whether
    it is a property or a method, so ``book.scores`` returns this dict
    and ``book.scores()`` returns a plain dict copy; both work.
    """

    def __call__(self) -> Dict[str, float]:
        return dict(self)


class ReputationBook:
    """Tracks reputation scores, defaulting unseen agents to ``default``."""

    def __init__(self, default: float = 0.5) -> None:
        self._default = _clamp(float(default))
        self._scores: Dict[str, float] = {}

    @property
    def default(self) -> float:
        """The reputation assumed for agents with no recorded history."""
        return self._default

    def get(self, agent: str) -> float:
        """Return ``agent``'s reputation (the default if unseen)."""
        return self._scores.get(agent, self._default)

    def record_success(self, agent: str) -> float:
        """Record a verified success; return the agent's new reputation."""
        reputation = self.get(agent)
        return self._store(agent, reputation + 0.1 * (1.0 - reputation))

    def record_failure(self, agent: str, cheated: bool = False) -> float:
        """Record a failure; return the agent's new reputation.

        Cheating (wrong output or bad proof) is penalised harder than an
        honest failure such as a timeout.
        """
        reputation = self.get(agent)
        factor = 0.35 if cheated else 0.7
        return self._store(agent, reputation * factor)

    @property
    def scores(self) -> _ScoresDict:
        """A copy of the recorded scores (also callable: ``book.scores()``).

        Only agents with recorded history appear; use :meth:`get` for the
        effective reputation of any agent. Mutating the copy does not
        affect the book.
        """
        return _ScoresDict(self._scores)

    def _store(self, agent: str, value: float) -> float:
        clamped = _clamp(value)
        self._scores[agent] = clamped
        return clamped
