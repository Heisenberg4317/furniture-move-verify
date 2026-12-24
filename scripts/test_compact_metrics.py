"""Round-trip and rejection tests for compact observations."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from compact_metrics import expand, pack
from score_verification import evaluate


class CompactMetricsTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "assets/example-observations.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))

    def test_all_metric_locations_round_trip_without_mutation(self):
        original = deepcopy(self.data)
        packed = pack(self.data)
        self.assertEqual(self.data, original)
        for obj in packed["requested_objects"]:
            for row in obj["metrics"].values():
                self.assertIsInstance(row, list)
                self.assertEqual(len(row), 5)
        self.assertEqual(packed["requested_objects"][1]["metrics"]["orientation"][:3],
                         ["not_applicable", None, "unknown"])
        self.assertIsInstance(packed["unrequested_objects"][0]["preservation"], list)
        self.assertIsInstance(packed["required_checks"][0]["result"], list)
        expanded = expand(json.loads(json.dumps(packed)))
        self.assertEqual(expanded, original)
        self.assertEqual(pack(packed), packed)
        self.assertEqual(expand(original), original)
        expanded["required_checks"][0]["result"]["evidence"].clear()
        self.assertTrue(packed["required_checks"][0]["result"][4])

    def test_unknown_fields_and_config_stay_in_place(self):
        self.data["human_verified"] = True
        self.data["config"].update(weighted_threshold=82.12345, acceptance_profile="full_move")
        self.data["provenance"]["metrics"] = {"position": ["unrelated", 123]}
        extra = {"crop": {"bounds": [2, 10, 40, 21]}, "comment": None}
        value = self.data["unrequested_objects"][0]["preservation"]
        value.update(extra)
        value.update(status="fail", score=0.123456789, evidence=[" 左图 ", "右图", "右图"])
        packed = pack(self.data)
        row = packed["unrequested_objects"][0]["preservation"]
        self.assertEqual(row, ["fail", 0.123456789, "high", value["reason_zh"], value["evidence"], extra])
        for key in ("config", "provenance", "human_verified"):
            self.assertEqual(packed[key], self.data[key])
        self.assertEqual(expand(packed), self.data)
        self.assertFalse(evaluate(expand(packed))["human_verified"])

    def test_mixed_format_preserves_unknown_and_scoring(self):
        self.data.pop("config")
        self.data["requested_objects"][0]["metrics"]["identity"].update(
            status="unknown", score=None, confidence="low", evidence=[])
        mixed = pack(self.data)
        mixed["required_checks"] = self.data["required_checks"]
        restored = expand(mixed)
        self.assertNotIn("config", restored)
        self.assertNotIn("human_verified", restored)
        self.assertEqual(evaluate(restored), evaluate(self.data))
        self.assertEqual(evaluate(restored)["verdict"], "review")

    def test_no_default_or_override_for_malformed_arrays(self):
        row = ["pass", 1, "high", "可辨", ["图1"]]
        for bad in (None, [], row[:4], row + ["extra"], row + [{}, {}],
                    row + [{"status": "fail"}], row + [{"score": 1}],
                    row[:4] + [[]], row[:4] + ["图1"], ["unknown", 0, "low", "遮挡", []],
                    ["pass", 1, "low", "不确定", ["图1"]], ["not_applicable", None, "low", "遮挡", []]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.data["required_checks"][0]["result"] = bad
                expand(self.data)

    def test_invalid_full_objects_are_rejected_too(self):
        self.data["requested_objects"][0]["metrics"]["position"].pop("score")
        for convert in (expand, pack):
            for invalid in (self.data, {}, None):
                with self.subTest(convert=convert.__name__), self.assertRaises(ValueError):
                    convert(invalid)


if __name__ == "__main__":
    unittest.main()
