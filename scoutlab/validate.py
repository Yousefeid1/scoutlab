"""فحوصات اتساق داخلية: بنقارن اللي المحرك بيحسبه بحاجات مستقلة في نفس الداتا.
دي مش قياس دقة الداتا نفسها (دي بتسجيل بشري)، دي بتثبّت إن الكود بيقرأ الداتا صح."""
from __future__ import annotations

from . import data, metrics


def check_match(m: dict) -> list[tuple[str, bool, str]]:
    ev = data.events(m["match_id"])
    h, a = data.home_away(m)
    res = {t: metrics.analyse_match(ev, t) for t in (h, a)}
    out = []
    # 1) الأهداف: تسديدات هدف + أهداف عكسية = النتيجة النهائية (من غير ركلات الترجيح)
    goals = {h: 0, a: 0}
    for e in ev:
        if e["period"] > 4:
            continue
        if e["type"]["name"] == "Shot" and e["shot"]["outcome"]["name"] == "Goal":
            goals[e["team"]["name"]] += 1
        if e["type"]["name"] == "Own Goal Against":
            goals[a if e["team"]["name"] == h else h] += 1
    out.append(("الأهداف = النتيجة", goals == {h: m["home_score"], a: m["away_score"]},
                f"events {goals[h]}-{goals[a]} مقابل {m['home_score']}-{m['away_score']}"))
    # 2) عدد التمريرات في المحرك = عدد أحداث Pass في الداتا
    for t in (h, a):
        n = sum(1 for e in ev if e["type"]["name"] == "Pass" and e["team"]["name"] == t and e["period"] <= 4)
        out.append((f"عدد تمريرات {t}", int(res[t]["counters"]["passes"]) == n, f"{res[t]['counters']['passes']:g} مقابل {n}"))
    # 3) دقايق اللاعبين: مجموع دقايق فريق = 11 لاعب × مدة المباراة (±) إلا لو في كروت حمرا
    for t in (h, a):
        tot = sum(p.get("min", 0) for p in res[t]["players"].values())
        dur = res[t]["counters"]["minutes"]
        red = any(("Red" in c or c == "Second Yellow") for e in ev if e["team"]["name"] == t
                  for c in [(e.get("foul_committed", {}).get("card", {}).get("name", "") or "") +
                            (e.get("bad_behaviour", {}).get("card", {}).get("name", "") or "")])
        ok = red or abs(tot - 11 * dur) < 1.0
        out.append((f"دقايق لاعبي {t}", ok, f"{tot:.1f} مقابل {11 * dur:.1f}" + (" (كارت أحمر)" if red else "")))
    # 4) xG لكل فريق: مجموع الـ shots = counters
    for t in (h, a):
        x = sum(e["shot"]["statsbomb_xg"] for e in ev if e["type"]["name"] == "Shot" and e["team"]["name"] == t and e["period"] <= 4)
        out.append((f"مجموع xG {t}", abs(x - res[t]["counters"].get("xg", 0)) < 1e-6, f"{x:.3f}"))
    return out


def run(competition: int, season: int, limit: int | None = None) -> int:
    ms = data.matches(competition, season)[:limit]
    bad = 0
    total = 0
    for m in ms:
        for name, ok, info in check_match(m):
            total += 1
            if not ok:
                bad += 1
                h, a = data.home_away(m)
                print(f"فشل: {m['match_id']} {h}-{a} | {name} | {info}")
    print(f"تم فحص {len(ms)} مباراة، {total} فحص، فشل {bad}")
    return bad
