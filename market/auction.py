"""Reputation-adjusted first-price auction clearing (Slice A).

Eligible bids are those for the task, priced at or below the task budget,
from a seller who advertises the task's skill. The score of a bid is
``price / max(reputation, 0.05)`` and the lowest score wins, so a trusted
seller can beat a cheaper but poorly reputed one. Ties break on lower
``eta_ticks``, then on ``seller_id`` lexicographically. The winner pays
its own bid (first-price); the caller holds that amount in escrow.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .protocol import Award, Bid, CapabilityAd, Task

__all__ = ["bid_score", "clear_auction"]

#: Reputation assumed for a seller with no recorded score.
DEFAULT_REPUTATION = 0.5

#: Floor applied to reputation in scoring, so a zero reputation cannot
#: produce a division by zero or an infinite score.
REPUTATION_FLOOR = 0.05


def bid_score(price: int, reputation: float) -> float:
    """Return the auction score for a bid: lower is better.

    ``score = price / max(reputation, 0.05)`` exactly as specified in
    CONTRACT.md.
    """
    return price / max(reputation, REPUTATION_FLOOR)


def clear_auction(
    task: Task,
    ads: Dict[str, CapabilityAd],
    bids: List[Bid],
    reputations: Dict[str, float],
) -> Optional[Award]:
    """Clear the auction for ``task`` and return the :class:`Award`.

    ``ads`` maps seller id to that seller's :class:`CapabilityAd`;
    ``reputations`` maps seller id to a score in ``[0, 1]`` (sellers
    missing from it are treated as the default reputation, 0.5).

    Returns ``None`` when no bid is eligible.
    """
    eligible = []
    for bid in bids:
        if bid.task_id != task.task_id:
            continue
        if bid.price > task.budget:
            continue
        ad = ads.get(bid.seller_id)
        if ad is None or task.skill not in ad.skills:
            continue
        reputation = reputations.get(bid.seller_id, DEFAULT_REPUTATION)
        score = bid_score(bid.price, reputation)
        # Sort key implements the contract ordering: lowest score, then
        # lower eta, then seller_id lexicographic.
        eligible.append(((score, bid.eta_ticks, bid.seller_id), bid, score))

    if not eligible:
        return None

    _, winning_bid, winning_score = min(eligible, key=lambda entry: entry[0])
    return Award(
        task_id=task.task_id,
        seller_id=winning_bid.seller_id,
        price=winning_bid.price,
        score=winning_score,
    )
