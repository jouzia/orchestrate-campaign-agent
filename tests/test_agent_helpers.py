import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
from agent import js, outcome_status, secondary_passes


class AgentHelperTests(unittest.TestCase):
    def test_json_serializer_is_compact_and_unicode_safe(self):
        self.assertEqual(js([{"label": "café", "value": 2}]),
                         '[{"label":"café","value":2}]')

    def test_empty_allocation_is_valid_json(self):
        self.assertEqual(json.loads(js([])), [])

    def test_boolean_and_numeric_values_are_preserved(self):
        self.assertEqual(json.loads(js({"ok": True, "count": 3})),
                         {"ok": True, "count": 3})

    def test_secondary_metric_supports_inclusive_and_exclusive_bounds(self):
        self.assertTrue(secondary_passes(10, "<=", 10))
        self.assertTrue(secondary_passes(10, ">=", 10))
        self.assertFalse(secondary_passes(10, "<", 10))
        self.assertFalse(secondary_passes(10, ">", 10))

    def test_missing_secondary_value_is_not_a_pass(self):
        self.assertIsNone(secondary_passes(None, "<=", 10))

    def test_unknown_secondary_operator_is_rejected(self):
        with self.assertRaises(ValueError):
            secondary_passes(5, "==", 5)

    def test_pending_outcome_takes_precedence_over_partial_results(self):
        self.assertEqual(outcome_status(True, True, 4), "pending")

    def test_partial_and_unavailable_outcomes_are_distinguished(self):
        self.assertEqual(outcome_status(True, False, 2), "partial_window")
        self.assertEqual(outcome_status(True, False, 0), "unavailable")

    def test_complete_outcome_evidence_is_confirmed(self):
        self.assertEqual(outcome_status(False, False, 0), "confirmed")


if __name__ == "__main__":
    unittest.main()
