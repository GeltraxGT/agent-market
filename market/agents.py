"""Seller and buyer agents for the Agent Market Protocol (Slice B).

Strategies
----------
honest      Bids cost plus a modest margin, executes correctly, on time.
undercutter Bids at cost to win volume, executes correctly, on time.
premium     Bids double cost, executes correctly, fast.
cheater     Bids well below cost to win, then returns a wrong output with a
            valid-looking proof (the proof matches the wrong output, so only
            recomputing the expected output catches it).
lazy        Bids cheaply and would execute correctly, but its ETA exceeds
            the task deadline, so the simulation treats it as a timeout.

All agent behaviour is deterministic: prices and ETAs are pure functions of
the agent's cost/strategy and the task, so a seeded simulation replays
exactly.
"""

from __future__ import annotations

import hashlib

from market.protocol import (
    Bid,
    CapabilityAd,
    Result,
    Task,
    expected_output,
    make_proof,
)

STRATEGIES = ("honest", "undercutter", "premium", "cheater", "lazy")

# Typical execution time in ticks per strategy. Lazy is handled specially in
# eta_for() because it must exceed the specific task's deadline.
_BASE_ETA = {
    "honest": 3,
    "undercutter": 4,
    "premium": 2,
    "cheater": 2,
    "lazy": 15,
}


class SellerAgent:
    """A seller that advertises skills, bids on tasks and executes them."""

    def __init__(self, agent_id, skills, strategy, cost):
        if strategy not in STRATEGIES:
            raise ValueError(
                f"unknown strategy {strategy!r}; expected one of {STRATEGIES}"
            )
        if cost <= 0:
            raise ValueError("cost must be a positive integer")
        self.agent_id = agent_id
        self.skills = tuple(skills)
        self.strategy = strategy
        self.cost = int(cost)

    @property
    def base_price(self) -> int:
        """Advertised price for this seller, derived from cost and strategy."""
        if self.strategy == "honest":
            return self.cost + max(1, self.cost // 5)
        if self.strategy == "undercutter":
            return max(1, self.cost)
        if self.strategy == "premium":
            return self.cost * 2
        if self.strategy == "cheater":
            return max(1, self.cost // 2)
        # lazy: cheap enough to win sometimes, then times out.
        return self.cost + max(1, self.cost // 10)

    def capability_ad(self, capacity: int = 4) -> CapabilityAd:
        """The CapabilityAd this seller publishes to the market."""
        return CapabilityAd(
            agent_id=self.agent_id,
            skills=self.skills,
            capacity=capacity,
            base_price=self.base_price,
        )

    # Short alias; the ad is what the auction and central planner consume.
    ad = capability_ad

    def eta_for(self, task: Task | None = None) -> int:
        """Ticks this seller would take on ``task`` (lazy always overruns)."""
        if self.strategy == "lazy" and task is not None:
            return task.deadline_ticks + 5
        return _BASE_ETA[self.strategy]

    def bid_for(self, task: Task) -> Bid | None:
        """Bid on ``task``, or None if this seller lacks the skill.

        The bid is the advertised base price jittered deterministically by
        up to +/-15% per (agent, task) pair, so identical sellers do not
        lock in forever after their first win. Whether the bid is eligible
        (price within budget, reputation-weighted score) is the auction's
        decision, not the bidder's.
        """
        if task.skill not in self.skills:
            return None
        digest = hashlib.sha256(
            f"{self.agent_id}:{task.task_id}".encode()
        ).digest()
        unit = int.from_bytes(digest[:4], "big") / 2**32  # in [0, 1)
        price = max(1, round(self.base_price * (0.85 + 0.30 * unit)))
        return Bid(
            task_id=task.task_id,
            seller_id=self.agent_id,
            price=price,
            eta_ticks=self.eta_for(task),
        )

    def execute(self, task: Task) -> Result:
        """Execute ``task`` and return its Result.

        Every strategy except cheater returns the correct output with a
        matching proof. Cheater returns a wrong output whose proof is the
        genuine proof of that wrong output, so proof-checking alone passes
        and only output recomputation detects the cheat.
        """
        correct = expected_output(task.payload)
        if self.strategy == "cheater":
            wrong = correct + "-wrong"
            return Result(
                task_id=task.task_id,
                seller_id=self.agent_id,
                output=wrong,
                proof=make_proof(wrong),
            )
        return Result(
            task_id=task.task_id,
            seller_id=self.agent_id,
            output=correct,
            proof=make_proof(correct),
        )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"SellerAgent({self.agent_id!r}, skills={self.skills!r}, "
            f"strategy={self.strategy!r}, cost={self.cost!r})"
        )


class BuyerAgent:
    """A buyer that posts tasks with a fixed per-task credit budget."""

    def __init__(self, agent_id, budget_per_task=40):
        if budget_per_task <= 0:
            raise ValueError("budget_per_task must be a positive integer")
        self.agent_id = agent_id
        self.budget_per_task = int(budget_per_task)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"BuyerAgent({self.agent_id!r}, "
            f"budget_per_task={self.budget_per_task!r})"
        )
