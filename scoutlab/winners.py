# -*- coding: utf-8 -*-
"""إيه اللي بيفرّق الفرق اللي كسبت عن اللي خسرت، جوه نفس البطولة.

الطريقة: بنحسب نقاط كل فريق من نتايج مبارياته في البطولة، وبنقسم الفرق لنص أعلى ونص أقل
(أعلى وأوطى ربع)، وبنقارن متوسط كل مؤشر بينهم مع حجم الأثر (Cohen's d). بعدين بنشوف الفريق
بتاعنا فين من كل مؤشر. كل ده ارتباط جوه البطولة دي، مش سبب ولا ضمان.
"""
from __future__ import annotations

import statistics

from . import analysis, data
from .findings import CATALOG

# المؤشرات اللي مدرب يقدر يغيّرها فعلاً (الباقي موهبة أو ظروف)
COACHABLE = {
    "ppda": "شدة الضغط", "press_regain": "نجاح الضغط", "bu_final_rate": "الخروج من الخلف",
    "loss_own_half_pm": "خسارة الكرة في نصفهم", "box_conceded_pm": "دخول الخصوم للمنطقة",
    "sp_xga_pm": "xG ثوابت ضدهم", "pass_share": "حصة التمريرات", "cross_pm": "العرضيات",
    "loss_own_half_shot_pm": "تسديدات بعد خسارة الكرة", "gk_long_share": "كرات الحارس الطويلة",
    "sp_xg_for_share": "حصة الثوابت من xG", "bu_final_rate": "الخروج من الخلف",
}


def points_table(competition: int, season: int) -> dict:
    pts: dict[str, int] = {}
    for m in data.matches(competition, season):
        h, a = data.home_away(m)
        hs, as_ = m["home_score"], m["away_score"]
        pts.setdefault(h, 0); pts.setdefault(a, 0)
        if hs > as_:
            pts[h] += 3
        elif as_ > hs:
            pts[a] += 3
        else:
            pts[h] += 1; pts[a] += 1
    return pts


def analyse(competition: int, season: int, team: str | None = None) -> dict:
    pts = points_table(competition, season)
    bench = analysis.competition_benchmark(competition, season)
    teams = [t for t in bench if t in pts]
    if len(teams) < 8:
        return {"error": "عدد الفرق قليل للمقارنة", "n": len(teams)}
    ranked = sorted(teams, key=lambda t: -pts[t])
    k = max(2, len(ranked) // 4)
    top, bottom = ranked[:k], ranked[-k:]
    rows = []
    for key, label in COACHABLE.items():
        tv = [bench[t].get(key) for t in top if isinstance(bench[t].get(key), (int, float))]
        bv = [bench[t].get(key) for t in bottom if isinstance(bench[t].get(key), (int, float))]
        if len(tv) < 2 or len(bv) < 2:
            continue
        mt, mb = statistics.fmean(tv), statistics.fmean(bv)
        sd = statistics.pstdev(tv + bv) or 1e-9
        d = (mt - mb) / sd
        mine = bench.get(team, {}).get(key) if team else None
        pct = None
        if isinstance(mine, (int, float)):
            vals = sorted(v for v in (bench[t].get(key) for t in teams) if isinstance(v, (int, float)))
            if vals:
                pct = sum(1 for v in vals if v <= mine) / len(vals) * 100
        rows.append({"key": key, "label": label, "winners": round(mt, 3), "losers": round(mb, 3),
                     "diff": round(mt - mb, 3), "effect": round(d, 2), "mine": mine,
                     "percentile": round(pct, 0) if pct is not None else None})
    rows.sort(key=lambda r: -abs(r["effect"]))
    return {"competition": competition, "season": season, "n_teams": len(teams),
            "top": top, "bottom": bottom, "team": team, "rows": rows,
            "note": "ارتباط جوه البطولة دي: الفرق اللي كسبت كانت كده أكتر. مش سبب ومش ضمان."}
