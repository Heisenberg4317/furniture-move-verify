import json
import math
from pathlib import Path
import tempfile
import unittest
from regularize_room import decide, regularize
from render_topview import render


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parent.parent/"assets/room-fit-example.json").read_text(encoding="utf8"))
        self.fit = self.data["room_fit"]

    def test_rear_door_shared_baseline(self):
        out = regularize(self.data)
        self.assertEqual(out["room_decision"]["mode"], "regular")
        rear, stub, side = [w["points"] for w in out["boundary_segments"]]
        self.assertEqual(out["openings"][0]["points"], [rear[1],stub[0]])
        self.assertEqual(stub[1], side[1])
        self.assertEqual(len({p[1] for p in rear + stub}), 1)
        self.assertEqual(out, regularize(out))
        self.assertNotIn("floor_polygon", self.data)

    def test_threshold(self):
        self.fit["measurements"]["rear"]["interior_unit_normal"] = [0,-1,0]
        for angle, expected in ((12,"regular"),(12.01,"irregular"),(-12,"regular"),(-15,"irregular")):
            t = math.radians(angle)
            self.fit["measurements"]["right"]["interior_unit_normal"] = [-math.cos(t),math.sin(t),0]
            self.assertEqual(decide(self.fit)["mode"],expected)

    def test_missing_pair(self):
        self.fit["measurements"]["right"]["evidence_ids"] = []
        self.assertEqual(decide(self.fit)["mode"],"partial")
        self.assertIsNone(decide(self.fit)["max_deviation_deg"])

    def test_recess(self):
        self.fit["structural_break_evidence"] = ["floor-recess"]
        self.assertEqual(decide(self.fit)["mode"],"irregular")

    def test_gap_overlap(self):
        self.fit["walls"][0]["span"] = [2,1,.10]
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            regularize(self.data)

    def test_nonshared_corner(self):
        self.fit["walls"][2]["span"] = [1,.12,.99]
        with self.assertRaisesRegex(ValueError, "shared corner"):
            regularize(self.data)

    def test_angled_room_unequal_axes(self):
        self.fit["outline"] = [[0,0],[1,0],[.6,.6],[0,.6]]
        self.fit["measurements"]["rear"]["interior_unit_normal"] = [0,-1,0]
        self.fit["measurements"]["right"]["interior_unit_normal"] = [-.707107,-.707107,0]
        out = regularize(self.data)
        self.assertEqual(out["floor_polygon"],self.fit["outline"])
        self.assertEqual(out["room_decision"]["mode"],"irregular")
        self.assertAlmostEqual(out["room_decision"]["angle_deg"],135)

    def test_render_with_old_wall_removed(self):
        self.data["boundary_segments"] = [{"label":"旧墙线","points":[[0,0],[1,1]],"observed":True}]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"plan.svg"
            render(self.data, path)
            text = path.read_text(encoding="utf8")
            self.assertNotIn("旧墙线",text)
            self.assertIn("规整房间",text)
            self.assertIn("后门",text)


if __name__ == "__main__":
    unittest.main()
