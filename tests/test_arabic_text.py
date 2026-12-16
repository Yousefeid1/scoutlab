"""اختبارات تشكيل العربي: الشكل المتصل، دمج لام+ألف، والترتيب البصري."""
import unittest

from scoutlab import arabic_text as A

FORMS_B = range(0xFE70, 0xFEFF)


def is_forms(s: str) -> bool:
    return all(ord(c) in FORMS_B for c in s if not c.isascii() and c.strip())


class TestShape(unittest.TestCase):
    def test_output_is_presentation_forms(self):
        for word in ("الضغط", "خسارة", "تمريرة للأمام", "الاستحواذ"):
            self.assertTrue(is_forms(A.shape(word)), word)

    def test_length_preserved_without_ligature(self):
        # «بيقدّم» من غير لام+ألف: نفس عدد الحروف
        self.assertEqual(len(A.shape("بيقدم")), len("بيقدم"))

    def test_isolated_vs_joined(self):
        # حرف لوحده = معزول، وحرف في أول الكلمة = ابتدائي
        self.assertEqual(A.shape("ب"), "\uFE8F")
        self.assertEqual(A.shape("بب")[0], "\uFE91")

    def test_tatweel_kept_and_joins(self):
        out = A.shape("الـ")
        self.assertIn("\u0640", out)
        self.assertEqual(len(out), 3)

    def test_harakat_removed(self):
        self.assertEqual(A.shape("خَسَارَة"), A.shape("خسارة"))

    def test_non_arabic_untouched(self):
        self.assertEqual(A.shape("xG 1.18"), "xG 1.18")


class TestLamAlef(unittest.TestCase):
    def test_four_ligatures(self):
        # لام+ألف بتتدمج في شكل واحد (لا / لأ / لإ / لآ)
        self.assertEqual(A.shape("لا"), "\uFEFB")
        self.assertEqual(A.shape("لأ"), "\uFEF7")
        self.assertEqual(A.shape("لإ"), "\uFEF9")
        self.assertEqual(A.shape("لآ"), "\uFEF5")

    def test_final_form_after_joining_letter(self):
        # «خلال»: اللام متصلة بالخاء فبتاخد الشكل النهائي المدموج
        self.assertIn("\uFEFC", A.shape("خلال"))
        # «للأمام»: اللام التانية متصلة بالأولى
        self.assertIn("\uFEF8", A.shape("للأمام"))

    def test_isolated_form_at_word_start(self):
        # «الأرقام»: اللام قبلها ألف مش بتوصل، فالشكل المعزول
        self.assertIn("\uFEF7", A.shape("الأرقام"))

    def test_ligature_shortens_word(self):
        self.assertEqual(len(A.shape("لا")), 1)


class TestVisual(unittest.TestCase):
    def test_rtl_reversed(self):
        out = A.visual("سلام")
        self.assertEqual(out, A.shape("سلام")[::-1])

    def test_digits_stay_ltr(self):
        out = A.visual("خسارة 41")
        i = out.index("41")
        self.assertEqual(out[i:i + 2], "41")

    def test_simple_fallback_matches_bidi_on_plain_text(self):
        for s in ("خسارة 41", "تمريرة للأمام", "الضغط العالي 57%"):
            shaped = A.shape(s)
            try:
                from bidi.algorithm import get_display
                want = get_display(shaped)
            except Exception:  # noqa: BLE001
                want = A._simple_visual(shaped)
            self.assertEqual(A.visual(s), want, s)

    def test_fallback_used_when_bidi_missing(self):
        import builtins
        real = builtins.__import__

        def fake(name, *a, **k):
            if name.startswith("bidi"):
                raise ImportError("no bidi")
            return real(name, *a, **k)

        builtins.__import__ = fake
        try:
            out = A.visual("خسارة 41")
        finally:
            builtins.__import__ = real
        self.assertIn("41", out)
        self.assertEqual(out, A._simple_visual(A.shape("خسارة 41")))


class TestSelfcheck(unittest.TestCase):
    def test_selfcheck_ok(self):
        ok, note = A.selfcheck()
        self.assertTrue(ok, note)
        self.assertIn("ok", note)


class TestAgainstLibrary(unittest.TestCase):
    """لو arabic_reshaper متاحة، لازم مخرجاتنا تطابقها حرف بحرف."""

    def test_matches_reference_implementation(self):
        try:
            import arabic_reshaper
            from bidi.algorithm import get_display
        except Exception:  # noqa: BLE001
            self.skipTest("arabic_reshaper مش متنصّبة")
        words = ["خسارة 41", "تمريرة للأمام", "الضغط العالي", "الـ half-spaces",
                 "الاستحواذ", "تسديدة ضدهم خلال 15 ث (3)", "الأرقام", "للأمام",
                 "إلا", "آخر", "لا", "اللاعب", "من غير تسديدة", "الثلث الأخير"]
        for w in words:
            self.assertEqual(A.visual(w), get_display(arabic_reshaper.reshape(w)), w)


if __name__ == "__main__":
    unittest.main()
