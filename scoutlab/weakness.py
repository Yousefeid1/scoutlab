"""نقاط الضعف مرتبة بتأثيرها على النتيجة. المقياس: xG مستقبَل لكل مباراة (بديل للأهداف المتوقعة اللي بتتخسر).
الفئات ممكن تتداخل (تسديدة مرتدة من ركنية مثلًا)، فالأرقام مش بتتجمع."""
from __future__ import annotations

from collections import defaultdict

from .metrics import CH3, CH5, ch5

ZONES = ["six-yard", "جوه المنطقة (وسط)", "جوه المنطقة (جناح)", "برّه المنطقة (وسط)", "برّه المنطقة (جناح)"]


def shot_zone(x: float, y: float) -> str:
    if x >= 114 and 30 <= y <= 50:
        return ZONES[0]
    if x >= 102 and 18 <= y <= 62:
        return ZONES[1] if 30 <= y <= 50 else ZONES[2]
    return ZONES[3] if 18 <= y <= 62 else ZONES[4]


def level(cases: float, n_matches: int) -> str:
    lvl = 2 if cases >= 30 else (1 if cases >= 10 else 0)
    if n_matches < 3:
        lvl = 0
    elif n_matches < 6:
        lvl = min(lvl, 1)
    return ["منخفضة", "متوسطة", "عالية"][lvl]


def analyse(d: dict, details_for: dict, details_against: dict) -> dict:
    n = d["n"]
    A, F = d["totals_against"], d["totals_for"]
    shots = [s for s in details_against.get("shots", []) if s["group"] != "pen"]
    by_zone, by_ch = defaultdict(lambda: [0, 0.0, 0]), defaultdict(lambda: [0, 0.0, 0])
    for s in shots:
        z = by_zone[shot_zone(s["x"], s["y"])]
        z[0] += 1; z[1] += s["xg"]; z[2] += s["goal"]
        c = by_ch[ch5(s["y"])]
        c[0] += 1; c[1] += s["xg"]; c[2] += s["goal"]
    zone_rows = [{"name": k, "shots": v[0], "xg": v[1], "xg_pm": v[1] / n, "goals": v[2]} for k, v in by_zone.items()]
    ch_rows = [{"name": CH5[k], "shots": v[0], "xg": v[1], "xg_pm": v[1] / n, "goals": v[2],
                "entries": d["ft_against"][k]} for k, v in by_ch.items()]
    zone_rows.sort(key=lambda r: -r["xg"]); ch_rows.sort(key=lambda r: -r["xg"])
    L = details_for.get("losses", [])
    own = [l for l in L if l["own_half"]]
    band = defaultdict(lambda: [0, 0])
    for l in own:
        b = 0 if l["y"] < 27 else (1 if l["y"] <= 53 else 2)
        band[b][0] += 1; band[b][1] += l["danger"]
    band_rows = [{"name": CH3[b], "losses": v[0], "dangerous": v[1]} for b, v in sorted(band.items())]
    items = []
    # 1) خسارة الكرة
    dang, tot = F.get("loss_own_half_dangerous", 0), F.get("loss_own_half", 0)
    items.append({"key": "loss", "title": "خسارة الكرة في نصفهم الدفاعي", "xg_pm": d["loss_own_half_xg_pm"],
                  "cases": tot, "detail": f"{dang:g} من {tot:g} خسارة في نصفهم انتهت بتسديدة ضدهم خلال 15 ثانية؛ مجموع xG {F.get('loss_own_half_xg', 0):.2f} في كل العينة",
                  "bench_key": None})
    # 2) كسرهم من جهة
    if ch_rows:
        top = ch_rows[0]
        items.append({"key": "channel", "title": f"التسديد عليهم بيجي من {top['name']} (من وجهة نظر المهاجم)", "xg_pm": top["xg_pm"],
                      "cases": top["shots"], "detail": f"{top['shots']} تسديدة، xG {top['xg']:.2f}، و{top['entries']:g} دخول للثلث الأخير من نفس الجهة", "bench_key": None})
    # 3) ثوابت
    sp_shots = A.get("sh_corner", 0) + A.get("sh_fk", 0)
    items.append({"key": "setpiece", "title": "الكرات الثابتة ضدهم (ركنيات + ضربات حرة)", "xg_pm": d["sp_xga_pm"], "cases": sp_shots,
                  "detail": f"{sp_shots:g} تسديدة، xG {A.get('xg_corner', 0) + A.get('xg_fk', 0):.2f}، {A.get('goals_corner', 0) + A.get('goals_fk', 0):g} هدف؛ {A.get('corners', 0):g} ركنية ضدهم",
                  "bench_key": "sp_xga_pm"})
    # 4) مناطق التسديد
    if zone_rows:
        z = zone_rows[0]
        items.append({"key": "zone", "title": f"أخطر منطقة بيتسدد منها عليهم: {z['name']}", "xg_pm": z["xg_pm"], "cases": z["shots"],
                      "detail": f"{z['shots']} تسديدة، xG {z['xg']:.2f}، {z['goals']} هدف", "bench_key": None})
    # 5) مرتدات
    items.append({"key": "counter", "title": "الهجمات المرتدة ضدهم", "xg_pm": d["counter_xga_pm"], "cases": A.get("sh_counter", 0),
                  "detail": f"{A.get('sh_counter', 0):g} تسديدة مرتدة، xG {A.get('xg_counter', 0):.2f}", "bench_key": "counter_xga_pm"})
    for it in items:
        it["confidence"] = level(it["cases"], n)
    items.sort(key=lambda r: -r["xg_pm"])
    return {"items": items, "zones": zone_rows, "channels": ch_rows, "loss_bands": band_rows}
