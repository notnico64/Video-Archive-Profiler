import unittest
from pathlib import Path
from vap.classify import identify_source, profile_key, technical_profile

class ClassifyTests(unittest.TestCase):
    def test_platform_path(self):
        result = identify_source(Path("root/Instagram/clip.mp4"), {})
        self.assertEqual(result[0], "instagram")
        self.assertEqual(result[2], "high")

    def test_camera_path_and_device(self):
        result = identify_source(Path("root/DCIM/Camera/VID_20260101.mp4"),
                                 {"make": "Xiaomi", "model": "Xiaomi 15"})
        self.assertEqual(result[1], "phone_camera")

    def test_unknown_not_guessed_from_codec(self):
        result = identify_source(Path("root/random.mp4"), {})
        self.assertEqual(result[0], "Unknown")

    def test_profile_separates_resolution(self):
        a = {"codec":"hevc","codec_profile":"Main","width":3840,"height":2160,
             "fps_bucket":"30","bit_depth":"8","dynamic_range":"SDR/unknown"}
        b = dict(a, width=1920, height=1080)
        self.assertNotEqual(profile_key("Phone", a), profile_key("Phone", b))

    def test_10bit(self):
        p = technical_profile({"pix_fmt":"yuv420p10le","codec_name":"hevc","profile":"Main 10"}, {})
        self.assertEqual(p["bit_depth"], "10")

if __name__ == "__main__":
    unittest.main()
