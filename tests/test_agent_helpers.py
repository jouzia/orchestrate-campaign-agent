import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
from agent import js


class AgentHelperTests(unittest.TestCase):
    def test_json_serializer_is_compact_and_unicode_safe(self):
        self.assertEqual(js([{"label": "café", "value": 2}]),
                         '[{"label":"café","value":2}]')

    def test_empty_allocation_is_valid_json(self):
        self.assertEqual(json.loads(js([])), [])

    def test_boolean_and_numeric_values_are_preserved(self):
        self.assertEqual(json.loads(js({"ok": True, "count": 3})),
                         {"ok": True, "count": 3})


if __name__ == "__main__":
    unittest.main()
