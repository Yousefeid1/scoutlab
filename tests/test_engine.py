"""اختبارات بدون إنترنت: أحداث صناعية صغيرة بنعرف إجاباتها بالإيد."""
import unittest

from scoutlab import metrics, stream


def ev(i, typ, team, loc, minute=1, second=0, possession=1, poss_team=None, **extra):
    e = {"id": f"e{i}", "index": i, "period": 1, "minute": minute, "second": second,
         "type": {"name": typ}, "team": {"name": team}, "possession": possession,
         "possession_team": {"name": poss_team or team}, "play_pattern": {"name": "Regular Play"},
         "location": loc, "player": {"name": f"{team}-p"}, "position": {"name": "Center Midfield"}}
    e.update(extra)
    return e


def xi(i, team):
    return {"id": f"xi{i}", "index": i, "period": 1, "minute": 0, "second": 0, "type": {"name": "Starting XI"},
            "team": {"name": team}, "possession": 1, "possession_team": {"name": team}, "play_pattern": {"name": "Regular Play"},
            "tactics": {"lineup": [{"player": {"name": f"{team}-p"}}]}}


def pas(i, team, a, b, ok=True, **kw):
    p = {"end_location": b, "length": ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5, "angle": 0.0}
    if not ok:
        p["outcome"] = {"name": "Incomplete"}
    return ev(i, "Pass", team, a, **{"pass": p}, **kw)


class Engine(unittest.TestCase):
    def setUp(self):
        self.events = [
            xi(1, "A"), xi(2, "B"),
            pas(3, "A", [10, 40], [50, 40]),                      # A: خروج من الثلث الدفاعي + تقدمية؟ (start<40 فلا)
            pas(4, "A", [50, 40], [85, 40]),                      # تقدمية + دخول الثلث الأخير
            pas(5, "A", [85, 40], [110, 40]),                     # دخول المنطقة (وسط)
            pas(6, "A", [30, 40], [35, 40], ok=False, minute=2),  # خسارة في نصفه
            ev(7, "Shot", "B", [20, 40], minute=2, second=5, possession=2, shot={
                "statsbomb_xg": 0.2, "outcome": {"name": "Saved"}, "type": {"name": "Open Play"}}),
        ]

    def test_counters(self):
        c = metrics.analyse_match(self.events, "A")["counters"]
        self.assertEqual(c["passes"], 4)
        self.assertEqual(c["passes_ok"], 3)
        self.assertEqual(c["prog_pass"], 2)           # 50→85 و 85→110 (مرفوض: لازم x≥40 وقرب ≥10)
        self.assertEqual(c["ft_pass_2"], 1)           # 50→85 في العمق
        self.assertEqual(c["box_pass_1"], 1)
        self.assertEqual(c["loss_own_half"], 1)
        self.assertEqual(c["loss_own_half_shot"], 1)  # تسديدة B بعد 5 ثواني
        self.assertAlmostEqual(c["loss_own_half_xg"], 0.2)

    def test_against_side(self):
        c = metrics.analyse_match(self.events, "B")["counters"]
        self.assertAlmostEqual(c["xg"], 0.2)
        self.assertEqual(c["shots"], 1)

    def test_stream_confidence_filter(self):
        for e in self.events:
            e["confidence"] = 0.9
        self.events[3]["confidence"] = 0.3
        full = stream.analyse_stream(self.events, "A", "B", 0.0)
        cut = stream.analyse_stream(self.events, "A", "B", 0.5)
        self.assertEqual(full["stream"]["dropped_low_confidence"], 0)
        self.assertEqual(cut["stream"]["dropped_low_confidence"], 1)
        self.assertEqual(cut["counters"]["passes"], full["counters"]["passes"] - 1)

    def test_formation_from_recorded_events_only(self):
        xi1 = xi(1, "A")
        xi1["tactics"]["formation"] = 433
        shift = {**xi(9, "A"), "type": {"name": "Tactical Shift"}, "minute": 60, "tactics": {"formation": 442, "lineup": []}}
        r = metrics.analyse_match(self.events[1:] + [xi1, shift], "A")
        tl = r["formation"]
        self.assertEqual([t["formation"] for t in tl], ["4-3-3", "4-4-2"])
        self.assertEqual(r["formation"][0]["minutes"], 60.0)
        # من غير حدث تشكيل: قايمة فاضية (مجهول) مش تخمين
        self.assertEqual(metrics.analyse_match(self.events, "B")["formation"], [])

    def test_rating_bounds(self):
        from scoutlab import ratings
        self.assertEqual(ratings.rating({"min": 90}), 6.0)
        self.assertLessEqual(ratings.rating({"min": 90, "goals": 50}), 10.0)

    def test_stream_rejects_invalid(self):
        bad = [{"type": {"name": "Pass"}}]
        r = stream.analyse_stream(self.events + bad, "A", "B")
        self.assertEqual(r["stream"]["n_invalid"], 1)


if __name__ == "__main__":
    unittest.main()
