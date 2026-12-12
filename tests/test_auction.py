"""Tests for market.auction: eligibility, scoring, tie-breaks, no award."""

import unittest

from market.auction import bid_score, clear_auction
from market.protocol import Bid, CapabilityAd, Task


def make_task(budget=100, skill="math", task_id="t1"):
    return Task(
        task_id=task_id,
        skill=skill,
        payload="2+3",
        budget=budget,
        deadline_ticks=10,
    )


def ad(agent_id, skills=("math",), capacity=1, base_price=50):
    return CapabilityAd(
        agent_id=agent_id, skills=skills, capacity=capacity, base_price=base_price
    )


def bid(seller_id, price, eta_ticks=1, task_id="t1"):
    return Bid(task_id=task_id, seller_id=seller_id, price=price, eta_ticks=eta_ticks)


class TestBidScore(unittest.TestCase):
    def test_score_formula(self):
        self.assertEqual(bid_score(50, 0.5), 100.0)
        self.assertEqual(bid_score(50, 1.0), 50.0)
        self.assertAlmostEqual(bid_score(30, 0.25), 120.0)

    def test_reputation_floor(self):
        # Reputation below 0.05 (including 0) is floored at 0.05.
        self.assertEqual(bid_score(10, 0.0), 200.0)
        self.assertEqual(bid_score(10, 0.01), 200.0)
        self.assertEqual(bid_score(10, 0.05), 200.0)


class TestEligibility(unittest.TestCase):
    def test_cheapest_eligible_wins_at_equal_reputation(self):
        ads = {"s1": ad("s1"), "s2": ad("s2")}
        award = clear_auction(make_task(), ads, [bid("s1", 80), bid("s2", 60)], {})
        self.assertIsNotNone(award)
        self.assertEqual(award.seller_id, "s2")
        self.assertEqual(award.price, 60)  # first-price: winner pays its bid
        self.assertEqual(award.task_id, "t1")
        self.assertEqual(award.score, bid_score(60, 0.5))

    def test_bid_over_budget_ineligible(self):
        ads = {"s1": ad("s1"), "s2": ad("s2")}
        award = clear_auction(
            make_task(budget=50), ads, [bid("s1", 51), bid("s2", 50)], {}
        )
        self.assertEqual(award.seller_id, "s2")  # price == budget is eligible

    def test_seller_without_skill_ineligible(self):
        ads = {"s1": ad("s1", skills=("text",)), "s2": ad("s2", skills=("math", "text"))}
        award = clear_auction(make_task(skill="math"), ads, [bid("s1", 10), bid("s2", 90)], {})
        self.assertEqual(award.seller_id, "s2")

    def test_unknown_seller_ineligible(self):
        ads = {"s1": ad("s1")}
        award = clear_auction(make_task(), ads, [bid("ghost", 10), bid("s1", 90)], {})
        self.assertEqual(award.seller_id, "s1")

    def test_bid_for_other_task_ignored(self):
        ads = {"s1": ad("s1"), "s2": ad("s2")}
        award = clear_auction(
            make_task(task_id="t1"),
            ads,
            [bid("s1", 10, task_id="t2"), bid("s2", 90, task_id="t1")],
            {},
        )
        self.assertEqual(award.seller_id, "s2")

    def test_no_eligible_bid_returns_none(self):
        ads = {"s1": ad("s1", skills=("text",)), "s2": ad("s2")}
        # s1 lacks the skill; s2 is over budget.
        award = clear_auction(make_task(budget=50), ads, [bid("s1", 10), bid("s2", 51)], {})
        self.assertIsNone(award)

    def test_no_bids_returns_none(self):
        self.assertIsNone(clear_auction(make_task(), {"s1": ad("s1")}, [], {}))


class TestReputationAdjustedWinner(unittest.TestCase):
    def test_trusted_seller_beats_cheaper_untrusted(self):
        ads = {"cheap": ad("cheap"), "trusted": ad("trusted")}
        bids = [bid("cheap", 40), bid("trusted", 60)]
        reputations = {"cheap": 0.1, "trusted": 1.0}
        # scores: cheap 40/0.1=400, trusted 60/1.0=60 -> trusted wins.
        award = clear_auction(make_task(), ads, bids, reputations)
        self.assertEqual(award.seller_id, "trusted")
        self.assertEqual(award.price, 60)
        self.assertEqual(award.score, 60.0)

    def test_missing_reputation_defaults_to_half(self):
        ads = {"known": ad("known"), "newcomer": ad("newcomer")}
        bids = [bid("known", 50), bid("newcomer", 50)]
        # known score 50/0.25=200; newcomer 50/0.5=100 -> newcomer wins.
        award = clear_auction(make_task(), ads, bids, {"known": 0.25})
        self.assertEqual(award.seller_id, "newcomer")
        self.assertEqual(award.score, 100.0)

    def test_zero_reputation_uses_floor_not_division_by_zero(self):
        ads = {"s1": ad("s1")}
        award = clear_auction(make_task(), ads, [bid("s1", 10)], {"s1": 0.0})
        self.assertEqual(award.score, 200.0)


class TestTieBreaks(unittest.TestCase):
    def test_lower_eta_wins_on_score_tie(self):
        ads = {"slow": ad("slow"), "fast": ad("fast")}
        bids = [bid("slow", 50, eta_ticks=5), bid("fast", 50, eta_ticks=2)]
        award = clear_auction(make_task(), ads, bids, {})
        self.assertEqual(award.seller_id, "fast")

    def test_seller_id_lexicographic_on_full_tie(self):
        ads = {"zeta": ad("zeta"), "alpha": ad("alpha"), "mid": ad("mid")}
        bids = [
            bid("zeta", 50, eta_ticks=3),
            bid("alpha", 50, eta_ticks=3),
            bid("mid", 50, eta_ticks=3),
        ]
        award = clear_auction(make_task(), ads, bids, {})
        self.assertEqual(award.seller_id, "alpha")

    def test_score_beats_eta(self):
        # A better score wins even with a worse eta: eta only breaks ties.
        ads = {"s1": ad("s1"), "s2": ad("s2")}
        bids = [bid("s1", 40, eta_ticks=9), bid("s2", 50, eta_ticks=1)]
        award = clear_auction(make_task(), ads, bids, {})
        self.assertEqual(award.seller_id, "s1")

    def test_tie_break_is_order_independent(self):
        ads = {"b": ad("b"), "a": ad("a")}
        forward = clear_auction(make_task(), ads, [bid("b", 50, 2), bid("a", 50, 2)], {})
        reverse = clear_auction(make_task(), ads, [bid("a", 50, 2), bid("b", 50, 2)], {})
        self.assertEqual(forward.seller_id, reverse.seller_id)
        self.assertEqual(forward.seller_id, "a")


if __name__ == "__main__":
    unittest.main()
