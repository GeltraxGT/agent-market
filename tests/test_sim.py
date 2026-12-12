"""Slice B tests: agents, deterministic simulation, market vs central."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from market.agents import STRATEGIES, BuyerAgent, SellerAgent
from market.protocol import Task, expected_output, make_proof, verify_result
from market.sim import build_sellers, run_simulation

REPO_ROOT = Path(__file__).resolve().parent.parent

EXPECTED_KEYS = {
    "mode", "tasks", "completed", "failed", "cheated", "detected",
    "total_cost", "mean_cost", "mean_ticks", "escrow_refunded",
    "final_reputations",
}


def make_task(skill="add", payload="2+3", budget=40, deadline=10):
    return Task(
        task_id="task-test",
        skill=skill,
        payload=payload,
        budget=budget,
        deadline_ticks=deadline,
    )


class TestSellerAgent(unittest.TestCase):
    def test_strategy_pricing_order(self):
        prices = {
            strategy: SellerAgent("s", ("add",), strategy, cost=10).base_price
            for strategy in STRATEGIES
        }
        self.assertLess(prices["cheater"], prices["undercutter"])
        self.assertLess(prices["undercutter"], prices["honest"])
        self.assertLess(prices["honest"], prices["premium"])
        self.assertLess(prices["lazy"], prices["honest"])

    def test_unknown_strategy_rejected(self):
        with self.assertRaises(ValueError):
            SellerAgent("s", ("add",), "sneaky", cost=10)

    def test_bid_none_without_skill(self):
        seller = SellerAgent("s", ("upper",), "honest", cost=10)
        self.assertIsNone(seller.bid_for(make_task(skill="add")))

    def test_bid_fields_and_determinism(self):
        seller = SellerAgent("s", ("add",), "honest", cost=10)
        task = make_task()
        bid = seller.bid_for(task)
        self.assertEqual(bid.task_id, task.task_id)
        self.assertEqual(bid.seller_id, "s")
        self.assertGreater(bid.price, 0)
        self.assertEqual(bid, seller.bid_for(task))

    def test_lazy_eta_exceeds_deadline(self):
        lazy = SellerAgent("s", ("add",), "lazy", cost=10)
        task = make_task(deadline=10)
        self.assertGreater(lazy.bid_for(task).eta_ticks, task.deadline_ticks)
        # ...but the work itself would have been correct.
        self.assertTrue(verify_result(task, lazy.execute(task)).ok)

    def test_honest_execute_verifies(self):
        for strategy in ("honest", "undercutter", "premium", "lazy"):
            seller = SellerAgent("s", ("add",), strategy, cost=10)
            task = make_task()
            result = seller.execute(task)
            self.assertEqual(result.output, expected_output(task.payload))
            self.assertTrue(verify_result(task, result).ok, strategy)

    def test_cheater_wrong_output_valid_looking_proof(self):
        cheater = SellerAgent("s", ("add",), "cheater", cost=10)
        task = make_task()
        result = cheater.execute(task)
        self.assertNotEqual(result.output, expected_output(task.payload))
        # Proof genuinely matches the (wrong) output: only recomputing the
        # expected output catches this.
        self.assertEqual(result.proof, make_proof(result.output))
        self.assertFalse(verify_result(task, result).ok)

    def test_capability_ad(self):
        seller = SellerAgent("s", ("add", "hash"), "premium", cost=10)
        ad = seller.capability_ad()
        self.assertEqual(ad.agent_id, "s")
        self.assertEqual(ad.skills, ("add", "hash"))
        self.assertEqual(ad.base_price, seller.base_price)
        self.assertGreater(ad.capacity, 0)

    def test_buyer_agent(self):
        buyer = BuyerAgent("buyer-0", budget_per_task=25)
        self.assertEqual(buyer.agent_id, "buyer-0")
        self.assertEqual(buyer.budget_per_task, 25)


class TestSimulation(unittest.TestCase):
    def test_result_keys_exact(self):
        result = run_simulation(n_tasks=20)
        self.assertEqual(set(result), EXPECTED_KEYS)
        self.assertEqual(result["mode"], "market")
        self.assertEqual(len(result["final_reputations"]), 12)

    def test_deterministic_for_seed(self):
        first = run_simulation(seed=42)
        second = run_simulation(seed=42)
        self.assertEqual(first, second)
        self.assertEqual(
            run_simulation(seed=7, mode="central"),
            run_simulation(seed=7, mode="central"),
        )

    def test_different_seed_differs(self):
        self.assertNotEqual(run_simulation(seed=1), run_simulation(seed=2))

    def test_completed_plus_failed_accounting(self):
        for mode in ("market", "central"):
            for fraction in (0.0, 0.25, 0.5):
                result = run_simulation(
                    cheater_fraction=fraction, mode=mode
                )
                self.assertEqual(
                    result["completed"] + result["failed"],
                    result["tasks"],
                    (mode, fraction),
                )
                self.assertEqual(result["tasks"], 200)

    def test_cheaters_detected(self):
        for mode in ("market", "central"):
            result = run_simulation(cheater_fraction=0.5, mode=mode)
            self.assertGreater(result["cheated"], 0, mode)
            # Verification recomputes the expected output, so every
            # cheating attempt that was verified is detected.
            self.assertEqual(result["detected"], result["cheated"], mode)

    def test_no_cheaters_no_cheating(self):
        for mode in ("market", "central"):
            result = run_simulation(cheater_fraction=0.0, mode=mode)
            self.assertEqual(result["cheated"], 0, mode)
            self.assertEqual(result["detected"], 0, mode)

    def test_escrow_refunds_on_failure(self):
        # With half the sellers cheating, failures must refund escrowed
        # credits to the buyer in both modes.
        for mode in ("market", "central"):
            result = run_simulation(cheater_fraction=0.5, mode=mode)
            self.assertGreater(result["failed"], 0, mode)
            self.assertGreater(result["escrow_refunded"], 0, mode)

    def test_market_beats_central_with_cheaters(self):
        market = run_simulation(cheater_fraction=0.5, mode="market")
        central = run_simulation(cheater_fraction=0.5, mode="central")
        self.assertGreater(market["completed"], central["completed"])
        self.assertLess(market["cheated"], central["cheated"])

    def test_cheater_reputation_drops(self):
        sellers = build_sellers(seed=42, n_sellers=12, cheater_fraction=0.25)
        cheater_ids = [s.agent_id for s in sellers if s.strategy == "cheater"]
        self.assertEqual(len(cheater_ids), 3)
        result = run_simulation(seed=42, cheater_fraction=0.25)
        reps = result["final_reputations"]
        # Every cheater that traded was caught and penalised below the
        # 0.5 starting reputation; on average cheaters end well below it.
        cheater_reps = [reps[sid] for sid in cheater_ids]
        self.assertLess(sum(cheater_reps) / len(cheater_reps), 0.5)
        self.assertLess(min(cheater_reps), 0.5)
        honest_ids = [s.agent_id for s in sellers if s.strategy == "honest"]
        honest_reps = [reps[sid] for sid in honest_ids]
        self.assertGreater(
            sum(honest_reps) / len(honest_reps),
            sum(cheater_reps) / len(cheater_reps),
        )

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            run_simulation(mode="auction-house")
        with self.assertRaises(ValueError):
            run_simulation(cheater_fraction=1.5)
        with self.assertRaises(ValueError):
            run_simulation(n_sellers=0)

    def test_zero_tasks(self):
        result = run_simulation(n_tasks=0)
        self.assertEqual(result["completed"], 0)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["mean_cost"], 0.0)

    def test_cli_prints_json(self):
        env = dict(os.environ)
        # Keep any inherited PYTHONPATH first (e.g. a Slice A stub used in
        # local testing), then the repo root; PYTHONSAFEPATH stops the
        # cwd entry from shadowing it on Python 3.11+.
        env["PYTHONPATH"] = os.pathsep.join(
            p for p in (env.get("PYTHONPATH", ""), str(REPO_ROOT)) if p
        )
        env["PYTHONSAFEPATH"] = "1"
        proc = subprocess.run(
            [sys.executable, "-m", "market.sim", "--seed", "7",
             "--tasks", "30"],
            capture_output=True, text=True, cwd=REPO_ROOT, env=env,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(set(payload), EXPECTED_KEYS)
        self.assertEqual(payload["tasks"], 30)
        self.assertEqual(payload, run_simulation(seed=7, n_tasks=30))


if __name__ == "__main__":
    unittest.main()
