# -*- coding: utf-8 -*-
"""تفصيل القرار عن التنفيذ لكل لاعب.

الفكرة: لاعب بيفشل في التنفيذ (اختار صح وغلط في الضربة) غير لاعب بيختار غلط.
- لما يكون فيه 360 freeze frame: بنشوف مكان كل اللاعبين في لحظة التمريرة، وبنقارن قيمة الاختيار
  اللي عمله بقيمة أحسن اختيار كان متاح. الفرق = فجوة قرار. دي **مقيسة**.
- من غير freeze frame: بنقارن قيمة المنطقة اللي لعب فيها بمتوسط نفس نوع تمريرته عنده.
  دي **مستنتجة**: بتقول التمريرة كانت قليلة القيمة، مش إن كان فيه زميل أحسن متاح.
"""
from __future__ import annotations

import math

from . import data

GOAL = (120.0, 40.0)
DECISION_DELTA = 0.010    # قرار غلط = الاختيار أقل من أحسن اختيار متاح بـ 0.01 VAEP أو أكتر
PRESSURE_R = 6.0           # مسافة الخصم اللي بتتحسب ضغط
LANE_R = 2.5               # مسافة الخصم من خط التمريرة اللي بتقفل المسار


XT = None       # نموذج xT (scoutlab.xt)
VAEP = None     # نموذج إتمام التمريرة (scoutlab.vaep) — لو موجود بنقيّم الاختيار بقيمة VAEP


def _option(a, b, frame) -> float:
    """قيمة الاختيار: VAEP (إتمام × مكسب − فقد × خسارة) لو النموذج موجود، وإلا xT للوصول."""
    if VAEP is not None:
        from . import vaep as _v
        return _v.option_value(VAEP, XT, a, b, frame)
    return _v_basic(b)


def _v_basic(loc) -> float:
    """قيمة المكان: من شبكة xT لو موجودة، وإلا بديل مسافة بسيط (ومعلن إنه بديل)."""
    if not loc:
        return 0.0
    if XT is not None:
        from . import xt as _xt
        return _xt.value(XT, loc)
    x, y = float(loc[0]), float(loc[1])
    d = math.hypot(GOAL[0] - x, GOAL[1] - y)
    centrality = 1.0 - min(1.0, abs(y - 40.0) / 40.0)
    return max(0.0, (1.0 - d / 120.0) ** 2) * (0.55 + 0.45 * centrality)


def _pressure(loc, frame) -> int:
    if not loc:
        return 0
    n = 0
    for p in frame:
        if p.get("teammate") or p.get("actor"):
            continue
        q = p.get("location") or [0, 0]
        if math.hypot(q[0] - loc[0], q[1] - loc[1]) <= PRESSURE_R:
            n += 1
    return n


def _lane_blocked(a, b, frame) -> bool:
    if not a or not b:
        return False
    ax, ay = a
    bx, by = b
    for p in frame:
        if p.get("teammate") or p.get("actor"):
            continue
        q = p.get("location") or [0, 0]
        # مسافة النقطة من القطعة المستقيمة
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        if L2 == 0:
            continue
        t = max(0.0, min(1.0, ((q[0] - ax) * dx + (q[1] - ay) * dy) / L2))
        px, py = ax + t * dx, ay + t * dy
        if math.hypot(q[0] - px, q[1] - py) <= LANE_R:
            return True
    return False


RECEIVER_R = 3.0          # لو أقرب خصم للزميل أقرب من كده، الاختيار مش متاح فعليًا
MAX_PASS_D = 32.0         # أقصى مسافة تمريرة نعتبرها "متاحة" للاعب (وحدة = ياردة)


def _playable(ev, p, frame) -> bool:
    """هل التمريرة للزميل ده كانت متاحة فعلًا؟ (مش مقفول من خصم ملاصق، والمسار مفتوح)"""
    q = p.get("location")
    if not q:
        return False
    a = ev.get("location")
    if a and math.hypot(q[0] - a[0], q[1] - a[1]) > MAX_PASS_D:
        return False
    if _pressure(q, frame) > 0 and _nearest(q, frame) <= RECEIVER_R:
        return False
    return not _lane_blocked(ev.get("location"), q, frame)


def _nearest(loc, frame) -> float:
    best = 1e9
    for p in frame:
        if p.get("teammate") or p.get("actor"):
            continue
        q = p.get("location") or [0, 0]
        best = min(best, math.hypot(q[0] - loc[0], q[1] - loc[1]))
    return best


def _best_option(ev, frame) -> tuple[float, str | None]:
    """أعلى قيمة متاحة لزميل في الـ freeze frame، بعد خصم ضغط وقفل المسار."""
    best, who = -1.0, None
    loc = ev.get("location")
    for p in frame:
        if not p.get("teammate") or p.get("actor") or p.get("keeper"):
            continue
        q = p.get("location")
        if not q:
            continue
        if not _playable(ev, p, frame):
            continue
        v = _option(ev.get("location"), q, frame)
        if v > best:
            best, who = v, p.get("player") or None
    return max(0.0, best), who


def match_split(events: list[dict], team: str, frames: list[dict] | None) -> dict:
    """لكل لاعب في الفريق: محاولات، فجوة قرار، أخطاء تنفيذ، أخطاء قرار.
    frames = قايمة 360 (كل عنصر فيه event_uuid و freeze_frame). لو None، الحكم على القرار مستنتج."""
    by_uuid = {}
    for fr in frames or []:
        u = fr.get("event_uuid") or (fr.get("event") or {}).get("id")
        if u:
            by_uuid[u] = fr.get("freeze_frame") or []
    P: dict[str, dict] = {}
    measured = frames is not None
    for e in events:
        if e.get("type", {}).get("name") != "Pass":
            continue
        if e.get("team", {}).get("name") != team:
            continue
        pl = e.get("player") or {}
        name = pl.get("name") or "غير معروف"
        p = P.setdefault(name, {"passes": 0, "completed": 0, "decision_err": 0, "exec_err": 0,
                                "gap_sum": 0.0, "gap_n": 0, "rel_sum": 0.0})
        p["passes"] += 1
        ok = "outcome" not in (e.get("pass") or {})
        p["completed"] += 1 if ok else 0
        frame = by_uuid.get(e.get("id")) or []
        end = (e.get("pass") or {}).get("end_location")
        if measured and frame:
            best, _who = _best_option(e, frame)
            chosen = _option(e.get("location"), end, frame)
            gap = max(0.0, best - chosen)
            rel = (chosen / best) if best > 1e-9 else None
            p["gap_sum"] += gap
            p["rel_sum"] += rel if rel is not None else 0.0
            p["gap_n"] += 1
            if gap >= DECISION_DELTA:
                p["decision_err"] += 1
            elif not ok:
                p["exec_err"] += 1
        else:
            if not ok:
                p["exec_err"] += 1
    for name, p in P.items():
        p["mean_gap"] = (p["gap_sum"] / p["gap_n"]) if p["gap_n"] else None
        p["mean_rel"] = (p["rel_sum"] / p["gap_n"]) if p["gap_n"] else None
        p["mean_gap"] = (p["gap_sum"] / p["gap_n"]) if p["gap_n"] else None
        p["exec_rate"] = (p["exec_err"] / p["passes"]) if p["passes"] else 0.0
        p["dec_rate"] = (p["decision_err"] / p["passes"]) if p["passes"] else 0.0
        p["decision_measured"] = bool(measured and p["gap_n"] > 0)
    return {"team": team, "measured": measured, "players": P,
            "thresholds": {"decision_delta": DECISION_DELTA, "pressure_r": PRESSURE_R,
                           "lane_r": LANE_R, "receiver_r": RECEIVER_R, "max_pass_d": MAX_PASS_D}}


def verdict(p: dict) -> str:
    """حكم واحد من أربعة، بالمقارنة مع معايير ثابتة معلنة."""
    if p["passes"] < 10:
        return "مشاركة قليلة"
    if p["decision_measured"] and p["dec_rate"] >= 0.30:
        return "بيختار غلط بشكل متكرر"
    if p["exec_rate"] >= 0.30:
        return "بيحاول صح وبيعمل غلط في التنفيذ"
    if p["dec_rate"] < 0.15 and p["exec_rate"] < 0.15:
        return "بيختار صح وبيعمل صح"
    return "مختلط"
