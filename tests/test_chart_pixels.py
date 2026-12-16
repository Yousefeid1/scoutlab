"""اختبارات على البكسل: العربي في الرسومات متصل ومرتّب فعلًا، مش بس النص صح."""
import unittest

from scoutlab import arabic_text as A
from scoutlab import charts


class TestChartPixels(unittest.TestCase):
    def test_pixel_check_passes(self):
        res = charts.pixel_check()
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["order"]["ok"], res["order"])
        self.assertTrue(res["join"]["ok"], res["join"])
        self.assertTrue(res["differ"]["ok"], res["differ"])

    def test_visual_differs_from_shaping(self):
        # لو الترتيب البصري اتحوّل لـ no-op، ده الاختبار اللي بيمسكها
        s = "خسارة 41"
        self.assertNotEqual(A.visual(s), A.shape(s))

    def test_order_is_actually_reversed(self):
        # «اااااااب»: الباء المفروض تطلع على الشمال بعد الترتيب
        m = charts._ink(charts._render_text(charts.ar("اااااااب")))
        box = charts._ink_box(m)
        self.assertIsNotNone(box)
        left = charts._col_height(m, box[0] + 1)
        right = charts._col_height(m, box[1] - 1)
        self.assertLess(left, right, f"left={left} right={right}")

    def test_probe_png_is_a_png(self):
        png = charts.probe_png()
        self.assertTrue(png.startswith(b"\x89PNG"), png[:8])
        self.assertGreater(len(png), 5000)


if __name__ == "__main__":
    unittest.main()
