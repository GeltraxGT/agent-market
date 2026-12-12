"""Tests for market.escrow and market.reputation."""

import unittest

from market.escrow import EscrowLedger
from market.reputation import ReputationBook


class TestEscrowFundAndDeposit(unittest.TestCase):
    def test_balances_start_at_zero(self):
        ledger = EscrowLedger()
        self.assertEqual(ledger.balance("buyer"), 0)
        self.assertEqual(ledger.balance("never-seen"), 0)
        self.assertEqual(ledger.total_credits(), 0)

    def test_fund_increases_balance_and_total(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 100)
        ledger.fund("buyer", 50)
        ledger.fund("other", 25)
        self.assertEqual(ledger.balance("buyer"), 150)
        self.assertEqual(ledger.balance("other"), 25)
        self.assertEqual(ledger.total_credits(), 175)

    def test_fund_non_positive_raises(self):
        ledger = EscrowLedger()
        for amount in (0, -1, -100):
            with self.assertRaises(ValueError):
                ledger.fund("buyer", amount)
        self.assertEqual(ledger.balance("buyer"), 0)

    def test_deposit_moves_balance_into_held(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 100)
        ledger.deposit("t1", "buyer", "seller", 60)
        self.assertEqual(ledger.balance("buyer"), 40)
        self.assertEqual(ledger.balance("seller"), 0)
        self.assertEqual(ledger.held("t1"), 60)

    def test_deposit_without_funds_raises_and_changes_nothing(self):
        ledger = EscrowLedger()
        with self.assertRaises(ValueError):
            ledger.deposit("t1", "buyer", "seller", 60)
        self.assertEqual(ledger.balance("buyer"), 0)
        with self.assertRaises(ValueError):
            ledger.held("t1")  # no deposit was recorded

    def test_deposit_more_than_balance_raises(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 59)
        with self.assertRaises(ValueError):
            ledger.deposit("t1", "buyer", "seller", 60)
        self.assertEqual(ledger.balance("buyer"), 59)

    def test_deposit_exact_balance_allowed(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 60)
        ledger.deposit("t1", "buyer", "seller", 60)
        self.assertEqual(ledger.balance("buyer"), 0)
        self.assertEqual(ledger.held("t1"), 60)

    def test_deposit_non_positive_raises(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 100)
        for amount in (0, -10):
            with self.assertRaises(ValueError):
                ledger.deposit("t1", "buyer", "seller", amount)
        self.assertEqual(ledger.balance("buyer"), 100)

    def test_double_deposit_raises(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 200)
        ledger.deposit("t1", "buyer", "seller", 60)
        with self.assertRaises(ValueError):
            ledger.deposit("t1", "buyer", "seller", 60)
        self.assertEqual(ledger.held("t1"), 60)
        self.assertEqual(ledger.balance("buyer"), 140)

    def test_deposit_after_settlement_raises(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 200)
        ledger.deposit("t1", "buyer", "seller", 60)
        ledger.release("t1")
        with self.assertRaises(ValueError):
            ledger.deposit("t1", "buyer", "seller", 60)


class TestEscrowReleaseAndRefund(unittest.TestCase):
    def setUp(self):
        self.ledger = EscrowLedger()
        self.ledger.fund("buyer", 100)
        self.ledger.deposit("t1", "buyer", "seller", 60)

    def test_release_pays_seller_and_returns_amount(self):
        self.assertEqual(self.ledger.release("t1"), 60)
        self.assertEqual(self.ledger.balance("seller"), 60)
        self.assertEqual(self.ledger.balance("buyer"), 40)
        self.assertEqual(self.ledger.held("t1"), 0)

    def test_refund_returns_to_buyer_and_returns_amount(self):
        self.assertEqual(self.ledger.refund("t1"), 60)
        self.assertEqual(self.ledger.balance("buyer"), 100)
        self.assertEqual(self.ledger.balance("seller"), 0)
        self.assertEqual(self.ledger.held("t1"), 0)

    def test_double_release_raises(self):
        self.ledger.release("t1")
        with self.assertRaises(ValueError):
            self.ledger.release("t1")
        self.assertEqual(self.ledger.balance("seller"), 60)  # paid once only

    def test_double_refund_raises(self):
        self.ledger.refund("t1")
        with self.assertRaises(ValueError):
            self.ledger.refund("t1")
        self.assertEqual(self.ledger.balance("buyer"), 100)  # refunded once only

    def test_refund_after_release_raises(self):
        self.ledger.release("t1")
        with self.assertRaises(ValueError):
            self.ledger.refund("t1")

    def test_release_after_refund_raises(self):
        self.ledger.refund("t1")
        with self.assertRaises(ValueError):
            self.ledger.release("t1")

    def test_unknown_task_release_refund_held_raise(self):
        for action in (self.ledger.release, self.ledger.refund, self.ledger.held):
            with self.assertRaises(ValueError):
                action("no-such-task")


class TestCreditConservation(unittest.TestCase):
    def test_total_conserved_across_deposit_release_refund(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 300)
        ledger.fund("seller", 20)
        total_after_funding = ledger.total_credits()
        self.assertEqual(total_after_funding, 320)

        ledger.deposit("t1", "buyer", "seller", 60)
        self.assertEqual(ledger.total_credits(), total_after_funding)
        ledger.deposit("t2", "buyer", "seller", 90)
        self.assertEqual(ledger.total_credits(), total_after_funding)

        ledger.release("t1")
        self.assertEqual(ledger.total_credits(), total_after_funding)
        ledger.refund("t2")
        self.assertEqual(ledger.total_credits(), total_after_funding)

        # Every credit is accounted for in final balances.
        self.assertEqual(ledger.balance("buyer"), 240)
        self.assertEqual(ledger.balance("seller"), 80)
        self.assertEqual(
            ledger.balance("buyer") + ledger.balance("seller"),
            ledger.total_credits(),
        )

    def test_failed_operations_do_not_create_or_destroy_credits(self):
        ledger = EscrowLedger()
        ledger.fund("buyer", 100)
        ledger.deposit("t1", "buyer", "seller", 60)
        for failing in (
            lambda: ledger.deposit("t1", "buyer", "seller", 10),
            lambda: ledger.deposit("t2", "buyer", "seller", 1000),
            lambda: ledger.release("unknown"),
            lambda: ledger.fund("buyer", 0),
        ):
            with self.assertRaises(ValueError):
                failing()
            self.assertEqual(ledger.total_credits(), 100)
        ledger.release("t1")
        with self.assertRaises(ValueError):
            ledger.release("t1")
        self.assertEqual(ledger.total_credits(), 100)


class TestReputation(unittest.TestCase):
    def test_default_for_unseen_agent(self):
        book = ReputationBook()
        self.assertEqual(book.get("newcomer"), 0.5)
        self.assertEqual(ReputationBook(default=0.8).get("newcomer"), 0.8)

    def test_get_does_not_record_agent(self):
        book = ReputationBook()
        book.get("ghost")
        self.assertNotIn("ghost", book.scores)

    def test_success_update(self):
        book = ReputationBook()
        # r += 0.1 * (1 - r): 0.5 -> 0.55 -> 0.595
        self.assertAlmostEqual(book.record_success("s"), 0.55)
        self.assertAlmostEqual(book.record_success("s"), 0.595)
        self.assertAlmostEqual(book.get("s"), 0.595)

    def test_failure_update(self):
        book = ReputationBook()
        # r *= 0.7: 0.5 -> 0.35
        self.assertAlmostEqual(book.record_failure("s"), 0.35)
        self.assertAlmostEqual(book.get("s"), 0.35)

    def test_cheated_update_penalised_harder_than_failure(self):
        honest = ReputationBook()
        cheater = ReputationBook()
        honest.record_failure("s")
        cheater.record_failure("s", cheated=True)
        # r *= 0.35: 0.5 -> 0.175, strictly worse than the 0.7 factor.
        self.assertAlmostEqual(cheater.get("s"), 0.175)
        self.assertLess(cheater.get("s"), honest.get("s"))

    def test_success_clamped_at_one(self):
        book = ReputationBook(default=1.0)
        self.assertEqual(book.record_success("s"), 1.0)
        book = ReputationBook()
        for _ in range(200):
            value = book.record_success("s")
            self.assertLessEqual(value, 1.0)
        self.assertAlmostEqual(book.get("s"), 1.0, places=6)

    def test_failure_clamped_at_floor(self):
        book = ReputationBook()
        for _ in range(200):
            value = book.record_failure("s", cheated=True)
            self.assertGreaterEqual(value, 0.01)
        self.assertEqual(book.get("s"), 0.01)

    def test_default_clamped(self):
        self.assertEqual(ReputationBook(default=5.0).get("s"), 1.0)
        self.assertEqual(ReputationBook(default=0.0).get("s"), 0.01)

    def test_scores_is_a_copy(self):
        book = ReputationBook()
        book.record_success("s1")
        book.record_failure("s2", cheated=True)
        scores = book.scores
        self.assertEqual(set(scores), {"s1", "s2"})
        self.assertAlmostEqual(scores["s1"], 0.55)
        self.assertAlmostEqual(scores["s2"], 0.175)
        scores["s1"] = 0.0
        scores["injected"] = 1.0
        self.assertAlmostEqual(book.get("s1"), 0.55)
        self.assertEqual(book.get("injected"), 0.5)

    def test_scores_callable_form(self):
        book = ReputationBook()
        book.record_success("s1")
        self.assertEqual(book.scores(), dict(book.scores))

    def test_agents_tracked_independently(self):
        book = ReputationBook()
        book.record_success("good")
        book.record_failure("bad", cheated=True)
        self.assertGreater(book.get("good"), 0.5)
        self.assertLess(book.get("bad"), 0.5)
        self.assertEqual(book.get("untouched"), 0.5)


if __name__ == "__main__":
    unittest.main()
