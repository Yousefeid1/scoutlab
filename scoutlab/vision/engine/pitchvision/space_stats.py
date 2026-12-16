"""إحصاءات من مساحة الصورة: مبتعتمدش على إحداثيات الملعب خالص.

لما معايرة الكاميرا تفشل (تصوير محمول، لقطة مقرّبة، ملعب من غير خطوط واضحة) كل
مقاييس الأحداث بتسقط لصفر، وده بيوحي إن المحرك مش شغال وهو شغال. الملف ده بيحسب
اللي ممكن يتقاس من الصورة نفسها:

  * نسبة الاستحواذ: في كل إطار فيه كرة، أقرب لاعب للكرة وأي فريق، وبيتجمعوا.
  * عدد اللاعبين المكتشفين لكل فريق لكل إطار.
  * نسبة الإطارات اللي الكرة ظاهرة فيها.

دي تقديرات من مساحة الصورة، مش أحداث StatsBomb: مفيش تمريرات ولا تسديدات ولا
مسافات بالمتر هنا.
"""
from __future__ import annotations

import math
import statistics
from collections import Counter


def _ball_uv(ball):
    if not ball:
        return None
    if isinstance(ball, (tuple, list)) and len(ball) >= 2:
        return float(ball[0]), float(ball[1])
    if isinstance(ball, dict):
        for k in ("uv", "xy", "centre", "center", "x"):
            v = ball.get(k)
            if isinstance(v, (tuple, list)) and len(v) >= 2:
                return float(v[0]), float(v[1])
        if "x" in ball and "y" in ball:          # الشكل اللي الـpipeline بيكتبه
            return float(ball["x"]), float(ball["y"])
    return None


def _player_point(p):
    """نقطة اللاعب اللي بنقيس منها القرب: وسط الصندوق، أو القدمين لو متاحين."""
    if isinstance(p, dict):
        for k in ("foot", "feet", "uv"):
            v = p.get(k)
            if isinstance(v, (tuple, list)) and len(v) >= 2:
                return float(v[0]), float(v[1])
        x, y, w, h = (p.get("x"), p.get("y"), p.get("w"), p.get("h"))
        if None not in (x, y, w, h):
            return float(x) + float(w) / 2.0, float(y) + float(h) / 2.0
    return None


def _team(p):
    t = p.get("team") if isinstance(p, dict) else None
    if isinstance(t, (int, float)):
        return int(t)
    return t


def image_space_stats(records, team_names=None) -> dict:
    """records: أي قايمة إطارات فيها {'players': [...], 'ball': ...}."""
    team_names = team_names or {}
    frames = 0
    ball_frames = 0
    possess = Counter()
    per_frame_team = Counter()
    player_counts = []
    for r in records:
        frames += 1
        players = r.get("players") or []
        player_counts.append(len(players))
        for p in players:
            per_frame_team[_team(p)] += 1
        uv = _ball_uv(r.get("ball"))
        if uv is None:
            continue
        best, best_d = None, None
        for p in players:
            pt = _player_point(p)
            if pt is None:
                continue
            d = math.dist(uv, pt)
            if best_d is None or d < best_d:
                best, best_d = p, d
        if best is None:
            continue
        ball_frames += 1
        possess[_team(best)] += 1

    # حاجز التغطية: نسبة الاستحواذ بتتنشر بس لو الفريقين متغطّيين بشكل متقارب.
    # الفريق اللي بيتصنّف منه لاعبين أكتر بياخد نسبة أعلى بحكم الطريقة نفسها،
    # فلو التغطية مش متوازنة الرقم بيتخفي ويظهر عدد اللاعبين المصنّفين بدله.
    coverage = {str(k): round(v / frames, 2) for k, v in per_frame_team.items() if frames}
    labelled = {k: v for k, v in coverage.items() if k not in ("-1", "other", "None")}
    balanced = True
    if len(labelled) == 2:
        vals = sorted(labelled.values())
        balanced = bool(vals[0]) and (vals[1] / vals[0]) <= 60.0 / 40.0
    elif len(labelled) < 2:
        balanced = False

    known = {k: v for k, v in possess.items() if k not in (None, -1, "other")}
    total_known = sum(known.values())
    share = {str(k): round(v / total_known, 3) for k, v in sorted(known.items(), key=lambda kv: str(kv[0]))} if total_known else {}
    names = {str(k): (team_names.get(k) or team_names.get(str(k)) or f"team {k}") for k in known}
    return {
        "frames_analysed": frames,
        "ball_visible": {"frames": ball_frames, "of": frames,
                         "share": round(ball_frames / frames, 3) if frames else 0.0},
        "players_per_frame": {
            "mean": round(statistics.fmean(player_counts), 2) if player_counts else 0,
            "median": statistics.median(player_counts) if player_counts else 0,
            "min": min(player_counts) if player_counts else 0,
            "max": max(player_counts) if player_counts else 0,
        },
        "players_per_team_per_frame": {
            str(k): round(v / frames, 2) for k, v in per_frame_team.items() if frames
        },
        "possession_share": share if balanced else None,
        "possession_available": balanced,
        "possession_reason": (None if balanced else
                              "تصنيف الفريقين غير متوازن: الفريقين مش متغطّيين بنفس القدر، "
                              "فالنسبة مش منشورة"),
        "team_label_coverage": coverage,
        "possession_team_names": names,
        "possession_frames": total_known,
        "unassigned_possession_frames": possess.get(-1, 0),
        "note": ("تقدير من مساحة الصورة: أقرب لاعب للكرة وأي فريق، مش أحداث StatsBomb. "
                 "مفيش تمريرات ولا تسديدات ولا مسافات بالمتر هنا."),
        "method": "nearest player to the ball in image space, per frame, then aggregated by team",
    }
