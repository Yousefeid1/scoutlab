"""Tests for the learned models and the Arabic NLP layer.

No network and no fitted artefacts needed: these check the parts that would make
the published numbers meaningless if they broke, such as a feature that leaks the
answer, or a split where one match sits in two places.
"""
import unittest

from scoutlab.ml import features as F
from scoutlab.ml import splits as S
from scoutlab.nlp import ar, rules


def shot_event(x=110.0, y=40.0, goal=True):
    return {
        "id": "s1", "index": 1, "period": 1, "minute": 10, "second": 0,
        "type": {"name": "Shot"}, "team": {"name": "A"}, "player": {"id": 1, "name": "P"},
        "location": [x, y], "play_pattern": {"name": "Regular Play"},
        "shot": {"outcome": {"name": "Goal" if goal else "Off T"}, "statsbomb_xg": 0.77,
                 "type": {"name": "Open Play"}, "body_part": {"name": "Right Foot"},
                 "technique": {"name": "Normal"}, "end_location": [120.0, 40.0],
                 "freeze_frame": [
                     {"location": [118.0, 41.0], "teammate": False,
                      "player": {"id": 9, "name": "GK"}, "position": {"name": "Goalkeeper"}},
                     {"location": [112.0, 39.0], "teammate": False,
                      "player": {"id": 5, "name": "D"}, "position": {"name": "Center Back"}},
                 ]},
    }


class TestNoLeakage(unittest.TestCase):
    def test_shot_features_exclude_the_answer(self):
        names = set(F.feature_names(F.SHOT_SPEC))
        for banned in ("statsbomb_xg", "xg", "goal", "outcome", "end_location", "is_goal"):
            self.assertNotIn(banned, names, f"{banned} must never be a shot feature")

    def test_shot_row_ignores_outcome_and_xg(self):
        a = F.shot_row(shot_event(goal=True))
        b = F.shot_row(shot_event(goal=False))
        self.assertEqual(a, b, "changing the outcome must not change the feature row")

    def test_encode_handles_missing_freeze_frame(self):
        import math
        e = shot_event()
        del e["shot"]["freeze_frame"]
        vec = F.encode([F.shot_row(e)], F.SHOT_SPEC)[0]
        self.assertEqual(len(vec), len(F.SHOT_SPEC))
        self.assertTrue(math.isnan(vec[F.feature_names(F.SHOT_SPEC).index("ff_def_cone")]))


class TestSplits(unittest.TestCase):
    def test_no_competition_season_in_two_splits(self):
        seen = {}
        for name, spec in S.SPLITS.items():
            for cs in spec:
                self.assertNotIn(cs, seen, f"{cs} is in both {seen.get(cs)} and {name}")
                seen[cs] = name


class TestGate(unittest.TestCase):
    def test_gate_blocks_a_real_defect(self):
        from scoutlab.nlp import gate
        res = gate.check_strings(["8 ثغرة معروفة في الداتا"])
        self.assertEqual([f["span"] for f in res["findings"]], ["8 ثغرة"])

    def test_gate_passes_correct_arabic(self):
        from scoutlab.nlp import gate
        self.assertEqual(gate.check_strings(["8 ثغرات معروفة", "18 تغيير في الأدوار"])["findings"], [])

    def test_gate_allowlist_suppresses_a_false_positive(self):
        from scoutlab.nlp import gate
        orig = gate.allowlist
        try:
            gate.allowlist = lambda: {("numeral_agreement", "8 ثغرة")}
            res = gate.check_strings(["8 ثغرة معروفة"])
            self.assertEqual(res["findings"], [])
            self.assertEqual(res["suppressed"], 1)
        finally:
            gate.allowlist = orig

    def test_gate_modes(self):
        import os
        from scoutlab.nlp import gate
        os.environ["SCOUTLAB_ARABIC_GATE"] = "warn"
        try:
            self.assertEqual(gate.mode(), "warn")
            res = gate.enforce_strings(["8 ثغرة معروفة"])  # warn: returns instead of raising
            self.assertEqual(len(res["findings"]), 1)
        finally:
            os.environ["SCOUTLAB_ARABIC_GATE"] = "strict"
        with self.assertRaises(gate.ArabicQualityError):
            gate.enforce_strings(["8 ثغرة معروفة"])


class TestCounts(unittest.TestCase):
    def test_fix_counts_rewrites_only_the_map(self):
        self.assertEqual(ar.fix_counts("8 ثغرة"), "8 ثغرات")
        self.assertEqual(ar.fix_counts("10 تسديدة"), "10 تسديدات")
        self.assertEqual(ar.fix_counts("24 فريق"), "24 فريق")
        self.assertEqual(ar.fix_counts("12 ركنية"), "12 ركنية")
        self.assertEqual(ar.fix_counts("3 تغيير"), "3 تغيير")  # not in the map: left alone


class TestArabic(unittest.TestCase):
    def test_normalize_is_idempotent(self):
        s = "الأهلي ٤-٠ إن شاء الله"
        self.assertEqual(ar.normalize(ar.normalize(s)), ar.normalize(s))

    def test_numeral_agreement_catches_the_real_bug(self):
        hits = rules.check("8 ثغرة معروفة في الداتا")
        self.assertTrue(any(h["rule"] == "numeral_agreement" for h in hits))

    def test_numeral_agreement_accepts_correct_arabic(self):
        self.assertEqual(rules.numeral_agreement("8 ثغرات معروفة في الداتا"), [])
        self.assertEqual(rules.numeral_agreement("18 تغيير في الأدوار"), [])

    def test_doubled_word(self):
        self.assertTrue(rules.doubled_word("الجناح الجناح الأيسر"))
        self.assertFalse(rules.doubled_word("الجناح الأيسر"))

    def test_unbalanced_parens(self):
        self.assertTrue(rules.unbalanced_parens("المتوسط (46"))
        self.assertFalse(rules.unbalanced_parens("المتوسط (46%)"))


if __name__ == "__main__":
    unittest.main()
