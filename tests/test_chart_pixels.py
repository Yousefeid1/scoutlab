"""اختبارات على البكسل: العربي في الرسومات متصل ومرتّب فعلًا، مش بس النص صح."""
import json
import unittest

from scoutlab import arabic_text as A
from scoutlab import charts
from scoutlab import visual_order


def _announce(title: str, payload) -> None:
    """يطبع التشخيص بصيغة GitHub workflow command علشان يبان في الـannotations."""
    try:
        body = json.dumps(payload, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        body = str(payload)
    print("::error title=%s::%s" % (title, body[:6000]))


class TestChartPixels(unittest.TestCase):
    def test_pixel_check_passes(self):
        res = charts.pixel_check()
        if not res["ok"]:
            _announce("chart-pixels", res)
            _announce("chart-probe", charts.probe_report())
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

    def test_gate_catches_unreordered_text(self):
        # نفس عطل السيرفر: التشكيل شغال والترتيب no-op. البوابة لازم تقع.
        orig = visual_order.to_visual
        visual_order.to_visual = lambda s: str(s)
        try:
            res = charts.pixel_check()
        finally:
            visual_order.to_visual = orig
        self.assertFalse(res["ok"], res)
        self.assertFalse(res["order"]["ok"], res["order"])

    def test_gate_catches_unshaped_text(self):
        # عطل تاني: مفيش تشكيل خالص (حروف مفككة). البوابة لازم تقع كمان.
        orig = A.shape
        A.shape = lambda s: str(s)
        try:
            res = charts.pixel_check()
        finally:
            A.shape = orig
        self.assertFalse(res["ok"], res)
        self.assertFalse(res["join"]["ok"], res["join"])

    def test_ar_does_not_depend_on_arabic_text_visual(self):
        # لو arabic_text.py على السيرفر نسخة قديمة، الرسم مايتأثرش بيها.
        orig = A.visual
        A.visual = lambda s: str(s)
        try:
            out = charts.ar("خسارة 41")
        finally:
            A.visual = orig
        self.assertEqual(out, A.visual("خسارة 41"))
        self.assertNotEqual(out, A.shape("خسارة 41"))

    def test_visual_order_selfcheck_rejects_a_noop(self):
        # الفحص الذاتي بيمسك أي ترتيب بيرجّع النص زي ما هو.
        orig = visual_order.reorder
        visual_order.reorder = lambda s: str(s)
        try:
            with self.assertRaises(RuntimeError):
                visual_order._selfcheck()
        finally:
            visual_order.reorder = orig

    def test_probe_report_is_self_contained(self):
        pr = charts.probe_report()
        for key in ("input_cp", "shaped_cp", "new_visual_cp", "module_visual_cp",
                    "variants", "probe_png", "modules", "ar_stats"):
            self.assertIn(key, pr)
        self.assertTrue(pr["shape_has_forms"], pr["shaped_cp"])
        self.assertFalse(pr["new_visual_equals_input"])
        self.assertIn("arabic_text", pr["modules"])
        self.assertEqual(pr["modules"]["visual_order"]["has"]["to_visual"], True)
        self.assertTrue(pr["probe_png"]["sha256"])

    def test_mode_probe_picks_visual_on_a_plain_drawer(self):
        charts.TEXT_MODE["mode"] = None
        res = charts.detect_text_mode()
        self.assertEqual(res["mode"], "visual", res["scores"])
        self.assertGreaterEqual(res["score"], 0.9, res["scores"])

    def test_mode_probe_picks_raw_when_the_library_orders_and_shapes(self):
        # بنحاكي مكتبة بتشكّل وترتّب بنفسها (matplotlib 3.11): الحل لازم يبقى "raw".
        orig = charts._render_text
        fake = lambda text, **kw: orig(charts.arabic_text.visual(text), **kw)  # noqa: E731
        charts.TEXT_MODE["mode"] = None
        try:
            res = charts.detect_text_mode(renderer=fake)
        finally:
            charts.TEXT_MODE["mode"] = None
        self.assertEqual(res["mode"], "raw", res["scores"])
        self.assertGreaterEqual(res["score"], 0.9, res["scores"])

    def test_gate_is_green_under_a_self_ordering_library(self):
        # نفس بيئة الـrunner: المكتبة بتشكّل وترتّب. البوابة لازم تفضل خضرا.
        orig = charts._render_text
        fake = lambda text, **kw: orig(charts.arabic_text.visual(text), **kw)  # noqa: E731
        charts.TEXT_MODE["mode"] = None
        charts._render_text = fake
        try:
            res = charts.pixel_check()
        finally:
            charts._render_text = orig
            charts.TEXT_MODE["mode"] = None
        if not res["ok"]:
            _announce("chart-pixels-self-ordering", res)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["mode"], "raw", res)

    def test_ar_follows_the_chosen_mode(self):
        orig = dict(charts.TEXT_MODE)
        try:
            charts.TEXT_MODE.update({"mode": "raw"})
            self.assertEqual(charts.ar("خسارة 41"), "خسارة 41")
            charts.TEXT_MODE.update({"mode": "visual"})
            self.assertEqual(charts.ar("خسارة 41"), A.visual("خسارة 41"))
        finally:
            charts.TEXT_MODE.update(orig)
            charts.TEXT_MODE["mode"] = None

    def test_probe_png_is_a_png(self):
        png = charts.probe_png()
        self.assertTrue(png.startswith(b"\x89PNG"), png[:8])
        self.assertGreater(len(png), 5000)


if __name__ == "__main__":
    unittest.main()
