import io
import math
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from calibration_math import apply_profile, delta_e, encoded, fit_profile, measure_patch, to_linear
from color_calibrate import default_sequence, read_part, read_sequence


class CalibrationTest(unittest.TestCase):
    def test_delta_e_reference_and_identity(self):
        a = np.array([[50, 2.6772, -79.7751]])
        b = np.array([[50, 0, -82.7485]])
        self.assertAlmostEqual(delta_e(a, b)[0], 2.0425, places=4)
        self.assertAlmostEqual(delta_e(a, a)[0], 0)

    def test_holdout_color_errors_improve_on_synthetic_nonlinear_camera(self):
        camera = np.array([[1.04,.08,-.02],[.02,.93,.03],[.03,-.02,.76]])
        targets = default_sequence()
        rows = []
        for item in targets:
            observed = encoded((to_linear(item["reference"]) @ camera.T).clip(0, 1) ** 1.13)
            frames = np.tile(observed, (5, 4, 4, 1))
            rows.append(item | measure_patch(frames))
        profile = fit_profile(rows, {"hardware": "synthetic"})
        self.assertEqual(profile["validation"]["patches"], 7)
        self.assertTrue(profile["validation"]["improved"])
        self.assertLess(profile["validation"]["after"]["mean"], 2.5)
        self.assertEqual(apply_profile(np.ones((4, 6, 3)), profile).shape, (4, 6, 3))
        with self.assertRaisesRegex(ValueError, "coefficients"):
            apply_profile([233, 128, 80], profile | {"gamma": math.inf})

    def test_exposure_clipping_and_unstable_roi_are_rejected(self):
        frames = np.tile([100, 120, 130], (5, 4, 4, 1))
        self.assertTrue(measure_patch(frames)["valid"])
        clipped = frames * 0
        self.assertFalse(measure_patch(clipped)["valid"])
        frames[1] += 15
        self.assertFalse(measure_patch(frames)["valid"])
        with self.assertRaises(ValueError):
            measure_patch(np.zeros((5, 0, 0, 3)))
        with self.assertRaises(ValueError):
            fit_profile([], {})

    def test_bounded_mjpeg_and_reference_validation(self):
        output = io.BytesIO()
        Image.new("RGB", (640, 360)).save(output, format="JPEG")
        data = output.getvalue()
        multipart = (b"--v821frame\r\nContent-Type: image/jpeg\r\n"
                     + f"Content-Length: {len(data)}\r\n\r\n".encode() + data)
        self.assertEqual(read_part(io.BytesIO(multipart), b"--v821frame"), data)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            read_part(io.BytesIO(multipart[:-1]), b"--v821frame")
        with self.assertRaisesRegex(ValueError, "size"):
            read_part(io.BytesIO(b"--v821frame\r\nContent-Type: image/jpeg\r\n"
                                 b"Content-Length: 999999\r\n\r\n"), b"--v821frame")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sequence.json"
            path.write_text('[{"group":"fit","reference":[10,20,30]},'
                            '{"group":"validation","reference":[10,20,30]}]')
            with self.assertRaisesRegex(ValueError, "distinct"):
                read_sequence(path)
