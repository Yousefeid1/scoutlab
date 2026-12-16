"""اختبارات وضع الـ replay: الحالة عند ثانية t بتتحسب من الأحداث نفسها، ومفيش شبكة ولا كاش.

بنستبدل `analysis.competition_benchmark` بـ stub عشان الاختبار يبقى معزول عن أي ملف أو طلب خارجي.
"""
import unittest
from unittest import mock

from scoutlab import replay
from tests.test_metrics import ev, xi, pas, shot


def build(events, t, since=0.0, home="A", away="B", analyse=None):
    with mock.patch("scoutlab.analysis.competition_benchmark", side_effect=RuntimeError("offline")):
        return replay.build_state(events, 1267, 107, home, away, t, since, analyse)


MATCH = [
    xi(1, "A"), xi(2, "B"),
    pas(3, "A", [10, 40], [60, 40], minute=1),
    pas(4, "B", [60, 40], [40, 40], minute=2, player="B-p"),
    shot(5, "A", [110, 40], 0.30, outcome="Goal", minute=10),
    shot(6, "B", [105, 35], 0.20, outcome="Saved", minute=20),
    shot(7, "A", [108, 45], 0.50, outcome="Goal", minute=30),
    ev(8, "Half End", "A", [60, 40], minute=45),
]


class Clock(unittest.TestCase):
    def test_end_is_last_recorded_second(self):
        s = build(MATCH, t=0)
        self.assertEqual(s["end"], 45 * 60)

    def test_t_is_clamped_to_the_recorded_match(self):
        self.assertEqual(build(MATCH, t=10 ** 6)["t"], 45 * 60)
        self.assertEqual(build(MATCH, t=-50)["t"], 0)
        self.assertTrue(build(MATCH, t=10 ** 6)["finished"])
        self.assertFalse(build(MATCH, t=60)["finished"])

    def test_clock_string(self):
        self.assertEqual(build(MATCH, t=125)["clock"], "02:05")


class Prefix(unittest.TestCase):
    def test_score_counts_only_goals_before_t(self):
        self.assertEqual(build(MATCH, t=9 * 60)["score"], {"A": 0, "B": 0})
        self.assertEqual(build(MATCH, t=10 * 60)["score"], {"A": 1, "B": 0})
        self.assertEqual(build(MATCH, t=40 * 60)["score"], {"A": 2, "B": 0})

    def test_own_goal_is_credited_to_the_other_team(self):
        events = [xi(1, "A"), xi(2, "B"),
                  ev(3, "Own Goal Against", "A", [5, 40], minute=5)]
        s = build(events, t=6 * 60)
        self.assertEqual(s["score"], {"A": 0, "B": 1})

    def test_team_totals_follow_the_prefix(self):
        early = build(MATCH, t=9 * 60)["teams"]["A"]
        late = build(MATCH, t=45 * 60)["teams"]["A"]
        self.assertEqual(early["shots"], 0)
        self.assertEqual(late["shots"], 2)
        self.assertAlmostEqual(late["xg"], 0.8)

    def test_pass_accuracy_uses_only_passes_before_t(self):
        s = build(MATCH, t=45 * 60)
        self.assertEqual(s["teams"]["A"]["passes"], 1)
        self.assertEqual(s["teams"]["A"]["pass_acc"], 100.0)


class Feed(unittest.TestCase):
    def test_feed_keeps_notable_events_only(self):
        feed = build(MATCH, t=45 * 60)["feed"]
        kinds = {f["kind"] for f in feed}
        self.assertTrue(kinds.issubset({"goal", "shot", "set", "foul", "sub", "info"}))
        # التمريرات مش أحداث بارزة فمش بتظهر في الشريط
        self.assertNotIn("pass", kinds)

    def test_goal_line_carries_player_and_xg(self):
        feed = build(MATCH, t=45 * 60)["feed"]
        goals = [f for f in feed if f["kind"] == "goal"]
        self.assertEqual(len(goals), 2)
        self.assertIn("هدف!", goals[0]["text"])
        self.assertIn("xG=0.30", goals[0]["text"])

    def test_since_filters_the_feed_but_not_the_state(self):
        s = build(MATCH, t=45 * 60, since=25 * 60)
        self.assertTrue(all(f["min"] >= 25 for f in s["feed"]))
        self.assertEqual(s["score"], {"A": 2, "B": 0})

    def test_feed_is_capped(self):
        events = [xi(1, "A"), xi(2, "B")]
        for i in range(40):
            events.append(shot(100 + i, "A", [110, 40], 0.1, minute=0, second=i))
        feed = build(events, t=120)["feed"]
        self.assertEqual(len(feed), 15)


class XgLine(unittest.TestCase):
    def test_cumulative_and_monotonic_per_team(self):
        line = build(MATCH, t=45 * 60)["xg_line"]
        self.assertEqual([round(x[1], 2) for x in line["A"]], [0.30, 0.80])
        self.assertEqual([x[0] for x in line["A"]], [10.0, 30.0])
        self.assertEqual([round(x[1], 2) for x in line["B"]], [0.20])
        for team in ("A", "B"):
            vals = [x[1] for x in line[team]]
            self.assertEqual(vals, sorted(vals))


class PitchWindow(unittest.TestCase):
    def test_pitch_only_has_positional_event_types_and_is_capped(self):
        pitch = build(MATCH, t=45 * 60)["pitch"]
        self.assertLessEqual(len(pitch), 25)
        for p in pitch:
            self.assertIn(p["t"], {"Pass", "Carry", "Shot", "Pressure"})
            self.assertTrue(p["loc"])


class Seam(unittest.TestCase):
    def test_injected_analyse_is_used_instead_of_the_engine(self):
        calls = []

        def fake(prefix, team, other):
            calls.append((len(prefix), team, other))
            return {"counters": {"passes": 7, "shots": 3, "xg": 1.5, "press": 0, "corners": 0, "fouls": 0},
                    "details": {"shots": []}, "players": {}, "opp": other, "formation": []}

        s = build(MATCH, t=45 * 60, analyse=fake)
        self.assertEqual(len(calls), 2)                      # مرة لكل فريق
        self.assertEqual({c[1] for c in calls}, {"A", "B"})
        self.assertEqual(s["teams"]["A"]["passes"], 7)
        self.assertEqual(s["teams"]["A"]["shots"], 3)

    def test_basis_strings_explain_the_division(self):
        s = build(MATCH, t=45 * 60)
        basis = s["teams"]["A"]["basis"]
        self.assertIn("ppda", basis)
        self.assertTrue(basis["press_regain"] is None or "÷" in basis["press_regain"])

    def test_note_says_replay_not_live(self):
        self.assertIn("Replay", build(MATCH, t=0)["note"])

    def test_no_network_is_touched(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
            s = build(MATCH, t=45 * 60)
        self.assertEqual(s["home"], "A")


if __name__ == "__main__":
    unittest.main()
