"""Behavioral checks for ranking, omission, uncertainty, and group normalization."""
import copy
import json
from pathlib import Path
import unittest

from score_verification import evaluate


class VerificationTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "assets/example-observations.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))

    def test_all_requested_moves_and_preservation_pass(self):
        result = evaluate(self.data)
        self.assertEqual(result["weighted_score"]["score"], 100)
        self.assertEqual(result["verdict"], "pass")
        self.assertTrue(result["dpo_chosen_eligible"])
        self.assertFalse(result["image_evidence_verified"])

    def test_many_unrequested_objects_do_not_swamp_requested_weight(self):
        target = self.data["requested_objects"][1]
        target["metrics"]["position"].update(status="fail", score=0)
        target["failure_modes"] = ["remained_at_source"]
        original = evaluate(self.data)["weighted_score"]
        chair = self.data["unrequested_objects"][0]
        self.data["unrequested_objects"] = [dict(copy.deepcopy(chair), id=f"chair_{i}") for i in range(100)]
        result = evaluate(self.data)
        self.assertEqual(result["weighted_score"], original)
        self.assertTrue(result["clean_single_omission"])

    def test_average_can_pass_while_full_move_fails(self):
        sofa = self.data["requested_objects"][0]
        self.data["requested_objects"] = [dict(copy.deepcopy(sofa), id=f"sofa_{i}") for i in range(20)]
        bad = self.data["requested_objects"][-1]
        bad["metrics"]["position"].update(status="fail", score=0)
        bad["failure_modes"] = ["remained_at_source"]
        result = evaluate(self.data)
        self.assertEqual(result["weighted_verdict"], "pass")
        self.assertEqual(result["full_move_verdict"], "fail")
        self.assertEqual(result["verdict"], "pass")
        self.assertFalse(result["dpo_chosen_eligible"])
        self.data["config"]["acceptance_profile"] = "full_move"
        self.assertEqual(evaluate(self.data)["verdict"], "fail")
        self.assertFalse(evaluate(self.data)["dpo_chosen_eligible"])

    def test_unknown_retains_weight_and_blocks_full_acceptance(self):
        target = self.data["requested_objects"][0]
        target["metrics"]["position"].update(status="unknown", score=None, confidence="low")
        result = evaluate(self.data)
        self.assertIsNone(result["weighted_score"]["score"])
        self.assertLess(result["weighted_score"]["lower"], result["weighted_score"]["upper"])
        self.assertEqual(result["weighted_score"]["upper"], 100)
        self.assertEqual(result["weighted_verdict"], "review")
        self.assertEqual(result["verdict"], "review")

    def test_deletion_caps_object_and_is_not_single_omission(self):
        target = self.data["requested_objects"][1]
        target["metrics"]["identity"].update(status="fail", score=0.4)
        target["failure_modes"] = ["missing_object"]
        result = evaluate(self.data)
        self.assertEqual(result["requested_results"][1]["score"], 0)
        self.assertFalse(result["clean_single_omission"])

    def test_unknown_identity_has_zero_lower_bound(self):
        target = self.data["requested_objects"][1]
        target["metrics"]["identity"].update(status="unknown", score=None, confidence="low")
        result = evaluate(self.data)
        self.assertEqual(result["requested_results"][1]["lower"], 0)
        self.assertEqual(result["verdict"], "review")

    def test_unrequested_failure_is_low_weight_not_automatic_gate(self):
        self.data["unrequested_objects"][0]["preservation"].update(status="fail", score=0)
        result = evaluate(self.data)
        self.assertEqual(result["weighted_score"]["score"], 70)
        self.assertEqual(result["verdict"], "pass")

    def test_extra_error_disqualifies_clean_omission(self):
        target = self.data["requested_objects"][1]
        target["metrics"]["position"].update(status="fail", score=0)
        target["failure_modes"] = ["remained_at_source"]
        self.data["unrequested_objects"][0]["preservation"].update(status="fail", score=0.8)
        self.assertFalse(evaluate(self.data)["clean_single_omission"])

    def test_no_unrequested_group_renormalizes(self):
        self.data["unrequested_objects"] = []
        result = evaluate(self.data)
        self.assertEqual(result["effective_target_group_weight"], 1)
        self.assertIsNone(result["unrequested_group"])
        self.assertEqual(result["weighted_score"]["score"], 100)

    def test_required_door_block_is_a_gate(self):
        self.data["required_checks"][0]["result"].update(status="fail", score=0)
        result = evaluate(self.data)
        self.assertEqual(result["weighted_score"]["score"], 100)
        self.assertEqual(result["weighted_verdict"], "fail")
        self.assertEqual(result["full_move_verdict"], "fail")

    def test_invalid_prompt_cannot_be_accepted(self):
        self.data["prompt_review"]["status"] = "invalid"
        result = evaluate(self.data)
        self.assertEqual(result["verdict"], "review")
        self.assertFalse(result["dpo_chosen_eligible"])

    def test_duplicate_object_id_rejected(self):
        self.data["unrequested_objects"][0]["id"] = "sofa_01"
        with self.assertRaises(ValueError):
            evaluate(self.data)

    def test_nonfinite_weight_rejected(self):
        self.data["requested_objects"][0]["weight"] = float("nan")
        with self.assertRaises(ValueError):
            evaluate(self.data)

    def test_unknown_must_not_get_fabricated_score(self):
        self.data["requested_objects"][0]["metrics"]["position"].update(status="unknown", score=0.5)
        with self.assertRaises(ValueError):
            evaluate(self.data)

    def test_low_confidence_pass_rejected(self):
        self.data["requested_objects"][0]["metrics"]["position"]["confidence"] = "low"
        with self.assertRaises(ValueError):
            evaluate(self.data)

    def test_unknown_preservation_keeps_group_budget(self):
        self.data["unrequested_objects"][0]["preservation"].update(status="unknown", score=None, confidence="unknown")
        result = evaluate(self.data)
        self.assertEqual(result["weighted_score"]["lower"], 70)
        self.assertEqual(result["weighted_score"]["upper"], 100)
        self.assertEqual(result["weighted_verdict"], "pass")
        self.assertTrue(result["weighted_score"]["is_interval"])

    def test_no_orientation_requirement_renormalizes_metric_weights(self):
        self.data["requested_objects"] = [self.data["requested_objects"][1]]
        self.data["unrequested_objects"] = []
        obj = self.data["requested_objects"][0]
        obj["metrics"]["position"].update(status="fail", score=0)
        obj["failure_modes"] = ["remained_at_source"]
        result = evaluate(self.data)
        self.assertAlmostEqual(result["weighted_score"]["score"], 100 * 0.2 / 0.75, places=3)
        self.assertFalse(result["clean_single_omission"])

    def test_defaults_apply_without_config(self):
        self.data.pop("config")
        self.data["unrequested_objects"][0]["preservation"].update(status="fail", score=0)
        result = evaluate(self.data)
        self.assertEqual(result["configured_target_group_weight"], 0.7)
        self.assertEqual(result["weighted_threshold"], 60)
        self.assertEqual(result["acceptance_profile"], "weighted")
        self.assertEqual(result["weighted_score"]["score"], 70)
        self.assertEqual(result["verdict"], "pass")

    def test_inclusive_60_boundary_uses_unrounded_score(self):
        self.data.pop("config")
        self.data["unrequested_objects"] = []
        # Uniform applicable scores produce the same group mean with or without orientation.
        for value, expected in [(0.5999999, "fail"), (0.60, "pass"), (0.6000001, "pass")]:
            with self.subTest(value=value):
                for obj in self.data["requested_objects"]:
                    obj["failure_modes"] = ["partial_move"]
                    for metric in obj["metrics"].values():
                        if metric["status"] != "not_applicable":
                            metric.update(status="pass" if metric is obj["metrics"]["identity"] else "fail", score=value)
                result = evaluate(self.data)
                self.assertEqual(result["verdict"], expected)
                self.assertEqual(result["full_move_verdict"], "fail")

    def test_both_group_contributions_and_explicit_legacy_config(self):
        for obj in self.data["requested_objects"]:
            for metric in obj["metrics"].values():
                if metric["status"] != "not_applicable":
                    metric["score"] = 0.5
        self.assertEqual(evaluate(self.data)["weighted_score"]["score"], 65)
        self.data["config"] = {"acceptance_profile": "weighted", "target_group_weight": 0.9, "weighted_threshold": 80}
        result = evaluate(self.data)
        self.assertEqual(result["weighted_score"]["score"], 55)
        self.assertEqual(result["verdict"], "fail")


if __name__ == "__main__":
    unittest.main()
