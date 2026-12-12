"""Slice C contract tests: SPEC.md + self-contained web demo.

These tests pin the deliverables named in CONTRACT.md (Slice C):
files exist, the demo loads no external resources, the required
controls/ids/labels are present, and SPEC.md carries every required
section. They read files only; they do not execute the demo.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "SPEC.md"
INDEX = ROOT / "web" / "index.html"
CSS = ROOT / "web" / "market.css"
JS = ROOT / "web" / "market.js"


def read(path):
    return path.read_text(encoding="utf-8")


class TestFilesExist(unittest.TestCase):
    def test_slice_c_files_exist_and_nonempty(self):
        for path in (SPEC, INDEX, CSS, JS):
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertTrue(path.is_file(), f"missing {path}")
                self.assertGreater(path.stat().st_size, 500, f"suspiciously small {path}")

    def test_index_references_local_assets_only(self):
        html = read(INDEX)
        self.assertIn('href="market.css"', html)
        self.assertIn('src="market.js"', html)


class TestNoExternalResources(unittest.TestCase):
    def test_no_external_urls_in_web_files(self):
        for path in (INDEX, CSS, JS):
            text = read(path)
            with self.subTest(path=path.name):
                self.assertNotRegex(text, r"https?://", "external URL found")
                self.assertNotRegex(text, r"(?:src|href)\s*=\s*[\"']//", "protocol-relative URL")
                self.assertNotRegex(text, r"@import", "CSS @import found")
                self.assertNotRegex(text, r"url\(\s*[\"']?https?", "external CSS url()")
                self.assertNotRegex(text, r"\bfetch\s*\(", "demo must not fetch")
                self.assertNotRegex(text, r"XMLHttpRequest", "demo must not use XHR")

    def test_no_external_fonts_or_trackers(self):
        combined = read(INDEX) + read(CSS) + read(JS)
        for needle in ("fonts.googleapis", "cdn.", "google-analytics", "unpkg", "jsdelivr"):
            self.assertNotIn(needle, combined)


class TestDemoContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read(INDEX)
        cls.css = read(CSS)
        cls.js = read(JS)

    def test_required_ids_present(self):
        for element_id in (
            "loading", "app", "controls", "run-toggle", "step-once",
            "reset-market", "cheater-fraction", "cheater-value", "speed",
            "status-live", "stats", "market-floor", "bid-layer",
            "current-task", "current-phase", "phase-track", "agent-grid",
            "task-feed", "simulated-label",
            "stat-completed", "stat-cheated", "stat-failed", "stat-escrow",
            "stat-mean", "stat-buyer",
        ):
            with self.subTest(id=element_id):
                self.assertIn(f'id="{element_id}"', self.html)

    def test_honest_simulated_credits_label(self):
        self.assertIn("Simulated credits only", self.html)
        self.assertIn("no real payments", self.html.lower())
        self.assertIn("Simulated credits only", self.js)

    def test_loading_state_first_and_never_blank(self):
        # Loading markup precedes the (initially hidden) app in the document.
        self.assertLess(self.html.index('id="loading"'), self.html.index('id="app"'))
        self.assertIn("Opening the market floor", self.html)
        self.assertIn('id="app" hidden', self.html)
        self.assertIn("<noscript>", self.html)
        # JS swaps loading for the app once ready.
        self.assertIn("els.loading.hidden = true", self.js)
        self.assertIn("els.app.hidden = false", self.js)

    def test_controls_run_pause_and_cheater_fraction(self):
        self.assertIn("Run market", self.html)
        self.assertIn("Pause market", self.js)
        self.assertIn('for="cheater-fraction"', self.html)
        self.assertIn("Cheater fraction", self.html)
        self.assertRegex(self.html, r'id="cheater-fraction"[^>]*type="range"')
        self.assertIn('aria-pressed', self.html)

    def test_market_floor_agents_and_feed(self):
        self.assertIn("Market floor", self.html)
        self.assertIn("Agents", self.html)
        self.assertIn("Task feed", self.html)
        # Agent cards carry reputation + credits; bids are visualised.
        self.assertIn("Reputation", self.js)
        self.assertIn("Credits", self.js)
        self.assertIn("bid-chip", self.js)
        self.assertIn("bid-chip", self.css)
        self.assertIn(".animate(", self.js)  # bids flying

    def test_simulation_mirrors_contract_rules(self):
        # Reputation-adjusted auction, escrow, verification, cheaters.
        self.assertIn("price / Math.max(reputation, 0.05)", self.js)
        self.assertIn("escrowHeld", self.js)
        self.assertIn("sha256Hex", self.js)
        self.assertIn(".slice(0, 16)", self.js)  # proof = sha256(output)[:16]
        self.assertIn("upper:", self.js)
        self.assertIn("cheater", self.js)
        # Reputation updates: success, timeout, cheating.
        self.assertIn("0.1 * (1 - winner.reputation)", self.js)
        self.assertIn("winner.reputation * 0.7", self.js)
        self.assertIn("winner.reputation * 0.35", self.js)
        # Eligibility: price <= budget and skill advertised.
        self.assertIn("b.price <= task.budget", self.js)

    def test_accessibility(self):
        self.assertIn("prefers-reduced-motion", self.css)
        self.assertIn("prefers-reduced-motion", self.js)
        self.assertIn('aria-live="polite"', self.html)
        self.assertIn(":focus-visible", self.css)
        # Status is not colour-only: words + symbols in feed and cards.
        for label in ("VERIFIED", "CHEAT CAUGHT", "TIMEOUT", "NO AWARD", "Status:"):
            self.assertIn(label, self.js)
        # Native keyboard-operable controls.
        self.assertRegex(self.html, r'<button id="run-toggle" type="button"')
        self.assertIn('<label for="speed">', self.html)


class TestSpecContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = read(SPEC)

    def test_required_sections_present(self):
        for heading in (
            "## Abstract",
            "Terminology",
            "Capability Advertisements",
            "Task Posting",
            "Bidding and Auction Clearing",
            "Escrow Lifecycle",
            "Execution and Verification",
            "Reputation",
            "Message Formats",
            "Security Considerations",
            "Honest Limits",
        ):
            with self.subTest(heading=heading):
                self.assertIn(heading, self.spec)

    def test_clearing_formula_and_tiebreaks(self):
        self.assertIn("score = price / max(reputation, 0.05)", self.spec)
        self.assertIn("first-price", self.spec.lower())
        self.assertIn("eta_ticks", self.spec)
        self.assertIn("lexicographic", self.spec)

    def test_escrow_and_verification_rules(self):
        for needle in ("fund", "deposit", "release", "refund", "total_credits()",
                       "sha256(output)", "[:16]", "upper:<text>", "ValueError"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.spec)

    def test_reputation_update_rules(self):
        self.assertIn("r += 0.1 * (1 - r)", self.spec)
        self.assertIn("r *= 0.7", self.spec)
        self.assertIn("r *= 0.35", self.spec)
        self.assertIn("[0.01, 1.0]", self.spec)
        self.assertIn("0.5", self.spec)

    def test_message_format_field_tables(self):
        for message in ("CapabilityAd", "Task", "Bid", "Award", "Result", "Verification"):
            with self.subTest(message=message):
                self.assertIn(message, self.spec)
        for field in ("agent_id", "skills", "capacity", "base_price", "task_id",
                      "payload", "budget", "deadline_ticks", "seller_id", "price",
                      "eta_ticks", "score", "output", "proof", "ok", "reason"):
            with self.subTest(field=field):
                self.assertIn(f"`{field}`", self.spec)

    def test_security_and_honest_limits(self):
        lowered = self.spec.lower()
        for needle in ("sybil", "cheating", "collusion", "simulated credits",
                       "no real payments"):
            with self.subTest(needle=needle):
                self.assertIn(needle, lowered)


if __name__ == "__main__":
    unittest.main()
