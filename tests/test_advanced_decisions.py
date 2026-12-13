import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))

from agent import (
    allocation_amount,
    contributions,
    full_budget_projection,
    outcome_status,
    secondary_passes,
)


class AdvancedDecisionTests(unittest.TestCase):
    def test_dated_contribution_terms_are_parsed(self):
        terms, effective, credits_included = contributions(
            "Terms effective on 2026-07-01 are $9.20 per qualifying unit for ad_101. "
            "These amounts already reflect returns and offer credits."
        )
        self.assertEqual(terms, {"ad_101": 9.2})
        self.assertEqual(effective, "2026-07-01")
        self.assertTrue(credits_included)

    def test_full_budget_projection_floors_whole_outcomes(self):
        projected, net = full_budget_projection(135, 20, 100, 9.2, 1.2)
        self.assertEqual(projected, 27)
        self.assertEqual(net, 81.0)

    def test_full_budget_projection_rejects_zero_spend(self):
        with self.assertRaises(ValueError):
            full_budget_projection(100, 20, 0, 9.2, 1.2)

    def test_allocation_obeys_shared_and_individual_caps(self):
        self.assertEqual(allocation_amount(100, 80, 70, 60), 60)
        self.assertEqual(allocation_amount(100, 80, 70), 70)
        self.assertEqual(allocation_amount(10, 80, 70, 0), 0)

    def test_secondary_metric_thresholds(self):
        self.assertTrue(secondary_passes(10, "<=", 10))
        self.assertTrue(secondary_passes(10, ">=", 10))
        self.assertFalse(secondary_passes(10, "<", 10))
        self.assertFalse(secondary_passes(10, ">", 10))

    def test_missing_secondary_evidence_is_not_a_pass(self):
        self.assertIsNone(secondary_passes(None, "<=", 10))

    def test_invalid_secondary_operator_is_rejected(self):
        with self.assertRaises(ValueError):
            secondary_passes(5, "==", 5)

    def test_pending_outcome_precedes_partial(self):
        self.assertEqual(outcome_status(True, True, 4), "pending")

    def test_partial_and_unavailable_outcomes_are_distinguished(self):
        self.assertEqual(outcome_status(True, False, 2), "partial_window")
        self.assertEqual(outcome_status(True, False, 0), "unavailable")

    def test_complete_zero_is_a_confirmed_measurement(self):
        self.assertEqual(outcome_status(False, False, 0), "confirmed")


if __name__ == "__main__":
    unittest.main()
