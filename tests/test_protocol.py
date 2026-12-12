"""Tests for market.protocol: messages, expected_output, proof/verify."""

import hashlib
import unittest

from market.protocol import (
    Award,
    Bid,
    CapabilityAd,
    Result,
    Task,
    Verification,
    expected_output,
    make_proof,
    verify_result,
)


def make_task(payload="2+3", task_id="t1"):
    return Task(
        task_id=task_id,
        skill="math",
        payload=payload,
        budget=100,
        deadline_ticks=10,
    )


class TestDataclasses(unittest.TestCase):
    def test_capability_ad_fields_and_skill_normalisation(self):
        ad = CapabilityAd(
            agent_id="seller-1", skills=["math", "text"], capacity=3, base_price=40
        )
        self.assertEqual(ad.agent_id, "seller-1")
        self.assertEqual(ad.skills, ("math", "text"))
        self.assertEqual(ad.capacity, 3)
        self.assertEqual(ad.base_price, 40)

    def test_capability_ad_single_skill_string(self):
        ad = CapabilityAd(agent_id="s", skills="math", capacity=1, base_price=1)
        self.assertEqual(ad.skills, ("math",))

    def test_task_bid_award_result_verification_fields(self):
        task = make_task()
        bid = Bid(task_id="t1", seller_id="s1", price=30, eta_ticks=2)
        award = Award(task_id="t1", seller_id="s1", price=30, score=60.0)
        result = Result(task_id="t1", seller_id="s1", output="5", proof="abc")
        verdict = Verification(ok=True, reason="ok")
        self.assertEqual((task.skill, task.budget, task.deadline_ticks), ("math", 100, 10))
        self.assertEqual((bid.price, bid.eta_ticks), (30, 2))
        self.assertEqual((award.price, award.score), (30, 60.0))
        self.assertEqual((result.output, result.proof), ("5", "abc"))
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.reason, "ok")


class TestExpectedOutput(unittest.TestCase):
    def test_addition(self):
        self.assertEqual(expected_output("2+3"), "5")
        self.assertEqual(expected_output("0+0"), "0")
        self.assertEqual(expected_output("100+250"), "350")

    def test_addition_negative_operands(self):
        self.assertEqual(expected_output("-3+5"), "2")
        self.assertEqual(expected_output("3+-5"), "-2")
        self.assertEqual(expected_output("-3+-5"), "-8")

    def test_addition_with_whitespace(self):
        self.assertEqual(expected_output(" 7 + 8 "), "15")

    def test_upper(self):
        self.assertEqual(expected_output("upper:hello"), "HELLO")
        self.assertEqual(expected_output("upper:Hello World"), "HELLO WORLD")
        self.assertEqual(expected_output("upper:"), "")
        self.assertEqual(expected_output("upper:a+b"), "A+B")

    def test_fallback_is_sha256_prefix(self):
        for payload in ("hello", "2+3+4", "upper", "2.5+1", ""):
            expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
            self.assertEqual(expected_output(payload), expected)
            self.assertEqual(len(expected_output(payload)), 12)

    def test_deterministic(self):
        self.assertEqual(expected_output("payload"), expected_output("payload"))


class TestProofAndVerify(unittest.TestCase):
    def test_make_proof_is_sha256_prefix_16(self):
        expected = hashlib.sha256("5".encode("utf-8")).hexdigest()[:16]
        self.assertEqual(make_proof("5"), expected)
        self.assertEqual(len(make_proof("anything")), 16)

    def test_verify_ok(self):
        task = make_task("2+3")
        result = Result("t1", "s1", "5", make_proof("5"))
        verdict = verify_result(task, result)
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.reason, "ok")

    def test_verify_ok_upper_and_fallback_payloads(self):
        for payload in ("upper:abc", "some free-form payload"):
            output = expected_output(payload)
            result = Result("t1", "s1", output, make_proof(output))
            self.assertTrue(verify_result(make_task(payload), result).ok)

    def test_verify_cheat_wrong_output_with_valid_proof_of_wrong_output(self):
        # The classic cheater: wrong answer, honestly hashed.
        task = make_task("2+3")
        result = Result("t1", "cheater", "6", make_proof("6"))
        verdict = verify_result(task, result)
        self.assertFalse(verdict.ok)
        self.assertIn("wrong output", verdict.reason)

    def test_verify_bad_proof_on_correct_output(self):
        task = make_task("2+3")
        result = Result("t1", "s1", "5", "0" * 16)
        verdict = verify_result(task, result)
        self.assertFalse(verdict.ok)
        self.assertIn("bad proof", verdict.reason)

    def test_verify_wrong_output_and_bad_proof_fails(self):
        task = make_task("2+3")
        result = Result("t1", "s1", "999", "not-a-proof")
        self.assertFalse(verify_result(task, result).ok)

    def test_verify_task_mismatch_fails(self):
        task = make_task("2+3", task_id="t1")
        result = Result("other-task", "s1", "5", make_proof("5"))
        verdict = verify_result(task, result)
        self.assertFalse(verdict.ok)
        self.assertIn("mismatch", verdict.reason)

    def test_custom_checker_bool(self):
        task = make_task("2+3")
        # Output/proof would fail the built-in checks; checker decides.
        result = Result("t1", "s1", "custom", "whatever")
        self.assertTrue(verify_result(task, result, checker=lambda t, r: True).ok)
        verdict = verify_result(task, result, checker=lambda t, r: False)
        self.assertFalse(verdict.ok)
        self.assertIn("custom checker", verdict.reason)

    def test_custom_checker_receives_task_and_result(self):
        seen = {}

        def checker(task, result):
            seen["task"] = task
            seen["result"] = result
            return result.output == "5"

        task = make_task("2+3")
        result = Result("t1", "s1", "5", "ignored-under-custom-checker")
        self.assertTrue(verify_result(task, result, checker=checker).ok)
        self.assertIs(seen["task"], task)
        self.assertIs(seen["result"], result)

    def test_custom_checker_tuple_and_verification_returns(self):
        task = make_task()
        result = Result("t1", "s1", "5", make_proof("5"))
        verdict = verify_result(task, result, checker=lambda t, r: (False, "nope"))
        self.assertEqual(verdict, Verification(ok=False, reason="nope"))
        verdict = verify_result(
            task, result, checker=lambda t, r: Verification(ok=True, reason="fine")
        )
        self.assertEqual(verdict, Verification(ok=True, reason="fine"))

    def test_custom_checker_still_rejects_task_mismatch(self):
        task = make_task(task_id="t1")
        result = Result("t2", "s1", "5", make_proof("5"))
        self.assertFalse(verify_result(task, result, checker=lambda t, r: True).ok)


if __name__ == "__main__":
    unittest.main()
