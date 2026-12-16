"""محرك التحليل: يحسب عدادات خام لكل (مباراة، فريق) من أحداث StatsBomb.

الملعب 120x80 (ياردة). كل حدث بإحداثيات الفريق اللي عمله وهو بيهاجم ناحية x=120.
y قليل = يسار المهاجم. التعريفات كلها موجودة في DEFINITIONS تحت.
العدّادات الخام بتتجمع على أكتر من مباراة، وبعدين derive() بتحسب النسب.
"""
from __future__ import annotations

import math
from collections import defaultdict

GOAL = (120.0, 40.0)
LONG_PASS = 35.0          # ياردة
LOSS_WINDOW = 15          # ثانية بعد خسارة الكرة لحساب التسديدة المستقبَلة
REGAIN_WINDOW = 5         # ثانية بعد الضغط لاعتباره استرجاع

CH5 = ["الجناح الأيسر", "half-space الأيسر", "العمق", "half-space الأيمن", "الجناح الأيمن"]
CH3 = ["يسار", "وسط", "يمين"]

SET_PIECE_GROUPS = ("corner", "fk")


def ch5(y: float) -> int:
    return min(4, max(0, int(y // 16)))


def ch3(y: float) -> int:
    return 0 if y < 30 else (1 if y <= 50 else 2)


def in_box(x: float, y: float) -> bool:
    return x >= 102 and 18 <= y <= 62


def dgoal(x: float, y: float) -> float:
    return math.hypot(GOAL[0] - x, GOAL[1] - y)


def tsec(e: dict) -> int:
    return e["minute"] * 60 + e["second"]


def shot_group(e: dict) -> str:
    s = e["shot"]
    if s["type"]["name"] == "Penalty":
        return "pen"
    pp = e["play_pattern"]["name"]
    if s["type"]["name"] == "Free Kick" or pp == "From Free Kick":
        return "fk"
    return {"Regular Play": "open", "From Counter": "counter", "From Corner": "corner",
            "From Throw In": "throwin"}.get(pp, "other")


def corner_zone(ex: float, ey: float, side: str) -> str:
    """منطقة استهداف ركنية. near/far بالنسبة لجهة تنفيذ الركنية."""
    if ex < 102:
        return "خارج المنطقة"
    if ey < 18 or ey > 62:
        return "عرض واسع"
    near_y = (ey < 40) if side == "L" else (ey >= 40)
    if ex >= 114 and 30 <= ey <= 50:
        return "six-yard أمامي" if near_y else "six-yard خلفي"
    if 30 <= ey <= 50:
        return "نقطة الجزاء"
    return "القائم القريب" if near_y else "القائم البعيد"


def analyse_match(events: list[dict], team: str, opp: str | None = None) -> dict:
    """يرجّع {'counters', 'details', 'players', 'opp'} للفريق في المباراة (أو جزء منها)."""
    ev = sorted((e for e in events if e["period"] <= 4), key=lambda e: e["index"])
    teams = [e["team"]["name"] for e in ev if e["type"]["name"] == "Starting XI"]
    if opp is None:
        opp = next(t for t in teams if t != team)
    C: dict[str, float] = defaultdict(float)
    D: dict[str, list] = defaultdict(list)
    P: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_id = {e["id"]: e for e in ev}
    opp_shots = [(tsec(e), e["period"], e["shot"]["statsbomb_xg"]) for e in ev
                 if e["type"]["name"] == "Shot" and e["team"]["name"] == opp]
    end_t = max((tsec(e) for e in ev), default=0)
    C["minutes"] = end_t / 60.0
    corner_by_poss: dict[int, dict] = {}

    for i, e in enumerate(ev):
        t = e["type"]["name"]
        mine = e["team"]["name"] == team
        loc = e.get("location")
        pl = e.get("player", {}).get("name")
        pos = e.get("position", {}).get("name", "")
        if not mine:
            continue
        x, y = (loc if loc else (None, None))

        if t == "Pass":
            p = e["pass"]
            ex, ey = p["end_location"]
            ok = "outcome" not in p
            ln = p["length"]
            ptype = p.get("type", {}).get("name", "")
            tech = p.get("technique", {}).get("name", "")
            C["passes"] += 1
            C["passes_ok"] += ok
            P[pl]["passes"] += 1
            P[pl]["passes_ok"] += ok
            if x <= 72:
                C["passes_own60"] += 1
            if ln >= LONG_PASS:
                C["long_passes"] += 1
            if pos == "Goalkeeper":
                C["gk_dist"] += 1
                C["gk_long"] += ln >= LONG_PASS
            if p.get("cross"):
                C["crosses"] += 1
                C["crosses_ok"] += ok
            if tech == "Through Ball":
                C["through"] += 1
                C["through_ok"] += ok
            if ok and dgoal(x, y) - dgoal(ex, ey) >= 10 and x >= 40:
                C["prog_pass"] += 1
                P[pl]["prog_pass"] += 1
            if ok and x < 40 <= ex:
                C["bu_exit_pass"] += 1
                P[pl]["bu_exit"] += 1
            if x < 80 <= ex:
                if ok:
                    C[f"ft_pass_{ch5(ey)}"] += 1
                else:
                    C["ft_pass_fail"] += 1
            if not in_box(x, y) and in_box(ex, ey):
                if ok:
                    C[f"box_pass_{ch3(ey)}"] += 1
                else:
                    C["box_pass_fail"] += 1
            if p.get("shot_assist") or p.get("goal_assist"):
                C["key_passes"] += 1
            if ptype == "Corner":
                side = "L" if y < 40 else "R"
                rec = p.get("recipient", {}).get("name")
                c = {"side": side, "end": (ex, ey), "tech": tech or "-", "taker": pl,
                     "short": ln < 14, "recipient": rec, "zone": corner_zone(ex, ey, side),
                     "possession": e["possession"], "shot_xg": 0.0, "shot": False}
                corner_by_poss[e["possession"]] = c
                D["corners"].append(c)
                C["corners"] += 1
                C["corners_short"] += ln < 14
                P[pl]["corner_taken"] += 1
            if ptype == "Free Kick":
                C["fk_pass"] += 1
                C["fk_cross"] += bool(p.get("cross"))
                P[pl]["fk_taken"] += 1
            if not ok and p.get("outcome", {}).get("name") != "Injury Clearance":
                _loss(C, D, P, e, x, y, pl, opp_shots)
            if ptype == "Goal Kick":
                C["goal_kicks"] += 1
                C["goal_kicks_long"] += ln >= LONG_PASS

        elif t == "Carry":
            ex, ey = e["carry"]["end_location"]
            if dgoal(x, y) - dgoal(ex, ey) >= 10 and x >= 40:
                C["prog_carry"] += 1
                P[pl]["prog_carry"] += 1
            if x < 80 <= ex:
                C[f"ft_carry_{ch5(ey)}"] += 1
                P[pl]["carries_ft"] += 1
            if not in_box(x, y) and in_box(ex, ey):
                C[f"box_carry_{ch3(ey)}"] += 1

        elif t in ("Dispossessed", "Miscontrol"):
            _loss(C, D, P, e, x, y, pl, opp_shots)
        elif t == "Dribble":
            ok = e["dribble"]["outcome"]["name"] != "Incomplete"
            C["dribbles"] += 1
            C["dribbles_ok"] += ok
            P[pl]["dribbles"] += 1
            P[pl]["dribbles_ok"] += ok
            if not ok:
                _loss(C, D, P, e, x, y, pl, opp_shots)

        elif t == "Pressure":
            C["press"] += 1
            C["press_x"] += x
            C["press_final"] += x >= 80
            C["press_mid"] += 40 <= x < 80
            C["press_own"] += x < 40
            C["counterpress"] += bool(e.get("counterpress"))
            D["press_locs"].append((x, y))
            P[pl]["press"] += 1
            T0 = tsec(e)
            for e2 in ev[i + 1:i + 40]:
                if e2["period"] != e["period"] or tsec(e2) - T0 > REGAIN_WINDOW:
                    break
                if e2["possession_team"]["name"] == team:
                    C["press_regain"] += 1
                    P[pl]["press_regain"] += 1
                    break
            trig = "other"
            for e0 in reversed(ev[max(0, i - 8):i]):
                if tsec(e) - tsec(e0) > 6:
                    break
                if e0["team"]["name"] != opp:
                    continue
                t0 = e0["type"]["name"]
                if t0 == "Pass":
                    pp = e0["pass"]
                    typ = pp.get("type", {}).get("name", "")
                    if typ == "Goal Kick" or e0.get("position", {}).get("name") == "Goalkeeper":
                        trig = "gk"
                    elif typ == "Throw-in":
                        trig = "throw"
                    else:
                        a = abs(pp["angle"])
                        trig = "back" if a > 2.36 else ("lateral" if a > 0.79 else "forward")
                    break
                if t0 == "Carry":
                    trig = "carry"
                    break
            C[f"trig_{trig}"] += 1

        elif t == "Shot":
            s = e["shot"]
            g = shot_group(e)
            xg = s["statsbomb_xg"]
            goal = s["outcome"]["name"] == "Goal"
            C["shots"] += 1
            C["xg"] += xg
            C["goals"] += goal
            C["on_target"] += s["outcome"]["name"] in ("Goal", "Saved", "Saved to Post")
            C[f"sh_{g}"] += 1
            C[f"xg_{g}"] += xg
            C[f"goals_{g}"] += goal
            C["shots_box"] += in_box(x, y)
            D["shots"].append({"x": x, "y": y, "xg": xg, "goal": goal, "player": pl, "group": g,
                               "minute": e["minute"], "outcome": s["outcome"]["name"]})
            P[pl]["shots"] += 1
            P[pl]["xg"] += xg if g != "pen" else 0
            P[pl]["goals"] += goal
            kp = by_id.get(s.get("key_pass_id"))
            if kp is not None:
                P[kp["player"]["name"]]["xa"] += xg
                P[kp["player"]["name"]]["key_passes"] += 1
            if e["possession"] in corner_by_poss and e["play_pattern"]["name"] == "From Corner":
                c = corner_by_poss[e["possession"]]
                c["shot"], c["shot_xg"] = True, c["shot_xg"] + xg
                c["shooter"] = pl

        elif t == "Foul Committed":
            C["fouls"] += 1
            C["fouls_own_third"] += x < 40
            C["def_act"] += 1
            C["def_act_high"] += x >= 48
        elif t == "Duel" and e["duel"]["type"]["name"] == "Tackle":
            C["def_act"] += 1
            C["def_act_high"] += x >= 48
            if e["duel"].get("outcome", {}).get("name", "") in ("Won", "Success In Play", "Success Out"):
                P[pl]["tackles_won"] += 1
        elif t == "Interception":
            C["def_act"] += 1
            C["def_act_high"] += x >= 48
            P[pl]["interceptions"] += 1
        elif t == "Ball Recovery" and not e.get("ball_recovery", {}).get("recovery_failure"):
            P[pl]["recoveries"] += 1

    # بناء اللعب: استحواذات الفريق اللي بتبدأ في ثلثه الدفاعي
    poss: dict[int, list] = defaultdict(list)
    for e in ev:
        if e["team"]["name"] == team and e.get("location"):
            poss[e["possession"]].append(e)
    for pid, es in poss.items():
        if es[0]["possession_team"]["name"] != team:
            continue
        if es[0]["location"][0] < 40:
            C["bu_poss"] += 1
            C["bu_final"] += max(q["location"][0] for q in es) >= 80
            C["bu_shot"] += any(q["type"]["name"] == "Shot" for q in es)
    for c in D["corners"]:
        C["corner_shots"] += c["shot"]
        C["corner_xg"] += c["shot_xg"]

    _minutes(ev, team, C, P)
    return {"counters": dict(C), "details": dict(D), "players": {k: dict(v) for k, v in P.items()},
            "opp": opp, "formation": formation_timeline(ev, team, C["minutes"])}


def fmt_formation(f) -> str:
    return "-".join(str(f))


def formation_timeline(ev: list[dict], team: str, end_min: float) -> list[dict]:
    """التشكيل المسجّل في الداتا (Starting XI + Tactical Shift). مفيش استنتاج: لو مفيش أحداث، القايمة فاضية."""
    out = []
    for e in ev:
        if e["team"]["name"] != team or e["type"]["name"] not in ("Starting XI", "Tactical Shift"):
            continue
        tac = e.get("tactics") or {}
        if not tac.get("formation"):
            continue
        out.append({"min": round(tsec(e) / 60.0, 1), "formation": fmt_formation(tac["formation"]),
                    "source": e["type"]["name"], "period": e["period"]})
    out.sort(key=lambda r: r["min"])
    for i, r in enumerate(out):
        nxt = out[i + 1]["min"] if i + 1 < len(out) else end_min
        r["minutes"] = round(max(0.0, nxt - r["min"]), 1)
    return out


def _loss(C, D, P, e, x, y, pl, opp_shots):
    C["loss"] += 1
    if x < 60:
        C["loss_own_half"] += 1
        P[pl]["loss_own_half"] += 1
    if x < 40:
        C["loss_own_third"] += 1
    danger = None
    if x < 60:
        t0 = tsec(e)
        danger = [xg for (ts, per, xg) in opp_shots if per == e["period"] and 0 < ts - t0 <= LOSS_WINDOW]
        if danger:
            C["loss_own_half_shot"] += len(danger)
            C["loss_own_half_xg"] += sum(danger)
            C["loss_own_half_dangerous"] += 1
    D["losses"].append({"x": x, "y": y, "player": pl, "danger": bool(danger), "own_half": x < 60,
                        "minute": e["minute"]})


def _minutes(ev, team, C, P):
    end = C["minutes"]
    on: dict[str, float] = {}
    off: dict[str, float] = {}
    for e in ev:
        t = e["type"]["name"]
        if e["team"]["name"] != team:
            continue
        if t == "Starting XI":
            for pl in e["tactics"]["lineup"]:
                on[pl["player"]["name"]] = 0.0
        elif t == "Substitution":
            m = tsec(e) / 60.0
            off[e["player"]["name"]] = m
            on[e["substitution"]["replacement"]["name"]] = m
        else:
            for k in ("foul_committed", "bad_behaviour"):
                card = e.get(k, {}).get("card", {}).get("name", "")
                if "Red" in card or card == "Second Yellow":
                    off[e["player"]["name"]] = tsec(e) / 60.0
    for name, a in on.items():
        P[name]["min"] += max(0.0, off.get(name, end) - a)


DEFINITIONS = {
    "ppda": "PPDA = تمريرات الخصم في 60% من ملعبه الأولى ÷ (tackles + interceptions + fouls) للفريق في الـ 60% الأخيرة من ملعب الخصم. أقل = ضغط أقوى.",
    "press_regain": "نسبة الـ pressures اللي الفريق رجّع بعدها الكرة خلال 5 ثواني.",
    "press_final_share": "نسبة الـ pressures اللي حصلت في الثلث الأخير من ملعب الخصم (x ≥ 80).",
    "gk_long_share": "نسبة تمريرات الحارس اللي طولها 35 ياردة أو أكتر.",
    "bu_final_rate": "من الاستحواذات اللي بدأت في ثلث الفريق الدفاعي (x < 40): كام % وصلت للثلث الأخير (x ≥ 80).",
    "loss_own_half_pm": "خسارة الكرة في نصف الفريق الدفاعي: تمريرة فاشلة أو dispossessed أو miscontrol أو dribble فاشل (x < 60).",
    "loss_own_half_shot_pm": "تسديدات اتسجلت على الفريق خلال 15 ثانية من خسارة في نصفه.",
    "xg_pm": "مجموع xG (موديل StatsBomb) للتسديدات في المباراة، من غير ركلات الجزاء.",
    "xga_pm": "xG اللي استقبله الفريق في المباراة.",
    "box_for_maxshare": "أكبر جهة (يسار/وسط/يمين) من دخول الفريق لمنطقة الجزاء، كنسبة. الدخول = تمريرة ناجحة أو carry بينهي داخل المنطقة وبدأ برّاها.",
    "box_against_maxshare": "نفس الحساب على دخول الخصوم لمنطقة الفريق.",
    "sp_xg_for_share": "حصة الكرات الثابتة (ركنيات + ضربات حرة) من xG الفريق من غير الجزاء.",
    "sp_xga_pm": "xG من الكرات الثابتة اللي استقبلها الفريق في المباراة.",
    "through_conceded_pm": "تمريرات through-ball ناجحة للخصم في المباراة.",
    "fouls_own_third_pm": "أخطاء ارتكبها الفريق في ثلثه الدفاعي (x < 40).",
    "counter_xga_pm": "xG من تسديدات 'From Counter' ضد الفريق.",
    "counter_xg_pm": "xG من تسديدات 'From Counter' للفريق.",
    "pass_share": "حصة الفريق من إجمالي التمريرات (بديل للاستحواذ).",
    "cross_pm": "عدد العرضيات في المباراة.",
    "top_prog_share": "نصيب أكتر لاعب من تقدم الكرة (تمريرات ناجحة + carries بتقرّب الكرة 10 ياردة أو أكتر من المرمى، وبدايتها بعد أول 40 ياردة).",
    "xg_per_shot": "متوسط xG للتسديدة.",
    "loss_own_third_pm": "خسارة الكرة في ثلث الفريق الدفاعي (x < 40).",
    "box_conceded_pm": "عدد دخول الخصوم لمنطقة الفريق في المباراة.",
}


def _sum(results, who):
    S: dict[str, float] = defaultdict(float)
    for r in results:
        for k, v in r[who]["counters"].items():
            S[k] += v
    return S


def derive(results: list[dict], n_eff: float | None = None) -> dict:
    """results: قايمة {'own': analyse_match(...), 'opp': analyse_match(...)} لنفس المباريات.
    بترجّع dict فيه القيم والنص الحسابي (calc) لكل مؤشر."""
    n = n_eff if n_eff else len(results)   # n_eff: للتحليل اللحظي (دقايق/90)
    S, O = _sum(results, "own"), _sum(results, "opp")
    d: dict = {"n": len(results)}
    calc: dict[str, str] = {}
    nd_ = d

    def ratio(key, a, b, scale=1.0, nd=1):
        d[key] = (a / b * scale) if b else 0.0
        if scale == 100 and a <= b and float(b).is_integer():
            nd_.setdefault("ratio_nd", {})[key] = (a, b)
        calc[key] = f"{a:.4g} ÷ {b:.4g}" + (f" × {scale:g}" if scale != 1 else "")

    def pm(key, a, nd=2, label=None):
        d[key] = a / n
        calc[key] = f"{a:.2f} ÷ {n:.2f} مباراة" if n_eff else f"{a:.2f} ÷ {n} مباريات"

    ratio("ppda", O["passes_own60"], S["def_act_high"])
    ratio("press_regain", S["press_regain"], S["press"], 100)
    ratio("press_final_share", S["press_final"], S["press"], 100)
    d["press_height"] = S["press_x"] / S["press"] if S["press"] else 0.0
    pm("press_pm", S["press"])
    ratio("counterpress_share", S["counterpress"], S["press"], 100)
    ratio("gk_long_share", S["gk_long"], S["gk_dist"], 100)
    ratio("pass_acc", S["passes_ok"], S["passes"], 100)
    ratio("pass_share", S["passes"], S["passes"] + O["passes"], 100)
    ratio("long_share", S["long_passes"], S["passes"], 100)
    ratio("bu_final_rate", S["bu_final"], S["bu_poss"], 100)
    ratio("bu_shot_rate", S["bu_shot"], S["bu_poss"], 100)
    pm("bu_poss_pm", S["bu_poss"])
    pm("loss_own_half_pm", S["loss_own_half"])
    pm("loss_own_third_pm", S["loss_own_third"])
    pm("loss_own_half_shot_pm", S["loss_own_half_shot"])
    pm("loss_own_half_xg_pm", S["loss_own_half_xg"])
    pm("xg_pm", S["xg"] - S["xg_pen"])
    pm("xga_pm", O["xg"] - O["xg_pen"])
    pm("shots_pm", S["shots"])
    pm("shots_against_pm", O["shots"])
    ratio("xg_per_shot", S["xg"] - S["xg_pen"], S["shots"] - S["sh_pen"])
    pm("goals_pm", S["goals"])
    pm("goals_against_pm", O["goals"])
    pm("counter_xg_pm", S["xg_counter"])
    pm("counter_xga_pm", O["xg_counter"])
    ratio("sp_xg_for_share", S["xg_corner"] + S["xg_fk"], S["xg"] - S["xg_pen"], 100)
    pm("sp_xg_for_pm", S["xg_corner"] + S["xg_fk"])
    pm("sp_xga_pm", O["xg_corner"] + O["xg_fk"])
    pm("through_conceded_pm", O["through_ok"])
    pm("through_pm", S["through_ok"])
    pm("fouls_own_third_pm", S["fouls_own_third"])
    pm("cross_pm", S["crosses"])
    pm("corners_pm", S["corners"])
    pm("corners_against_pm", O["corners"])
    for tag, X in (("for", S), ("against", O)):
        ft = [X[f"ft_pass_{c}"] + X[f"ft_carry_{c}"] for c in range(5)]
        bx = [X[f"box_pass_{c}"] + X[f"box_carry_{c}"] for c in range(3)]
        d[f"ft_{tag}"] = ft
        d[f"box_{tag}"] = bx
        d[f"ft_{tag}_pm"] = sum(ft) / n
        d[f"box_{tag}_pm"] = sum(bx) / n
        tot = sum(bx)
        mi = max(range(3), key=lambda i: bx[i]) if tot else 1
        d[f"box_{tag}_maxshare"] = bx[mi] / tot * 100 if tot else 0.0
        d[f"box_{tag}_maxch"] = mi
        calc[f"box_{tag}_maxshare"] = f"{bx[mi]:g} ÷ {tot:g} × 100"
        tot5 = sum(ft)
        m5 = max(range(5), key=lambda i: ft[i]) if tot5 else 2
        d[f"ft_{tag}_maxshare"] = ft[m5] / tot5 * 100 if tot5 else 0.0
        d[f"ft_{tag}_maxch"] = m5
        calc[f"ft_{tag}_maxshare"] = f"{ft[m5]:g} ÷ {tot5:g} × 100"
    d["box_conceded_pm"] = d["box_against_pm"]
    calc["box_conceded_pm"] = f"{sum(d['box_against']):g} ÷ {n:g} مباريات"
    trig_total = sum(S[f"trig_{k}"] for k in ("gk", "throw", "back", "lateral", "forward", "carry", "other"))
    d["triggers"] = {k: (S[f"trig_{k}"] / trig_total * 100 if trig_total else 0.0)
                     for k in ("gk", "throw", "back", "lateral", "forward", "carry", "other")}
    d["triggers_n"] = trig_total
    # لاعبين
    players: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in results:
        for name, v in r["own"]["players"].items():
            for k, val in v.items():
                players[name][k] += val
    prog = {nm: v.get("prog_pass", 0) + v.get("prog_carry", 0) for nm, v in players.items()}
    totp = sum(prog.values())
    if totp:
        top = max(prog, key=prog.get)
        d["top_prog_share"] = prog[top] / totp * 100
        d["top_prog_player"] = top
        calc["top_prog_share"] = f"{prog[top]:g} ÷ {totp:g} × 100"
    else:
        d["top_prog_share"], d["top_prog_player"] = 0.0, ""
    d["players"] = {k: dict(v) for k, v in players.items()}
    fm: dict[str, float] = defaultdict(float)
    for r in results:
        for seg in r["own"].get("formation", []):
            fm[seg["formation"]] += seg["minutes"]
    d["formation_minutes"] = dict(fm)
    d["formation_known"] = bool(fm)
    d["totals_for"], d["totals_against"] = dict(S), dict(O)
    d["calc"] = calc
    return d


def merge_details(results: list[dict], who: str = "own") -> dict:
    out: dict[str, list] = defaultdict(list)
    for r in results:
        for k, v in r[who]["details"].items():
            out[k].extend(v)
    return dict(out)
