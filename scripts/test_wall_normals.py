import copy
import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from estimate_wall_normals import estimate
from render_topview import render


class WallNormalTests(unittest.TestCase):
    def setUp(self):
        # Camera looks straight down. A diagonal wall footprint gives an oblique
        # line with a known inward side; a held-out pixel is twelve pixels away.
        self.data = {
            "native_size_px": [400, 400],
            "K_native_px": [[100, 0, 200], [0, 100, 200], [0, 0, 1]],
            "camera_matrix_world_blender": [[1, 0, 0, 0], [0, 1, 0, 0],
                                          [0, 0, 1, 2], [0, 0, 0, 1]],
            "walls": [{"id": "left", "fit_px": [[180, 220], [210, 180], [240, 140]],
                       "holdout_px": [[219.6, 187.2]], "interior_point_px": [250, 220],
                       "normal_confidence": "medium", "evidence_ids": ["base"]}]}

    def test_oblique_wall_orientation_and_unseen_residual(self):
        wall = estimate(self.data)["walls"][0]
        np.testing.assert_allclose(wall["interior_unit_normal"], [0.8, -0.6, 0])
        self.assertAlmostEqual(wall["holdout"]["line_rmse_px"], 12)
        self.assertAlmostEqual(wall["fit"]["line_rmse_px"], 0)

    def test_no_holdout_has_no_error_estimate(self):
        del self.data["walls"][0]["holdout_px"]
        self.assertIsNone(estimate(self.data)["walls"][0]["holdout"]["line_rmse_px"])

    def test_unregistered_passage_keeps_the_instruction(self):
        example = Path(__file__).resolve().parent.parent / "assets/example-layout.json"
        layout = json.loads(example.read_text(encoding="utf8"))
        layout["constraints"] = [{"label": "床外侧通道宽度未知", "geometry_status": "unknown"}]
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "layout.svg"
            render(layout, output)
            self.assertIn("床外侧通道宽度未知", output.read_text(encoding="utf8"))

    def test_shared_scale_render_rejects_wrong_unit_normal(self):
        example = Path(__file__).resolve().parent.parent / "assets/example-layout.json"
        layout = json.loads(example.read_text(encoding="utf8"))
        layout["room_aspect_ratio"] = 2
        segment = {"points": [[0.2, 0.2], [0.5, 0.6]], "observed": True, "label": "斜墙",
                   "interior_unit_normal": [2 / math.sqrt(13), -3 / math.sqrt(13), 0],
                   "normal_confidence": "medium", "evidence_ids": ["skirting-base"]}
        layout["boundary_segments"] = [segment]
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "layout.svg"
            render(layout, output)
            self.assertIn("skirting-base", output.read_text(encoding="utf8"))
            bad = copy.deepcopy(layout)
            bad["boundary_segments"][0]["interior_unit_normal"] = [0, -1, 0]
            with self.assertRaisesRegex(ValueError, "perpendicular"):
                render(bad, output)


if __name__ == "__main__":
    unittest.main()
