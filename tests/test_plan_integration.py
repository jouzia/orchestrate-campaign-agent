import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))

from agent import plan


class FakeEvidenceStore:
    def __init__(self, ads, delivery_rows, outcomes, secondary, limits=None):
        self._ads = ads
        self._delivery_rows = delivery_rows
        self._outcomes = outcomes
        self._secondary = secondary
        self._limits = limits or {}

    def scopes(self, case_id):
        return [{"scope_id": "scope_1", "eligible": 1, "max_spend_usd": 200.0}]

    def ads(self, campaign_id):
        return self._ads

    def deliveries(self, scope_id, ad_id, cutoff):
        return [row for row in self._delivery_rows if row["ad_id"] == ad_id]

    def outcome(self, delivery_id, event, cutoff):
        return self._outcomes.get(delivery_id)

    def secondary(self, delivery_id, metric, cutoff):
        return self._secondary.get(delivery_id)

    def limits(self, scope_id, ad_id, cutoff):
        return self._limits.get(ad_id, [])

    def comparisons(self, delivery_ids, cutoff):
        return []

    def segments(self, delivery_ids, cutoff):
        return []


def request(question="", objective="max_confirmed_outcomes", budget=100.0):
    return {
        "case_id": "case_test",
        "as_of": "2026-12-01",
        "campaign_id": "campaign_test",
        "success_event": "purchase",
        "secondary_metric": "refund_rate",
        "secondary_operator": "<=",
        "secondary_limit_pct": 10,
        "budget_usd": budget,
        "incentive_cost_usd": 1.0,
        "objective": objective,
        "question": question,
    }


def evidence_store(ad_specs, limits=None):
    ads = []
    deliveries = []
    outcomes = {}
    secondary = {}
    for index, (ad_id, spend, count) in enumerate(ad_specs):
        ads.append({"ad_id": ad_id, "brand": "Test", "campaign_id": "campaign_test"})
        delivery_id = "delivery_" + str(index)
        deliveries.append({"delivery_id": delivery_id, "ad_id": ad_id, "spend_usd": spend})
        outcomes[delivery_id] = {"count": count, "report_id": "outcome_" + str(index)}
        secondary[delivery_id] = {
            "numerator": 5, "denominator": 100, "report_id": "secondary_" + str(index)
        }
    return FakeEvidenceStore(ads, deliveries, outcomes, secondary, limits)


class PlanIntegrationTests(unittest.TestCase):
    def test_plan_ranks_by_objective_before_spending_budget(self):
        db = evidence_store([
            ("ad_1", 10.0, 5),
            ("ad_2", 100.0, 20),
        ])
        volume_result = plan(
            request(objective="max_confirmed_outcomes", budget=100.0), db, ROOT
        )
        cost_result = plan(
            request(objective="cost_per_outcome", budget=100.0), db, ROOT
        )
        self.assertEqual(
            json.loads(volume_result["allocations_json"])[0]["ad_variant_id"],
            "ad_2",
        )
        self.assertEqual(
            json.loads(cost_result["allocations_json"])[0]["ad_variant_id"],
            "ad_1",
        )

    def test_hold_budget_rationale_identifies_spend_cap_constraints(self):
        limits = {
            "ad_1": [{
                "limit_id": "limit_zero",
                "max_spend_usd": 0.0,
                "remaining_capacity": 0.0,
                "reason": "No approved spend capacity",
            }]
        }
        db = evidence_store([("ad_1", 100.0, 20)], limits)
        result = plan(request(), db, ROOT)
        self.assertEqual(json.loads(result["allocations_json"]), [])
        self.assertIn("requested objective", result["rationale"])
        self.assertIn("spend-cap", result["rationale"])
        self.assertIn("booking size", result["rationale"])

    def test_shared_cap_limits_combined_ad_allocations(self):
        db = evidence_store([
            ("ad_1", 100.0, 20),
            ("ad_2", 100.0, 10),
        ])
        result = plan(
            request("A shared cap covers ad_1 and ad_2 together. "
                    "Published and effective on 2026-01-01 was $60."),
            db, ROOT,
        )
        allocations = json.loads(result["allocations_json"])
        self.assertEqual(allocations, [{
            "ad_variant_id": "ad_1",
            "scope": {"scope_id": "scope_1"},
            "allocation_usd": 60.0,
        }])
        self.assertEqual(float(result["unallocated_budget_usd"]), 40.0)

    def test_full_budget_reservation_funds_only_best_positive_alternative(self):
        limits = {
            "ad_1": [{
                "limit_id": "limit_1",
                "max_spend_usd": 200.0,
                "remaining_capacity": 200.0,
                "reason": "Signed account finance terms: Contribution is $9.20 per qualifying order",
            }],
            "ad_2": [{
                "limit_id": "limit_2",
                "max_spend_usd": 200.0,
                "remaining_capacity": 200.0,
                "reason": "Signed account finance terms: Contribution is $9.20 per qualifying order",
            }],
        }
        db = evidence_store([
            ("ad_1", 100.0, 20),
            ("ad_2", 100.0, 15),
        ], limits)
        result = plan(
            request("Compare full-budget alternatives using signed account terms.",
                    objective="net_value", budget=100.0),
            db, ROOT,
        )
        allocations = json.loads(result["allocations_json"])
        metrics = json.loads(result["decision_metrics_json"])
        self.assertEqual(len(allocations), 1)
        self.assertEqual(allocations[0]["ad_variant_id"], "ad_1")
        self.assertEqual(allocations[0]["allocation_usd"], 100.0)
        self.assertEqual(float(result["unallocated_budget_usd"]), 0.0)
        selected = next(row for row in metrics if row["ad_variant_id"] == "ad_1")
        self.assertEqual(selected["primary"]["projected_qualifying_outcomes"], 20)
        self.assertEqual(selected["primary"]["projected_net_contribution_usd"], 64.0)

    def test_latest_ad_cap_and_independent_scope_cap_both_apply(self):
        limits = {
            "ad_1": [
                {"limit_id": "latest", "max_spend_usd": 80.0,
                 "remaining_capacity": None, "reason": "Latest approval"},
                {"limit_id": "older", "max_spend_usd": 120.0,
                 "remaining_capacity": None, "reason": "Older approval"},
            ]
        }
        db = evidence_store([("ad_1", 100.0, 20)], limits)
        db.scopes = lambda case_id: [
            {"scope_id": "scope_1", "eligible": 1, "max_spend_usd": 55.0}
        ]
        result = plan(request(), db, ROOT)
        allocations = json.loads(result["allocations_json"])
        self.assertEqual(len(allocations), 1)
        self.assertEqual(allocations[0]["allocation_usd"], 55.0)
        self.assertEqual(float(result["unallocated_budget_usd"]), 45.0)


    def test_confirmed_zero_outcomes_plus_missing_report_is_partial_not_unavailable(self):
        db = evidence_store([
            ("ad_1", 50.0, 0),
            ("ad_1", 50.0, 5),
        ])
        db._outcomes.pop("delivery_1")
        result = plan(request(), db, ROOT)
        self.assertEqual(json.loads(result["allocations_json"]), [])
        metric = json.loads(result["decision_metrics_json"])[0]
        self.assertEqual(metric["primary"]["status"], "partial_window")
        self.assertEqual(metric["qualifying_outcomes"], 0)


    def test_future_dated_contribution_terms_cannot_be_used(self):
        db = evidence_store([("ad_1", 100.0, 20)])
        result = plan(
            request(
                "Terms effective on 2026-12-10 are $8.00 per qualifying unit for ad_1.",
                objective="net_value",
            ),
            db, ROOT,
        )
        self.assertEqual(json.loads(result["allocations_json"]), [])
        metric = json.loads(result["decision_metrics_json"])[0]
        self.assertIsNone(metric["primary"]["value"])

    def test_signed_contribution_terms_respect_incentive_credit_wording(self):
        db = evidence_store([("ad_1", 100.0, 20)])
        result = plan(
            request(
                "Terms effective on 2026-11-10 are $8.00 per qualifying unit for ad_1. "
                "These amounts already reflect returns and offer credits.",
                objective="net_value",
            ),
            db, ROOT,
        )
        metric = json.loads(result["decision_metrics_json"])[0]
        self.assertEqual(metric["primary"]["value"], 160.0)
        self.assertEqual(json.loads(result["allocations_json"])[0]["allocation_usd"], 100.0)

    def test_pending_secondary_measurement_cannot_be_funded(self):
        db = evidence_store([("ad_1", 100.0, 20)])
        db._secondary["delivery_0"] = {
            "numerator": None, "denominator": 0,
            "settles_on": "2026-12-10", "report_id": "secondary_pending",
        }
        result = plan(request(), db, ROOT)
        self.assertEqual(json.loads(result["allocations_json"]), [])
        metric = json.loads(result["decision_metrics_json"])[0]
        self.assertEqual(metric["secondary"]["status"], "pending")
        self.assertIsNone(metric["secondary"]["meets_limit"])


    def test_ab_comparison_distinguishes_missing_from_unsettled_outcomes(self):
        db = evidence_store([
            ("ad_1", 50.0, 0),
            ("ad_2", 50.0, 5),
        ])
        db._outcomes.pop("delivery_0")
        db._outcomes["delivery_1"] = {
            "count": None,
            "settles_on": "2026-12-10",
            "report_id": "outcome_pending",
        }
        db.comparisons = lambda delivery_ids, cutoff: [
            {
                "comparison_id": "comparison_1",
                "arm_id": "arm_missing",
                "delivery_id": "delivery_0",
                "changed_element": "control",
                "held_fixed": "audience and placement",
            },
            {
                "comparison_id": "comparison_1",
                "arm_id": "arm_pending",
                "delivery_id": "delivery_1",
                "changed_element": "treatment",
                "held_fixed": "audience and placement",
            },
        ]

        result = plan(request(), db, ROOT)
        comparison = json.loads(result["comparisons_json"])[0]
        self.assertEqual(
            comparison["outcome_statuses"],
            {"arm_missing": "unavailable", "arm_pending": "pending"},
        )
        self.assertIn("outcomes=unavailable (confirmed=0)", comparison["finding"])
        self.assertIn("outcomes=pending (confirmed=0)", comparison["finding"])


    def test_ab_zero_outcome_report_counts_as_confirmed_evidence(self):
        db = evidence_store([
            ("ad_1", 50.0, 0),
            ("ad_1", 50.0, 5),
            ("ad_2", 50.0, 5),
        ])
        db._outcomes.pop("delivery_1")
        db.comparisons = lambda delivery_ids, cutoff: [
            {
                "comparison_id": "comparison_zero",
                "arm_id": "arm_partial",
                "delivery_id": "delivery_0",
                "changed_element": "control",
                "held_fixed": "audience and placement",
            },
            {
                "comparison_id": "comparison_zero",
                "arm_id": "arm_partial",
                "delivery_id": "delivery_1",
                "changed_element": "control",
                "held_fixed": "audience and placement",
            },
            {
                "comparison_id": "comparison_zero",
                "arm_id": "arm_confirmed",
                "delivery_id": "delivery_2",
                "changed_element": "treatment",
                "held_fixed": "audience and placement",
            },
        ]
        result = plan(request(), db, ROOT)
        comparison = json.loads(result["comparisons_json"])[0]
        self.assertEqual(
            comparison["outcome_statuses"],
            {"arm_partial": "partial_window", "arm_confirmed": "confirmed"},
        )
        self.assertIn("outcomes=partial_window (confirmed=0)", comparison["finding"])

    def test_ab_secondary_summary_distinguishes_all_evidence_states(self):
        db = evidence_store([
            ("ad_1", 20.0, 4),
            ("ad_1", 20.0, 3),
            ("ad_2", 20.0, 5),
            ("ad_3", 20.0, 5),
            ("ad_4", 20.0, 5),
        ])
        db._secondary.pop("delivery_1")
        db._outcomes.pop("delivery_1")
        db._secondary.pop("delivery_4")
        db._secondary["delivery_2"] = {
            "numerator": None, "denominator": 0,
            "settles_on": "2026-12-10", "report_id": "secondary_pending",
        }
        db.comparisons = lambda delivery_ids, cutoff: [
            {
                "comparison_id": "comparison_secondary",
                "arm_id": "arm_partial",
                "delivery_id": "delivery_0",
                "changed_element": "control",
                "held_fixed": "audience and placement",
            },
            {
                "comparison_id": "comparison_secondary",
                "arm_id": "arm_partial",
                "delivery_id": "delivery_1",
                "changed_element": "control",
                "held_fixed": "audience and placement",
            },
            {
                "comparison_id": "comparison_secondary",
                "arm_id": "arm_pending",
                "delivery_id": "delivery_2",
                "changed_element": "variant A",
                "held_fixed": "audience and placement",
            },
            {
                "comparison_id": "comparison_secondary",
                "arm_id": "arm_confirmed",
                "delivery_id": "delivery_3",
                "changed_element": "variant B",
                "held_fixed": "audience and placement",
            },
            {
                "comparison_id": "comparison_secondary",
                "arm_id": "arm_unavailable",
                "delivery_id": "delivery_4",
                "changed_element": "variant C",
                "held_fixed": "audience and placement",
            },
        ]
        result = plan(request(), db, ROOT)
        comparison = json.loads(result["comparisons_json"])[0]
        self.assertEqual(
            comparison["secondary_statuses"],
            {
                "arm_partial": "partial_window",
                "arm_pending": "pending",
                "arm_confirmed": "confirmed",
                "arm_unavailable": "unavailable",
            },
        )
        self.assertIn("outcomes=partial_window (confirmed=4)", comparison["finding"])
        self.assertIn("cost/outcome=n/a (partial_window outcomes)", comparison["finding"])
        self.assertIn("partial_window (available_denominator=100)", comparison["finding"])
        self.assertIn("pending (available_denominator=0)", comparison["finding"])
        self.assertIn("unavailable (available_denominator=0)", comparison["finding"])
        self.assertIn("cost/outcome=4.00", comparison["finding"])
        self.assertIn("refund_rate=5.00%", comparison["finding"])

    def test_shared_cap_is_enforced_across_different_scopes(self):
        limits = {
            "ad_1": [{"limit_id": "limit_1", "max_spend_usd": 30.0,
                      "remaining_capacity": None, "reason": "Ad cap"}],
            "ad_2": [{"limit_id": "limit_2", "max_spend_usd": 30.0,
                      "remaining_capacity": None, "reason": "Ad cap"}],
        }
        db = evidence_store([("ad_1", 100.0, 20), ("ad_2", 100.0, 10)], limits)
        db.scopes = lambda case_id: [
            {"scope_id": "scope_1", "eligible": 1, "max_spend_usd": 200.0},
            {"scope_id": "scope_2", "eligible": 1, "max_spend_usd": 200.0},
        ]
        scoped_rows = [
            {"delivery_id": "delivery_0", "ad_id": "ad_1",
             "scope_id": "scope_1", "spend_usd": 100.0},
            {"delivery_id": "delivery_1", "ad_id": "ad_2",
             "scope_id": "scope_2", "spend_usd": 100.0},
        ]
        db.deliveries = lambda scope_id, ad_id, cutoff: [
            row for row in scoped_rows
            if row["scope_id"] == scope_id and row["ad_id"] == ad_id
        ]

        result = plan(
            request("A shared cap covers ad_1 and ad_2 together. "
                    "Published and effective on 2026-01-01 was $50."),
            db, ROOT,
        )
        allocations = json.loads(result["allocations_json"])
        self.assertEqual(
            [(row["ad_variant_id"], row["scope"]["scope_id"], row["allocation_usd"])
             for row in allocations],
            [("ad_1", "scope_1", 30.0), ("ad_2", "scope_2", 20.0)],
        )
        self.assertEqual(float(result["unallocated_budget_usd"]), 50.0)

    def test_multiple_ads_compete_for_one_scope_cap(self):
        limits = {
            "ad_1": [{"limit_id": "limit_1", "max_spend_usd": 40.0,
                      "remaining_capacity": None, "reason": "Ad cap"}],
            "ad_2": [{"limit_id": "limit_2", "max_spend_usd": 40.0,
                      "remaining_capacity": None, "reason": "Ad cap"}],
        }
        db = evidence_store([("ad_1", 100.0, 20), ("ad_2", 100.0, 10)], limits)
        db.scopes = lambda case_id: [
            {"scope_id": "scope_1", "eligible": 1, "max_spend_usd": 55.0}
        ]
        result = plan(request(), db, ROOT)
        allocations = json.loads(result["allocations_json"])
        self.assertEqual(
            [(row["ad_variant_id"], row["allocation_usd"]) for row in allocations],
            [("ad_1", 40.0), ("ad_2", 15.0)],
        )
        self.assertEqual(float(result["unallocated_budget_usd"]), 45.0)

    def test_allocation_respects_exact_decimal_cent_cap(self):
        limits = {
            "ad_1": [{"limit_id": "limit_1", "max_spend_usd": 12.34,
                      "remaining_capacity": None, "reason": "Cent-boundary cap"}],
        }
        db = evidence_store([("ad_1", 100.0, 20)], limits)
        db.scopes = lambda case_id: [
            {"scope_id": "scope_1", "eligible": 1, "max_spend_usd": 12.34}
        ]
        result = plan(request(budget=50.0), db, ROOT)
        allocations = json.loads(result["allocations_json"])
        self.assertEqual(len(allocations), 1)
        self.assertEqual(allocations[0]["allocation_usd"], 12.34)
        self.assertEqual(float(result["unallocated_budget_usd"]), 37.66)

    def test_fractional_cent_cap_is_rounded_down_not_overrun(self):
        limits = {
            "ad_1": [{"limit_id": "limit_1", "max_spend_usd": 12.345,
                      "remaining_capacity": None, "reason": "Fractional-cent cap"}],
        }
        db = evidence_store([("ad_1", 100.0, 20)], limits)
        db.scopes = lambda case_id: [
            {"scope_id": "scope_1", "eligible": 1, "max_spend_usd": 12.345}
        ]
        result = plan(request(budget=50.0), db, ROOT)
        allocations = json.loads(result["allocations_json"])
        self.assertEqual(len(allocations), 1)
        self.assertEqual(allocations[0]["allocation_usd"], 12.34)
        self.assertLessEqual(allocations[0]["allocation_usd"], 12.345)
        self.assertEqual(float(result["unallocated_budget_usd"]), 37.66)

if __name__ == "__main__":
    unittest.main()
