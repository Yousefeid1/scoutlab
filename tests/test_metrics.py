"""اختبارات المحرّك: الهندسة، تصنيف التسديدات، العدّادات، والاشتقاق (derive).

كل اختبار بيبني أحداث صناعية صغيرة إحنا عارفين إجابتها بالإيد، ومفيش أي اتصال بالشبكة.
"""
import math
import unittest
from unittest import mock

from scoutlab import metrics, stream


# ---------- بناء أحداث صناعية ----------

def ev(i, typ, team, loc, minute=1, second=0, possession=1, poss_team=None, player=None, position=None, **extra):
    e = {"id": f"e{i}", "index": i, "period": 1, "minute": minute, "second": second,
         "type": {"name": typ}, "team": {"name": team}, "possession": possession,
         "possession_team": {"name": poss_team or team}, "play_pattern": {"name": "Regular Play"},
         "location": loc}
    if player is not None:
        e["player"] = {"name": player}
    if position is not None:
        e["position"] = {"name": position}
    e.update(extra)
    return e


def xi(i, team, formation=433):
    return {"id": f"xi{i}", "index": i, "period": 1, "minute": 0, "second": 0,
            "type": {"name": "Starting XI"}, "team": {"name": team}, "possession": 1,
            "possession_team": {"name": team}, "play_pattern": {"name": "Regular Play"},
            "tactics": {"formation": formation, "lineup": [{"player": {"name": f"{team}-p"}}]}}


def pas(i, team, a, b, ok=True, player="A-p", position="Center Midfield", **kw):
    ln = math.dist(a, b)
    p = {"end_location": list(b), "length": ln, "angle": 0.0}
    if not ok:
        p["outcome"] = {"name": "Incomplete"}
    p.update(kw.pop("pass_extra", {}))
    return ev(i, "Pass", team, list(a), player=player, position=position, **{"pass": p}, **kw)


def shot(i, team, loc, xg, outcome="Saved", ptype="Open Play", pattern="Regular Play", player="B-p", **kw):
    return ev(i, "Shot", team, list(loc), player=player, possession=9,
              shot={"statsbomb_xg": xg, "outcome": {"name": outcome}, "type": {"name": ptype}},
              play_pattern={"name": pattern}, **kw)


class Geometry(unittest.TestCase):
    def test_ch5_boundaries(self):
        self.assertEqual([metrics.ch5(y) for y in (0, 15.9, 16, 31.9, 32, 63.9, 64, 79.9, 80)],
                         [0, 0, 1, 1, 2, 3, 4, 4, 4])

    def test_ch3_boundaries(self):
        self.assertEqual([metrics.ch3(y) for y in (0, 29.9, 30, 50, 50.1, 80)], [0, 0, 1, 1, 2, 2])

    def test_in_box(self):
        self.assertTrue(metrics.in_box(102, 18))
        self.assertTrue(metrics.in_box(120, 62))
        self.assertFalse(metrics.in_box(101.9, 40))
        self.assertFalse(metrics.in_box(110, 17.9))
        self.assertFalse(metrics.in_box(110, 62.1))

    def test_dgoal_uses_recorded_goal_centre(self):
        self.assertAlmostEqual(metrics.dgoal(120, 40), 0.0)
        self.assertAlmostEqual(metrics.dgoal(110, 40), 10.0)
        self.assertAlmostEqual(metrics.dgoal(120, 50), 10.0)

    def test_tsec(self):
        self.assertEqual(metrics.tsec({"minute": 3, "second": 45}), 225)


class ShotClassification(unittest.TestCase):
    def _e(self, ptype="Open Play", pattern="Regular Play"):
        return {"shot": {"type": {"name": ptype}}, "play_pattern": {"name": pattern}}

    def test_penalty_always_pen(self):
        self.assertEqual(metrics.shot_group(self._e("Penalty", "From Corner")), "pen")

    def test_free_kick_by_type_or_pattern(self):
        self.assertEqual(metrics.shot_group(self._e("Free Kick", "Regular Play")), "fk")
        self.assertEqual(metrics.shot_group(self._e("Open Play", "From Free Kick")), "fk")

    def test_play_pattern_mapping(self):
        self.assertEqual(metrics.shot_group(self._e()), "open")
        self.assertEqual(metrics.shot_group(self._e(pattern="From Counter")), "counter")
        self.assertEqual(metrics.shot_group(self._e(pattern="From Corner")), "corner")
        self.assertEqual(metrics.shot_group(self._e(pattern="From Throw In")), "throwin")
        self.assertEqual(metrics.shot_group(self._e(pattern="From Keeper Throw")), "other")


class CornerZone(unittest.TestCase):
    def test_outside_box(self):
        self.assertEqual(metrics.corner_zone(101, 40, "L"), "خارج المنطقة")

    def test_wide(self):
        self.assertEqual(metrics.corner_zone(110, 10, "L"), "عرض واسع")
        self.assertEqual(metrics.corner_zone(110, 70, "L"), "عرض واسع")

    def test_six_yard_near_and_far_flip_with_side(self):
        # نفس النقطة: قريبة لما التنفيذ من اليسار، بعيدة لما التنفيذ من اليمين
        self.assertEqual(metrics.corner_zone(115, 35, "L"), "six-yard أمامي")
        self.assertEqual(metrics.corner_zone(115, 35, "R"), "six-yard خلفي")
        self.assertEqual(metrics.corner_zone(115, 45, "L"), "six-yard خلفي")
        self.assertEqual(metrics.corner_zone(115, 45, "R"), "six-yard أمامي")

    def test_penalty_spot_and_posts(self):
        self.assertEqual(metrics.corner_zone(108, 40, "L"), "نقطة الجزاء")
        self.assertEqual(metrics.corner_zone(108, 25, "L"), "القائم القريب")
        self.assertEqual(metrics.corner_zone(108, 55, "L"), "القائم البعيد")


class Counters(unittest.TestCase):
    """عدّادات المباراة الواحدة: كل رقم متأكد من قاعدة مكتوبة في المحرك."""

    def setUp(self):
        self.events = [
            xi(1, "A"), xi(2, "B"),
            # تمريرة من الثلث الدفاعي للثلث الأخير (خروج + وصول)
            pas(3, "A", [10, 40], [85, 40]),
            # تمريرة كسرت خط المنطقة (دخول المنطقة)
            pas(4, "A", [85, 40], [110, 40]),
            # تمريرة قصيرة مش تقدمية (مش بتتحسب prog_pass)
            pas(5, "A", [50, 40], [52, 40]),
            # تمريرة طويلة (>= 35 ياردة)
            pas(6, "A", [30, 40], [70, 30]),
            # ركنية: بتتحسب corner + بتتربط بمنطقة وصول
            pas(7, "A", [120, 2], [112, 40], pass_extra={"type": {"name": "Corner"}}),
            # رمية تماس بتتحسب trigger لو جه بعدها ضغط
            pas(8, "B", [40, 0], [45, 5], pass_extra={"type": {"name": "Throw-in"}}),
            # ضغط بعد رمية التماس، وبعده استرجاع في نفس الثانية
            ev(9, "Pressure", "A", [45, 5], player="A-p", counterpress=True),
            ev(10, "Ball Recovery", "A", [46, 6], player="A-p", second=1),
            # خسارة في نصف A وبعدها تسديدة لـ B خلال 10 ثواني
            pas(11, "A", [30, 40], [35, 40], ok=False, minute=2),
            shot(12, "B", [20, 40], 0.2, minute=2, second=5),
            # تسديدة لـ A من جوه المنطقة + ركلة جزاء (اللي بتتشال من xg_pm في derive)
            shot(13, "A", [110, 40], 0.3, outcome="Goal", minute=3),
            shot(14, "A", [108, 40], 0.78, ptype="Penalty", pattern="Regular Play", minute=4),
            # تدخل ناجح في ملعب الخصم (def_act_high)
            ev(15, "Duel", "A", [70, 40], minute=5, duel={"type": {"name": "Tackle"}, "outcome": {"name": "Won"}}),
            ev(16, "Interception", "A", [55, 40], minute=6),
            ev(17, "Foul Committed", "A", [20, 40], minute=7),
        ]
        self.c = metrics.analyse_match(self.events, "A")["counters"]

    def test_pass_counts(self):
        self.assertEqual(self.c["passes"], 6)
        self.assertEqual(self.c["passes_ok"], 5)

    def test_progressive_pass_needs_start_x_and_10_yards(self):
        # 3: 10→85 تقدم كبير ومبتدئة بعد 40؟ لا، x=10 < 40 فمش تقدمية بالتعريف
        # 4: 85→110 تقدم 25 ومبتدئة 85 ⇒ تقدمية
        self.assertEqual(self.c["prog_pass"], 2)

    def test_build_out_exit(self):
        self.assertEqual(self.c["bu_exit_pass"], 2)

    def test_box_entry_pass(self):
        self.assertEqual(self.c["box_pass_1"], 2)
        self.assertEqual(self.c.get("box_pass_0", 0) + self.c.get("box_pass_2", 0), 0)

    def test_final_third_channel(self):
        self.assertEqual(self.c["ft_pass_2"], 1)       # 3: 10→85 على y=40 (قناة وسطى)

    def test_long_pass_threshold(self):
        self.assertEqual(self.c["long_passes"], 3)

    def test_corner_recorded_with_zone(self):
        self.assertEqual(self.c["corners"], 1)
        self.assertEqual(self.c["corners_short"], 0)
        self.assertEqual(self.c["corner_shots"], 0)

    def test_pressure_and_regain(self):
        self.assertEqual(self.c["press"], 1)
        self.assertEqual(self.c["press_regain"], 1)    # استرجاع خلال ثانية واحدة
        self.assertEqual(self.c["counterpress"], 1)

    def test_pressure_trigger_from_throw_in(self):
        self.assertEqual(self.c["trig_throw"], 1)

    def test_loss_and_dangerous_shot(self):
        self.assertEqual(self.c["loss"], 1)
        self.assertEqual(self.c["loss_own_half"], 1)
        self.assertEqual(self.c["loss_own_third"], 1)
        self.assertEqual(self.c["loss_own_half_shot"], 1)
        self.assertAlmostEqual(self.c["loss_own_half_xg"], 0.2)

    def test_shots_and_goals(self):
        self.assertEqual(self.c["shots"], 2)
        self.assertEqual(self.c["goals"], 1)
        self.assertAlmostEqual(self.c["xg"], 0.3 + 0.78)
        self.assertEqual(self.c["sh_pen"], 1)
        self.assertEqual(self.c["shots_box"], 2)
        self.assertEqual(self.c["on_target"], 2)       # الهدف + اللي اتصدّ

    def test_defensive_actions_split_by_height(self):
        # Tackle 70 و Interception 55 ⇒ فوق 48؛ Foul 20 ⇒ تحت
        self.assertEqual(self.c["def_act"], 3)
        self.assertEqual(self.c["def_act_high"], 2)

    def test_minutes_from_last_event(self):
        self.assertEqual(self.c["minutes"], 7.0)

    def test_goalkeeper_long_ball_share(self):
        events = [xi(1, "A"), xi(2, "B"),
                  pas(3, "A", [10, 40], [60, 40], player="GK", position="Goalkeeper"),
                  pas(4, "A", [10, 40], [14, 40], player="GK", position="Goalkeeper")]
        c = metrics.analyse_match(events, "A")["counters"]
        self.assertEqual(c["gk_dist"], 2)
        self.assertEqual(c["gk_long"], 1)


class Formation(unittest.TestCase):
    def test_only_recorded_events_and_minutes_split(self):
        events = [xi(1, "A", 433), xi(2, "B"),
                  {**xi(3, "A", 442), "type": {"name": "Tactical Shift"}, "minute": 60, "second": 0},
                  ev(4, "Pass", "A", [50, 40], minute=90, second=0, **{"pass": {"end_location": [55, 40], "length": 5.0, "angle": 0.0}})]
        tl = metrics.analyse_match(events, "A")["formation"]
        self.assertEqual([t["formation"] for t in tl], ["4-3-3", "4-4-2"])
        self.assertEqual([t["source"] for t in tl], ["Starting XI", "Tactical Shift"])
        self.assertEqual(tl[0]["minutes"], 60.0)
        self.assertEqual(tl[1]["minutes"], 30.0)

    def test_no_recorded_formation_means_empty_not_inferred(self):
        a = xi(1, "A")
        a["tactics"] = {"lineup": []}      # Starting XI موجود بس من غير formation مسجّل
        events = [a, xi(2, "B"),
                  ev(3, "Pass", "A", [50, 40], **{"pass": {"end_location": [55, 40], "length": 5.0, "angle": 0.0}})]
        self.assertEqual(metrics.analyse_match(events, "A")["formation"], [])

    def test_formation_rendering_from_recorded_integer(self):
        self.assertEqual(metrics.fmt_formation(433), "4-3-3")
        self.assertEqual(metrics.fmt_formation(4231), "4-2-3-1")


class Derive(unittest.TestCase):
    def setUp(self):
        m1 = [xi(1, "A"), xi(2, "B"),
              pas(3, "A", [10, 40], [85, 40]),
              pas(4, "A", [85, 40], [110, 40]),
              pas(5, "B", [30, 40], [40, 40]),
              ev(6, "Pressure", "A", [45, 40], player="A-p"),
              ev(7, "Ball Recovery", "A", [46, 40], player="A-p", second=1),
              ev(10, "Duel", "A", [60, 40], minute=1, second=30,
                 duel={"type": {"name": "Tackle"}, "outcome": {"name": "Won"}}),
              shot(8, "A", [110, 40], 0.4, outcome="Goal", minute=2),
              shot(9, "A", [108, 40], 0.5, ptype="Penalty", minute=3)]
        m2 = [xi(1, "A"), xi(2, "B"),
              pas(3, "A", [12, 40], [90, 40]),
              pas(4, "A", [50, 40], [52, 40]),
              pas(5, "B", [60, 40], [70, 40]),
              ev(6, "Pressure", "A", [70, 40], player="A-p", minute=2),
              ev(8, "Duel", "A", [55, 40], minute=2, second=30,
                 duel={"type": {"name": "Tackle"}, "outcome": {"name": "Won"}}),
              shot(7, "A", [105, 30], 0.2, minute=3)]
        self.res = [{"own": metrics.analyse_match(m1, "A"), "opp": metrics.analyse_match(m1, "B")},
                    {"own": metrics.analyse_match(m2, "A"), "opp": metrics.analyse_match(m2, "B")}]
        self.d = metrics.derive(self.res)

    def _sum(self, side, key):
        return sum(r[side]["counters"].get(key, 0) for r in self.res)

    def test_n_and_per_match_division(self):
        self.assertEqual(self.d["n"], 2)
        self.assertAlmostEqual(self.d["shots_pm"], self._sum("own", "shots") / 2)
        self.assertIn("مباريات", self.d["calc"]["shots_pm"])

    def test_ppda_is_opponent_passes_over_our_defensive_actions(self):
        expected = self._sum("opp", "passes_own60") / self._sum("own", "def_act_high")
        self.assertAlmostEqual(self.d["ppda"], expected)

    def test_pass_share_uses_both_sides(self):
        expected = self._sum("own", "passes") / (self._sum("own", "passes") + self._sum("opp", "passes")) * 100
        self.assertAlmostEqual(self.d["pass_share"], expected)

    def test_penalties_are_excluded_from_xg_per_match(self):
        xg_no_pen = self._sum("own", "xg") - self._sum("own", "xg_pen")
        self.assertAlmostEqual(self.d["xg_pm"], xg_no_pen / 2)
        # لكن الجزاء لسه داخل في xG الخام المستخدم في نسبة الثوابت
        self.assertGreater(self._sum("own", "xg"), xg_no_pen)

    def test_box_share_and_channel(self):
        bx = self.d["box_for"]
        self.assertEqual(len(bx), 3)
        tot = sum(bx)
        self.assertAlmostEqual(self.d["box_for_maxshare"], max(bx) / tot * 100)
        self.assertEqual(self.d["box_for_maxch"], bx.index(max(bx)))

    def test_triggers_are_shares_that_sum_to_100(self):
        self.assertAlmostEqual(sum(self.d["triggers"].values()), 100.0, places=6)
        self.assertAlmostEqual(self.d["triggers_n"], self._sum("own", "press"))

    def test_calc_string_exists_for_every_derived_metric(self):
        missing = [k for k in ("ppda", "press_regain", "bu_final_rate", "gk_long_share", "pass_share",
                               "box_conceded_pm", "sp_xg_for_share", "xg_pm", "xga_pm")
                   if not self.d["calc"].get(k)]
        self.assertEqual(missing, [])

    def test_wilson_inputs_only_for_percentages_with_known_denominator(self):
        nd = self.d.get("ratio_nd", {})
        for key, (a, b) in nd.items():
            self.assertLessEqual(a, b)
            self.assertEqual(float(b), int(b))

    def test_live_mode_uses_minutes_not_matches(self):
        live = metrics.derive(self.res[:1], n_eff=0.5)
        self.assertAlmostEqual(live["press_pm"], self.res[0]["own"]["counters"].get("press", 0) / 0.5)
        self.assertIn("مباراة", live["calc"]["press_pm"])


class StreamValidation(unittest.TestCase):
    def test_missing_required_fields(self):
        errs = stream.validate_event({"type": {"name": "Pass"}})
        self.assertTrue(any("ناقص" in e for e in errs))

    def test_located_event_needs_location(self):
        e = ev(1, "Pass", "A", [50, 40])
        del e["location"]
        self.assertIn("ناقص location", stream.validate_event(e))

    def test_pass_needs_pass_payload_and_shot_needs_shot_payload(self):
        e = ev(1, "Pass", "A", [50, 40])
        e.pop("pass", None)
        self.assertIn("ناقص pass", stream.validate_event(e))
        s = ev(2, "Shot", "A", [110, 40])
        self.assertTrue(any("shot" in x for x in stream.validate_event(s)))

    def test_invalid_events_are_reported_not_counted(self):
        good = pas(1, "A", [50, 40], [60, 40])
        bad = {"id": "x", "index": 2, "period": 1, "minute": 1, "second": 0,
               "type": {"name": "Pass"}, "team": {"name": "A"},
               "possession": 1, "possession_team": {"name": "A"}, "play_pattern": {"name": "Regular Play"}}
        res = stream.analyse_stream([good, bad], "A", "B", 0.0)
        self.assertEqual(res["stream"]["n_invalid"], 1)
        self.assertEqual(res["counters"]["passes"], 1)

    def test_confidence_threshold_drops_events_and_counts_them(self):
        events = [pas(1, "A", [50, 40], [60, 40]), pas(2, "A", [60, 40], [70, 40])]
        events[0]["confidence"] = 0.9
        events[1]["confidence"] = 0.2
        full = stream.analyse_stream(events, "A", "B", 0.0)
        cut = stream.analyse_stream(events, "A", "B", 0.5)
        self.assertEqual(full["counters"]["passes"], 2)
        self.assertEqual(cut["counters"]["passes"], 1)
        self.assertEqual(cut["stream"]["dropped_low_confidence"], 1)
        self.assertEqual(cut["stream"]["events_in"], 2)

    def test_stream_seam_has_no_network(self):
        # الطبقة دي بتشتغل على أحداث جاهزة؛ مفيش أي طلب خارجي حتى لو الحقول ناقصة
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
            res = stream.analyse_stream([pas(1, "A", [50, 40], [60, 40])], "A", "B", 0.0)
        self.assertEqual(res["counters"]["passes"], 1)


if __name__ == "__main__":
    unittest.main()
