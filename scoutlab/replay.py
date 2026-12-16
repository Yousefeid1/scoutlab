"""وضع الـ replay: بيشغّل مباراة مسجّلة كأنها بتلعب دلوقتي. منفصل تمامًا عن طبقة الويب.

state_at(match_id, t) بتحسب كل حاجة من الأحداث لحد الثانية t (stateless)، فالموقع بيسأل كل ثانية أو اتنين.
لايف حقيقي = نفس الدالة لكن الأحداث جاية من مصدر مدفوع أو من الفيديو (انظر stream.py).
"""
from __future__ import annotations

from collections import OrderedDict

from . import analysis, data, findings, metrics, ratings

_EV_CACHE: "OrderedDict[int, list]" = OrderedDict()
_MIN_INSIGHT_MIN = 15   # قبل دقيقة 15 الأرقام متقلبة جدًا فمنطلعش استنتاجات

NOTABLE = {"Shot", "Foul Committed", "Substitution", "Bad Behaviour", "Half Start", "Half End"}


def _events(mid: int) -> list[dict]:
    if mid in _EV_CACHE:
        _EV_CACHE.move_to_end(mid)
        return _EV_CACHE[mid]
    ev = sorted((e for e in data.events(mid) if e["period"] <= 4), key=lambda e: e["index"])
    _EV_CACHE[mid] = ev
    while len(_EV_CACHE) > 2:      # ذاكرة قليلة على الاستضافة المجانية
        _EV_CACHE.popitem(last=False)
    return ev


def _desc(e: dict) -> tuple[str, str] | None:
    t = e["type"]["name"]
    pl = e.get("player", {}).get("name", "")
    if t == "Shot":
        s = e["shot"]
        out = {"Goal": "هدف!", "Saved": "تسديدة اتصدّت", "Saved to Post": "تسديدة اتصدّت للقائم", "Off T": "تسديدة برّه",
               "Blocked": "تسديدة اتصدّت من مدافع", "Wayward": "تسديدة بعيدة", "Post": "قائم", "Saved Off Target": "تسديدة اتصدّت"}.get(s["outcome"]["name"], "تسديدة")
        return ("goal" if s["outcome"]["name"] == "Goal" else "shot"), f"{out} ({pl}) xG={s['statsbomb_xg']:.2f}"
    if t == "Pass" and e["pass"].get("type", {}).get("name") == "Corner":
        return "set", f"ركنية ({pl})"
    if t == "Pass" and e["pass"].get("type", {}).get("name") == "Free Kick":
        return "set", f"ضربة حرة ({pl})"
    if t == "Foul Committed":
        card = e.get("foul_committed", {}).get("card", {}).get("name") or ""
        return "foul", f"خطأ من {pl}" + (f" ({'كارت أحمر' if 'Red' in card else 'كارت أصفر'})" if card else "")
    if t == "Substitution":
        return "sub", f"تبديل: خرج {pl} ودخل {e['substitution']['replacement']['name']}"
    if t == "Half Start":
        return "info", "بداية الشوط"
    if t == "Half End":
        return "info", "نهاية الشوط"
    return None


def match_info(mid: int, ms: list[dict]) -> dict:
    m = next(x for x in ms if x["match_id"] == mid)
    h, a = data.home_away(m)
    return {"home": h, "away": a, "date": m["match_date"], "stage": m["competition_stage"]["name"],
            "final": [m["home_score"], m["away_score"]]}


def state_at(mid: int, competition_id: int, season_id: int, home: str, away: str, t: float,
             since: float = 0.0, focus: str | None = None) -> dict:
    return build_state(_events(mid), competition_id, season_id, home, away, t, since)


def build_state(ev: list[dict], competition_id: int, season_id: int, home: str, away: str, t: float,
                since: float = 0.0, analyse=None) -> dict:
    """نفس الحساب لأي قايمة أحداث مرتّبة (مسجّلة أو جاية من الفيديو عن طريق stream.analyse_stream)."""
    analyse = analyse or (lambda prefix, tm, other: metrics.analyse_match(prefix, tm, other))
    end_total = max(tsec for tsec in (metrics.tsec(e) for e in ev))
    t = max(0.0, min(t, end_total))
    prefix = [e for e in ev if metrics.tsec(e) <= t]
    score = {home: 0, away: 0}
    feed = []
    for e in prefix:
        if e["type"]["name"] == "Shot" and e["shot"]["outcome"]["name"] == "Goal":
            score[e["team"]["name"]] += 1
        if e["type"]["name"] == "Own Goal Against":
            other = away if e["team"]["name"] == home else home
            score[other] += 1
        if metrics.tsec(e) > since:
            d = _desc(e)
            if d:
                item = {"min": e["minute"], "team": e["team"]["name"], "kind": d[0], "text": d[1]}
                if "confidence" in e:
                    item["conf"] = round(float(e["confidence"]), 2)
                feed.append(item)
    teams = {}
    res = {tm: analyse(prefix, tm, away if tm == home else home) for tm in (home, away)}
    minutes = max(t / 60.0, 0.01)
    n_eff = minutes / 90.0
    try:
        bench = analysis.competition_benchmark(competition_id, season_id)
    except Exception:  # noqa: BLE001
        bench = None
    stats = None
    if bench:
        per = {k: v for k, v in bench.items()}
        stats = findings.bench_stats(per)
    for tm, other in ((home, away), (away, home)):
        d = metrics.derive([{"own": res[tm], "opp": res[other]}], n_eff=n_eff)
        C = res[tm]["counters"]
        insights = []
        if stats and minutes >= _MIN_INSIGHT_MIN:
            for f in findings.build_findings(d, tm, {k: _without(s, tm) for k, s in stats.items()})[:4]:
                insights.append({"kind": f["kind"], "obs": f["obs"], "rec": f["rec"], "basis":
                                 f"أساس: {minutes:.0f} دقيقة لعب، الأرقام بتتحسب للـ90 دقيقة، ثقة منخفضة إلى متوسطة"})
        pts = [{"x": s["x"], "y": s["y"], "xg": s["xg"], "goal": s["goal"]} for s in res[tm]["details"].get("shots", [])]
        teams[tm] = {
            "shots": C.get("shots", 0), "xg": round(C.get("xg", 0), 2), "passes": C.get("passes", 0),
            "pass_acc": round(d["pass_acc"], 1), "pass_share": round(d["pass_share"], 1),
            "ppda": round(d["ppda"], 1) if C.get("def_act_high") else None,
            "press": C.get("press", 0), "press_regain": round(d["press_regain"], 1),
            "loss_own_half": C.get("loss_own_half", 0), "corners": C.get("corners", 0),
            "fouls": C.get("fouls", 0), "box_entries": sum(d["box_for"]),
            "ft_entries": sum(d["ft_for"]), "shot_points": pts, "insights": insights,
            "basis": {"ppda": d["calc"].get("ppda"), "press_regain": d["calc"].get("press_regain")},
            "stream": res[tm].get("stream"),
            "dribbles": C.get("dribbles", 0), "dribbles_ok": C.get("dribbles_ok", 0),
            "players": ratings.table(res[tm]["players"]),
            "formation": res[tm].get("formation", []),
        }
    xg_line = {tm: [] for tm in (home, away)}
    cum = {home: 0.0, away: 0.0}
    for e in prefix:
        if e["type"]["name"] == "Shot":
            cum[e["team"]["name"]] += e["shot"]["statsbomb_xg"]
            xg_line[e["team"]["name"]].append([round(metrics.tsec(e) / 60, 1), round(cum[e["team"]["name"]], 2)])
    recent = [e for e in prefix[-60:] if e.get("location")]
    pitch_events = [{"t": e["type"]["name"], "team": e["team"]["name"], "loc": e["location"],
                     "end": (e.get("pass") or {}).get("end_location") or (e.get("carry") or {}).get("end_location")}
                    for e in recent if e["type"]["name"] in ("Pass", "Carry", "Shot", "Pressure")][-25:]
    return {"t": t, "clock": f"{int(t // 60):02d}:{int(t % 60):02d}", "end": end_total, "score": score,
            "home": home, "away": away, "teams": teams, "feed": feed[-15:], "xg_line": xg_line,
            "pitch": pitch_events, "finished": t >= end_total,
            "note": "Replay لمباراة مسجّلة (StatsBomb). مفيش بث لحظي حقيقي بدون مصدر مدفوع."}


def _without(s: dict, team: str) -> dict:
    vals = {k: v for k, v in s["vals"].items()}
    return {"mean": s["mean"], "sd": s["sd"], "vals": vals}
