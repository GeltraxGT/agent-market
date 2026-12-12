"""Deterministic simulation of the Agent Market Protocol (Slice B).

Two allocation modes share identical execution, verification and escrow
accounting; only the choice of seller differs:

market
    Sellers bid, the reputation-weighted auction (Slice A) clears, the
    winner's bid is held in escrow. Verified results release escrow and
    raise reputation; failures refund the buyer and lower reputation
    (cheating hardest). Over time cheaters and lazy sellers price
    themselves out through their reputation score.

central
    A central planner ignores bids and reputation. For each task it cycles
    round-robin through the sellers advertising the skill, ordered by
    advertised base price (cheapest first), and pays the base price. This
    is the comparison baseline: it cannot learn to avoid bad sellers.

Result dict (exact keys per CONTRACT.md):
    mode, tasks, completed, failed, cheated, detected, total_cost,
    mean_cost, mean_ticks, escrow_refunded, final_reputations

Definitions:
    completed        tasks whose result verified and escrow released
    failed           tasks not completed (no award, timeout, or failed
                     verification); completed + failed == tasks always
    cheated          cheating attempts that reached verification (wrong
                     output or bad proof)
    detected         cheating attempts caught by verification; verification
                     recomputes the expected output, so detected == cheated
    total_cost       credits released to sellers for completed tasks
    mean_cost        total_cost / completed (0.0 if none completed)
    mean_ticks       mean ETA over awarded tasks (0.0 if none awarded)
    escrow_refunded  credits refunded to the buyer after failures

CLI: python3 -m market.sim [--seed N] [--tasks N] [--sellers N]
     [--cheater-fraction F] [--mode market|central]   (prints JSON)
"""

from __future__ import annotations

import argparse
import json
import random
import sys

from market.agents import BuyerAgent, SellerAgent
from market.auction import clear_auction
from market.escrow import EscrowLedger
from market.protocol import Task, expected_output, make_proof, verify_result
from market.reputation import ReputationBook

SKILLS = ("add", "upper", "hash")

# Non-cheater strategies cycle through this pattern, so a market with no
# cheaters still contains undercutters, premium sellers and lazy sellers.
_HONEST_CYCLE = ("honest", "undercutter", "premium", "honest", "lazy")

_WORDS = (
    "agent", "market", "escrow", "auction", "reputation", "bidder",
    "seller", "buyer", "protocol", "credits", "verify", "ledger",
)

_DEADLINE_TICKS = 10
_BUYER_BUDGET = 40


def _make_sellers(rng: random.Random, n_sellers: int,
                  cheater_fraction: float) -> list[SellerAgent]:
    n_cheaters = int(round(n_sellers * cheater_fraction))
    n_cheaters = max(0, min(n_sellers, n_cheaters))
    strategies = ["cheater"] * n_cheaters
    for i in range(n_sellers - n_cheaters):
        strategies.append(_HONEST_CYCLE[i % len(_HONEST_CYCLE)])
    rng.shuffle(strategies)
    sellers = []
    for i, strategy in enumerate(strategies):
        skills = tuple(sorted(rng.sample(SKILLS, 2)))
        cost = rng.randint(6, 14)
        sellers.append(
            SellerAgent(f"seller-{i:02d}", skills, strategy, cost)
        )
    return sellers


def build_sellers(seed: int = 42, n_sellers: int = 12,
                  cheater_fraction: float = 0.25) -> list[SellerAgent]:
    """The exact seller population run_simulation uses for these inputs.

    Exposed so tests and analysis can see which sellers are cheaters
    (the market itself never sees strategies, only ads, bids and
    reputations).
    """
    return _make_sellers(random.Random(seed), n_sellers, cheater_fraction)


def _make_tasks(rng: random.Random, n_tasks: int,
                buyer: BuyerAgent) -> list[Task]:
    tasks = []
    for i in range(n_tasks):
        skill = rng.choice(SKILLS)
        if skill == "add":
            payload = f"{rng.randint(1, 99)}+{rng.randint(1, 99)}"
        elif skill == "upper":
            payload = f"upper:{rng.choice(_WORDS)}"
        else:
            payload = f"payload-{rng.randint(0, 999999)}"
        tasks.append(
            Task(
                task_id=f"task-{i:04d}",
                skill=skill,
                payload=payload,
                budget=buyer.budget_per_task,
                deadline_ticks=_DEADLINE_TICKS,
            )
        )
    return tasks


def run_simulation(seed: int = 42, n_tasks: int = 200, n_sellers: int = 12,
                   cheater_fraction: float = 0.25,
                   mode: str = "market") -> dict:
    """Run one deterministic simulation and return the contract result dict."""
    if mode not in ("market", "central"):
        raise ValueError(f"mode must be 'market' or 'central', got {mode!r}")
    if n_tasks < 0:
        raise ValueError("n_tasks must be >= 0")
    if n_sellers <= 0:
        raise ValueError("n_sellers must be > 0")
    if not 0.0 <= cheater_fraction <= 1.0:
        raise ValueError("cheater_fraction must be in [0, 1]")

    rng = random.Random(seed)
    sellers = _make_sellers(rng, n_sellers, cheater_fraction)
    by_id = {s.agent_id: s for s in sellers}
    ads = {s.agent_id: s.capability_ad() for s in sellers}
    buyer = BuyerAgent("buyer-0", budget_per_task=_BUYER_BUDGET)
    tasks = _make_tasks(rng, n_tasks, buyer)

    ledger = EscrowLedger()
    ledger.fund(buyer.agent_id, buyer.budget_per_task * max(n_tasks, 1))
    reputations = ReputationBook()

    completed = failed = cheated = detected = 0
    total_cost = escrow_refunded = 0
    awarded = 0
    total_ticks = 0
    central_pointer: dict[str, int] = {}

    for task in tasks:
        # --- allocation: the only difference between modes -------------
        if mode == "market":
            bids = [b for s in sellers if (b := s.bid_for(task)) is not None]
            award = clear_auction(
                task,
                ads,
                bids,
                {sid: reputations.get(sid) for sid in by_id},
            )
            if award is None:
                failed += 1
                continue
            seller = by_id[award.seller_id]
            price = award.price
            eta = next(b.eta_ticks for b in bids
                       if b.seller_id == award.seller_id)
        else:  # central: round-robin over skill advertisers, cheapest first
            eligible = sorted(
                (s for s in sellers if task.skill in s.skills),
                key=lambda s: (s.base_price, s.agent_id),
            )
            if not eligible:
                failed += 1
                continue
            pointer = central_pointer.get(task.skill, 0)
            central_pointer[task.skill] = pointer + 1
            seller = eligible[pointer % len(eligible)]
            price = seller.base_price
            eta = seller.eta_for(task)
            if price > task.budget:
                failed += 1
                continue

        # --- escrow, execution, verification (shared accounting) -------
        awarded += 1
        total_ticks += eta
        ledger.deposit(task.task_id, buyer.agent_id, seller.agent_id, price)

        if eta > task.deadline_ticks:
            # Timeout: result never verified, escrow refunds, reputation
            # takes the ordinary failure penalty.
            escrow_refunded += ledger.refund(task.task_id)
            reputations.record_failure(seller.agent_id, cheated=False)
            failed += 1
            continue

        result = seller.execute(task)
        verification = verify_result(task, result)
        if verification.ok:
            total_cost += ledger.release(task.task_id)
            reputations.record_success(seller.agent_id)
            completed += 1
        else:
            is_cheat = (
                result.output != expected_output(task.payload)
                or result.proof != make_proof(result.output)
            )
            if is_cheat:
                cheated += 1
                detected += 1
            escrow_refunded += ledger.refund(task.task_id)
            reputations.record_failure(seller.agent_id, cheated=is_cheat)
            failed += 1

    return {
        "mode": mode,
        "tasks": n_tasks,
        "completed": completed,
        "failed": failed,
        "cheated": cheated,
        "detected": detected,
        "total_cost": total_cost,
        "mean_cost": round(total_cost / completed, 4) if completed else 0.0,
        "mean_ticks": round(total_ticks / awarded, 4) if awarded else 0.0,
        "escrow_refunded": escrow_refunded,
        "final_reputations": {
            sid: round(reputations.get(sid), 6) for sid in sorted(by_id)
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="market.sim",
        description="Run one Agent Market simulation and print JSON.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tasks", type=int, default=200)
    parser.add_argument("--sellers", type=int, default=12)
    parser.add_argument("--cheater-fraction", type=float, default=0.25)
    parser.add_argument("--mode", choices=("market", "central"),
                        default="market")
    args = parser.parse_args(argv)
    result = run_simulation(
        seed=args.seed,
        n_tasks=args.tasks,
        n_sellers=args.sellers,
        cheater_fraction=args.cheater_fraction,
        mode=args.mode,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
