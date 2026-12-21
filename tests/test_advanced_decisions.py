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
    parse_shared_cap,
    rank_candidates,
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

    def test_shared_cap_parser_selects_latest_effective_cap(self):
        ids, cap = parse_shared_cap(
            "Shared cap covers ad_1 and ad_2 together. "
            "2026-01-01 was $80. 2026-12-01 is $20. 2027-01-01 is $5.",
            "2026-12-15",
        )
        self.assertEqual(ids, ["ad_1", "ad_2"])
        self.assertEqual(cap, 20.0)

    def test_shared_cap_parser_ignores_dated_amounts_without_shared_cap(self):
        self.assertEqual(
            parse_shared_cap("2026-01-01 was $80.", "2026-12-15"),
            ([], None),
        )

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


    def test_objective_ranking_uses_correct_direction(self):
        candidates = [
            (4, "ad_1", "scope_1", 100, 100),
            (9, "ad_2", "scope_1", 100, 100),
            (6, "ad_3", "scope_1", 100, 100),
        ]
        for objective, expected in (
            ("max_confirmed_outcomes", ["ad_2", "ad_3", "ad_1"]),
            ("net_value", ["ad_2", "ad_3", "ad_1"]),
            ("cost_per_outcome", ["ad_1", "ad_3", "ad_2"]),
        ):
            with self.subTest(objective=objective):
                ranked = rank_candidates(candidates, objective)
                self.assertEqual([row[1] for row in ranked], expected)

    def test_unsupported_objective_is_rejected_instead_of_defaulting_to_cost_order(self):
        with self.assertRaisesRegex(ValueError, "Unsupported campaign objective"):
            rank_candidates([(5, "ad_1", "scope_1", 100, 100)], "click_through_rate")

    def test_ranking_ties_are_broken_by_ad_then_scope(self):
        candidates = [
            (5, "ad_2", "scope_2", 100, 100),
            (5, "ad_1", "scope_2", 100, 100),
            (5, "ad_1", "scope_1", 100, 100),
        ]
        ranked = rank_candidates(candidates, "max_confirmed_outcomes")
        self.assertEqual(
            [(row[1], row[2]) for row in ranked],
            [("ad_1", "scope_1"), ("ad_1", "scope_2"), ("ad_2", "scope_2")],
        )

    def test_ranking_is_independent_of_candidate_input_order(self):
        candidates = [
            (3, "ad_3", "scope_1", 100, 100),
            (8, "ad_2", "scope_1", 100, 100),
            (5, "ad_1", "scope_1", 100, 100),
        ]
        forward = rank_candidates(candidates, "net_value")
        reverse = rank_candidates(list(reversed(candidates)), "net_value")
        self.assertEqual(forward, reverse)

if __name__ == "__main__":
    unittest.main()
