import unittest
import json
from pathlib import Path
import numpy as np
from calibrate_tilted_corner import calibrate


class TiltedCameraTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parent.parent/"assets/tilted-corner.json").read_text(encoding="utf8"))

    def test_two_trim_edges(self):
        for lines in [self.data['transverse_px'],self.data['second_trim_px']]:
            result=calibrate(dict(self.data,transverse_px=lines))
            self.assertLess(result['deviation_deg'],12)
            self.assertAlmostEqual(result['clockwise_roll_correction_deg'],29.94,places=1)
            M=np.array(result['camera_to_room_cv'])
            self.assertTrue(np.allclose(M@M.T,np.eye(3)))

    def test_rear_angle_independent(self):
        first=calibrate(self.data)
        alt=calibrate(dict(self.data,transverse_px=[[347,30,410,30]]))
        self.assertEqual(first['focal_px'],alt['focal_px'])
        self.assertGreater(alt['deviation_deg'],12)

    def test_ambiguous(self):
        with self.assertRaises(ValueError):
            calibrate(dict(self.data,vertical_px=[[10,5,10,20],[25,5,25,20]]))
