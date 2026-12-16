"""خطة مقترحة ضد الفريق: فرضية مبنية على الأرقام، كل توصية مربوطة بالمؤشر اللي طلّعها.
قواعد صريحة (مش موديل): لو فيه قراءتين معقولتين للأرقام بنعرضهم الاتنين."""
from __future__ import annotations

from .findings import CATALOG, rank_of


def _z(sc, key):
    st = sc.stats.get(key)
    if not st or key not in sc.derived:
        return 0.0
    return (sc.derived[key] - st["mean"]) / st["sd"]


def build(sc) -> dict:
    d = sc.derived
    z = lambda k: _z(sc, k)          # noqa: E731
    shapes, readings, lanes = [], [], []

    def val(k):
        return CATALOG[k]["fmt"].format(d[k])

    # شكل مقترح: القواعد بالأولوية حسب قوة الإشارة
    cands = []
    if z("ppda") <= -0.75:
        cands.append((abs(z("ppda")), "3-4-3 أو 3-5-2", "ضغطهم عالي: PPDA {v} (z={z:.1f}). ثلاثي خلفي مع الحارس بيدّي لاعب زيادة في البناء قدام الضغط.".format(v=val("ppda"), z=z("ppda")), ["ppda"]))
    if z("ppda") >= 0.75:
        cands.append((abs(z("ppda")), "4-3-3 أو 4-2-3-1 باستحواذ", "ضغطهم خفيف: PPDA {v} (z={z:.1f}). تقدر تبني بهدوء وتاخد الكرة.".format(v=val("ppda"), z=z("ppda")), ["ppda"]))
    if z("cross_pm") >= 0.75:
        cands.append((abs(z("cross_pm")), "5-3-2 أو 4-2-3-1 بمدافعين أقوياء هوائيًا", "بيعتمدوا على العرضيات: {v} عرضية في المباراة (z={z:.1f}).".format(v=val("cross_pm"), z=z("cross_pm")), ["cross_pm"]))
    if z("counter_xg_pm") >= 0.75:
        cands.append((abs(z("counter_xg_pm")), "3-2-5 أو 4-2-4 مع rest defence من 3+2", "خطرين في المرتدة: {v} xG (z={z:.1f}).".format(v=val("counter_xg_pm"), z=z("counter_xg_pm")), ["counter_xg_pm"]))
    if z("gk_long_share") <= -0.75:
        cands.append((abs(z("gk_long_share")), "4-4-2 بضغط متوسط-عالي (مهاجمين على الـ CBs)", "بيبنوا قصير من الحارس: {v} كرات طويلة بس (z={z:.1f}).".format(v=val("gk_long_share"), z=z("gk_long_share")), ["gk_long_share"]))
    cands.sort(key=lambda c: -c[0])
    for _, shape, why, keys in cands[:2]:
        shapes.append({"shape": shape, "why": why, "keys": keys})
    if not shapes:
        shapes.append({"shape": "4-2-3-1 متوازن", "why": "مفيش مؤشر في العينة فوق أو تحت متوسط البطولة بـ0.75 انحراف معياري يدفع لشكل مختلف. الاختيار هنا مش مدعوم بالداتا.", "keys": []})

    # جهة الهجوم
    d_for, d_ag = d["box_for_maxshare"], d["box_against_maxshare"]
    from .metrics import CH3
    if z("box_for_maxshare") >= 0.75:
        lanes.append({"text": f"اقفل الجهة {CH3[d['box_for_maxch']]} (من وجهتهم): {d_for:.1f}% من دخولهم للمنطقة منها.", "keys": ["box_for_maxshare"]})
    if z("box_against_maxshare") >= 0.75:
        lanes.append({"text": f"هاجم من {CH3[d['box_against_maxch']]} (من وجهة نظر فريقك): {d_ag:.1f}% من دخول الخصوم لمنطقتهم من هناك.", "keys": ["box_against_maxshare"]})

    # قراءتين
    gk_weak, bu_good = z("gk_long_share") <= -0.75, z("bu_final_rate") >= 0.75
    if gk_weak and bu_good:
        readings.append({"theme": "الضغط على بنائهم من الخلف",
            "A": {"text": f"اضغط عالي: بيبنوا قصير ({val('gk_long_share')} كرات طويلة بس مقابل متوسط {sc.stats['gk_long_share']['mean']:.1f}%) فالحارس والـ CBs هما نقطة الضغط.", "keys": ["gk_long_share"]},
            "B": {"text": f"ماتضغطش عالي: بنائهم من الخلف ناجح ({val('bu_final_rate')} بيوصلوا للثلث الأخير مقابل متوسط {sc.stats['bu_final_rate']['mean']:.1f}%)، فلو الضغط اتكسر المساحة هتتفتح وراك. كتلة متوسطة أسلم.", "keys": ["bu_final_rate"]}})
    if z("xga_pm") <= -0.75 and z("xg_pm") >= 0.75:
        readings.append({"theme": "قوتهم هجوم ولا دفاع؟",
            "A": {"text": f"هما قويين في الجهتين (xG {val('xg_pm')} مقابل {val('xga_pm')} ضدهم): الأسلم تلعب على الكرات الثابتة والتحولات.", "keys": ["xg_pm", "xga_pm"]},
            "B": {"text": "العينة 3 مباريات بس: ممكن تكون الأرقام نتيجة جودة الخصوم اللي قابلتهم، مش قوة حقيقية. الداتا ما بتفصلش الاتنين.", "keys": []}})
    if z("sp_xg_for_share") >= 0.75 and z("sp_xga_pm") <= 0.0:
        readings.append({"theme": "الكرات الثابتة",
            "A": {"text": f"خطرين من الثوابت ({val('sp_xg_for_share')} من xG) فقلّل الأخطاء والركنيات حوالين منطقتك.", "keys": ["sp_xg_for_share"]},
            "B": {"text": f"بس هما نفسهم صلبين ضد الثوابت (xG مستقبَل {val('sp_xga_pm')} للمباراة)، فمتبنيش خطتك الهجومية على الثوابت.", "keys": ["sp_xga_pm"]}})
    return {"shapes": shapes, "lanes": lanes, "readings": readings}
