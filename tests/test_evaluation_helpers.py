import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
sys.path.insert(0, str(ROOT / "code" / "evaluation"))

from agent import parse_shared_cap

from evaluation_helpers import (
    SUPPORTED_OBJECTIVES,
    has_fundable_full_budget_alternative,
    objective_order_is_valid,
    normalize_allocations,
    index_decision_metrics,
    normalize_evidence_refs,
    validate_evidence_source_ids,
)


def metric(ad_id="ad_1", scope_id="scope_1", value=25.0):
    return {
        "ad_variant_id": ad_id,
        "scope": {"scope_id": scope_id},
        "qualifying_outcomes": 5,
        "primary": {"status": "confirmed", "value": value},
        "secondary": {"status": "confirmed", "meets_limit": True},
    }


class EvaluationHelperTests(unittest.TestCase):
    def setUp(self):
        self.scopes = {
            "scope_1": {"scope_id": "scope_1", "eligible": 1, "max_spend_usd": 150.0}
        }
        self.ad_caps = {("scope_1", "ad_1"): 120.0}
        self.ads = {"ad_1"}

    def test_positive_alternative_is_fundable_when_every_constraint_allows_budget(self):
        self.assertTrue(has_fundable_full_budget_alternative(
            [metric()], 100.0, self.scopes, self.ad_caps, [], None, self.ads
        ))

    def test_ineligible_scope_blocks_full_budget_alternative(self):
        scopes = {"scope_1": dict(self.scopes["scope_1"], eligible=0)}
        self.assertFalse(has_fundable_full_budget_alternative(
            [metric()], 100.0, scopes, self.ad_caps, [], None, self.ads
        ))

    def test_scope_and_ad_caps_must_each_cover_full_budget(self):
        low_scope = {"scope_1": dict(self.scopes["scope_1"], max_spend_usd=99.99)}
        self.assertFalse(has_fundable_full_budget_alternative(
            [metric()], 100.0, low_scope, self.ad_caps, [], None, self.ads
        ))
        low_ad = {("scope_1", "ad_1"): 99.99}
        self.assertFalse(has_fundable_full_budget_alternative(
            [metric()], 100.0, self.scopes, low_ad, [], None, self.ads
        ))

    def test_caps_equal_to_full_budget_are_sufficient(self):
        scopes = {"scope_1": dict(self.scopes["scope_1"], max_spend_usd=100.0)}
        ad_caps = {("scope_1", "ad_1"): 100.0}
        self.assertTrue(has_fundable_full_budget_alternative(
            [metric()], 100.0, scopes, ad_caps, ["ad_1"], 100.0, self.ads
        ))

    def test_shared_cap_only_blocks_ads_covered_by_that_cap(self):
        self.assertFalse(has_fundable_full_budget_alternative(
            [metric()], 100.0, self.scopes, self.ad_caps,
            ["ad_1", "ad_2"], 99.99, self.ads
        ))
        self.assertTrue(has_fundable_full_budget_alternative(
            [metric(ad_id="ad_2")], 100.0, self.scopes,
            {("scope_1", "ad_2"): 120.0}, ["ad_1"], 99.99,
            {"ad_2"}
        ))

    def test_unconfirmed_or_guardrail_failing_metrics_are_not_fundable(self):
        pending = metric()
        pending["primary"]["status"] = "pending"
        guardrail = metric()
        guardrail["secondary"]["meets_limit"] = False
        non_campaign = metric(ad_id="ad_2")
        self.assertFalse(has_fundable_full_budget_alternative(
            [pending, guardrail, non_campaign], 100.0,
            self.scopes, self.ad_caps, [], None, self.ads
        ))

    def test_malformed_metric_shapes_do_not_crash_fundability_check(self):
        malformed = [
            {"ad_variant_id": "ad_1", "scope": None, "primary": {}, "secondary": {}},
            {"ad_variant_id": "ad_1", "scope": {"scope_id": "scope_1"},
             "primary": None, "secondary": {}},
        ]
        self.assertFalse(has_fundable_full_budget_alternative(
            malformed, 100.0, self.scopes, self.ad_caps, [], None, self.ads
        ))

    def test_non_finite_or_boolean_metrics_are_not_fundable(self):
        for value in (float("nan"), float("inf"), True):
            self.assertFalse(has_fundable_full_budget_alternative(
                [metric(value=value)], 100.0, self.scopes, self.ad_caps, [], None, self.ads
            ))
        self.assertFalse(has_fundable_full_budget_alternative(
            [metric()], float("inf"), self.scopes, self.ad_caps, [], None, self.ads
        ))

    def test_evaluator_exposes_only_supported_objectives(self):
        self.assertEqual(
            SUPPORTED_OBJECTIVES,
            {"max_confirmed_outcomes", "net_value", "cost_per_outcome"},
        )

    def test_objective_order_validation_uses_correct_direction(self):
        self.assertTrue(objective_order_is_valid([12, 8, 3], "max_confirmed_outcomes"))
        self.assertTrue(objective_order_is_valid([12, 8, 3], "net_value"))
        self.assertTrue(objective_order_is_valid([3, 8, 12], "cost_per_outcome"))
        self.assertFalse(objective_order_is_valid([3, 8, 12], "net_value"))

    def test_objective_order_rejects_non_finite_and_boolean_values(self):
        self.assertFalse(objective_order_is_valid([10, float("nan")], "net_value"))
        self.assertFalse(objective_order_is_valid([10, float("inf")], "net_value"))
        self.assertFalse(objective_order_is_valid([10, True], "net_value"))

    def test_evaluator_rejects_unsupported_objectives(self):
        self.assertFalse(objective_order_is_valid([1, 2], "click_through_rate"))

    def test_shared_cap_parser_uses_latest_effective_date_not_future_terms(self):
        ids, cap = parse_shared_cap(
            "Shared cap covers ad_1 and ad_2 together. "
            "2026-01-01 was $80. 2026-12-01 is $20. 2027-01-01 is $5.",
            "2026-12-15",
        )
        self.assertEqual(ids, ["ad_1", "ad_2"])
        self.assertEqual(cap, 20.0)

    def test_allocation_normalizer_rejects_boolean_amounts(self):
        rows, errors = normalize_allocations([{
            "ad_variant_id": "ad_1", "scope": {"scope_id": "scope_1"},
            "allocation_usd": True,
        }])
        self.assertEqual(rows, [])
        self.assertEqual(len(errors), 1)


    def test_evidence_refs_validate_shape_and_allocation_identity_links(self):
        allocations = [{
            "ad_variant_id": "ad_1",
            "scope": {"scope_id": "scope_1"},
            "allocation_usd": 25.0,
        }]
        refs, errors = normalize_evidence_refs([
            {"source_id": "ad_1", "detail": "Campaign ad."},
            {"source_id": "scope_1", "detail": "Eligible scope."},
            {"source_id": "report_1", "detail": "Confirmed outcome report."},
        ], allocations)
        self.assertEqual(len(refs), 3)
        self.assertEqual(errors, [])

    def test_evidence_refs_reject_malformed_duplicate_and_unlinked_records(self):
        allocations = [{
            "ad_variant_id": "ad_1",
            "scope": {"scope_id": "scope_1"},
            "allocation_usd": 25.0,
        }]
        refs, errors = normalize_evidence_refs([
            None,
            {"source_id": "", "detail": "Missing ID."},
            {"source_id": "report_1", "detail": "Original report."},
            {"source_id": "report_1", "detail": "Duplicate."},
            {"source_id": "report_2", "detail": ""},
        ], allocations)
        self.assertEqual(refs, [{"source_id": "report_1", "detail": "Original report."}])
        self.assertEqual(len(errors), 6)
        self.assertTrue(any("ad_variant_id is missing" in error for error in errors))
        self.assertTrue(any("scope_id is missing" in error for error in errors))


    def test_metric_index_rejects_invalid_numeric_and_status_fields(self):
        malformed = []
        for value in ("not-a-number", True, float("nan"), float("inf")):
            malformed.append(metric(value=value))
        bad_secondary = metric()
        bad_secondary["secondary"]["value"] = "invalid"
        malformed.append(bad_secondary)
        bad_status = metric()
        bad_status["secondary"]["meets_limit"] = "yes"
        malformed.append(bad_status)
        boolean_like_status = metric()
        boolean_like_status["secondary"]["meets_limit"] = 1
        malformed.append(boolean_like_status)
        indexed, errors = index_decision_metrics(malformed)
        self.assertEqual(indexed, {})
        self.assertEqual(len(errors), len(malformed))


    def test_evidence_refs_must_resolve_to_known_source_ids(self):
        refs = [
            {"source_id": "ad_1", "detail": "Campaign ad."},
            {"source_id": "report_1", "detail": "Outcome report."},
            {"source_id": "unknown_1", "detail": "Unverified record."},
        ]
        errors = validate_evidence_source_ids(refs, {"ad_1", "report_1"})
        self.assertEqual(len(errors), 1)
        self.assertIn("unknown_1", errors[0])

    def test_evidence_refs_accept_empty_source_set_when_no_refs(self):
        self.assertEqual(validate_evidence_source_ids([], set()), [])


    def test_full_budget_alternative_requires_confirmed_secondary_measurement(self):
        row = metric()
        row["primary"].update({"status": "confirmed", "value": 12.0})
        row["qualifying_outcomes"] = 2
        row["secondary"].update({"status": "pending", "meets_limit": True})
        self.assertFalse(has_fundable_full_budget_alternative(
            [row], 50.0, {"scope_1": {"eligible": True, "max_spend_usd": 100.0}},
            {("scope_1", "ad_1"): 100.0}, [], None, {"ad_1"}
        ))


if __name__ == "__main__":
    unittest.main()
