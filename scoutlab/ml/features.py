"""Feature construction for the learned models.

Everything here is shared by training and inference on purpose: the exact same
function that turns a StatsBomb event into a feature row is used when the app
scores a live match.  If the two paths drifted apart, every number the app shows
would be meaningless, so there is one implementation and one feature spec.

Nothing in here reads `statsbomb_xg`, `shot.end_location` or any outcome field of
the event being predicted.  Those are the label or the answer, and using them
would make the reported accuracy a lie.
"""
from __future__ import annotations

import math

GOAL_X, GOAL_Y = 120.0, 40.0
POST_L = (120.0, 36.0)
POST_R = (120.0, 44.0)

# ---------------------------------------------------------------- geometry


def dist(x, y, x2=GOAL_X, y2=GOAL_Y) -> float:
    return math.hypot(x2 - x, y2 - y)


def shot_angle(x: float, y: float) -> float:
    """Angle (degrees) subtended by the goal mouth from the shot location."""
    a = math.atan2(POST_L[1] - y, POST_L[0] - x)
    b = math.atan2(POST_R[1] - y, POST_R[0] - x)
    return abs(math.degrees(a - b))


def _bearing(x, y, px, py) -> float:
    return math.degrees(math.atan2(py - y, px - x))


def freeze_stats(ff, x: float, y: float, shooter_id=None) -> dict:
    """Features from the freeze frame (every visible player at the moment of the shot).

    Missing freeze frames are normal in the older competitions, so the caller gets
    an empty dict and the encoder writes NaN.  The models are built to accept that.
    """
    if not ff:
        return {}
    opp = [p for p in ff if not p.get("teammate") and p.get("player", {}).get("id") != shooter_id]
    mates = [p for p in ff if p.get("teammate") and p.get("player", {}).get("id") != shooter_id]
    if not opp:
        return {}
    lo, hi = _bearing(x, y, *POST_L), _bearing(x, y, *POST_R)
    if lo > hi:
        lo, hi = hi, lo
    d_shot = dist(x, y)
    gk = next((p for p in opp if p.get("position", {}).get("name") == "Goalkeeper"), None)
    in_cone = near = in_box = 0
    nearest = 1e9
    for p in opp:
        px, py = p["location"][:2]
        b = _bearing(x, y, px, py)
        d = dist(x, y, px, py)
        nearest = min(nearest, d)
        if lo <= b <= hi and d < d_shot:
            in_cone += 1
        if d <= 5.0:
            near += 1
        if px >= 102 and 18 <= py <= 62:
            in_box += 1
    out = {
        "ff_def_count": float(len(opp)),
        "ff_def_cone": float(in_cone),
        "ff_def_near5": float(near),
        "ff_def_in_box": float(in_box),
        "ff_nearest_def": nearest if nearest < 1e9 else None,
        "ff_team_in_box": float(sum(1 for p in mates if p["location"][0] >= 102 and 18 <= p["location"][1] <= 62)),
        "ff_ok": 1.0,
    }
    if gk:
        gx, gy = gk["location"][:2]
        out["ff_gk_off_line"] = 120.0 - gx
        out["ff_gk_dist"] = dist(x, y, gx, gy)
        out["ff_gk_angle"] = abs(_bearing(x, y, gx, gy) - _bearing(x, y, GOAL_X, GOAL_Y))
    return out


# ---------------------------------------------------------------- vocabularies
# Fixed lists, not data-derived, so an unseen value can never shift the encoding
# between two runs of the pipeline.

BODY_PARTS = ["Right Foot", "Left Foot", "Head", "Other", "No Touch"]
TECHNIQUES = ["Normal", "Volley", "Half Volley", "Lob", "Backheel", "Diving Header",
              "Overhead Kick", "Inswinging", "Outswinging", "Straight", "Through Ball"]
SHOT_TYPES = ["Open Play", "Free Kick", "Corner", "Penalty", "Kick Off"]
PLAY_PATTERNS = ["Regular Play", "From Corner", "From Free Kick", "From Throw In",
                 "From Counter", "From Keeper", "From Goal Kick", "Other"]
ASSIST_TYPES = ["none", "pass", "cross", "through_ball", "corner", "free_kick", "throw_in",
                "rebound", "other"]
PASS_HEIGHTS = ["Ground Pass", "Low Pass", "High Pass"]
PASS_TYPES = ["none", "Corner", "Free Kick", "Throw-in", "Goal Kick", "Interception",
              "Recovery", "Kick Off", "No Touch", "Other"]
ACTION_TYPES = ["Pass", "Carry", "Dribble", "Ball Receipt*", "Clearance", "Interception",
                "Block", "Duel", "Miscontrol", "Dispossessed", "Other"]
POSITION_GROUPS = ["GK", "CB", "FB", "DM", "CM", "AM", "W", "ST"]

# ---------------------------------------------------------------- feature specs
# (name, kind) where kind is "num" or ("cat", vocabulary)

SHOT_SPEC = [
    ("x", "num"), ("y", "num"), ("dist", "num"), ("angle", "num"), ("centrality", "num"),
    ("first_time", "num"), ("under_pressure", "num"), ("open_goal", "num"),
    ("deflected", "num"), ("poss_time", "num"), ("poss_passes", "num"),
    ("ff_def_count", "num"), ("ff_def_cone", "num"), ("ff_def_near5", "num"),
    ("ff_def_in_box", "num"), ("ff_nearest_def", "num"), ("ff_team_in_box", "num"),
    ("ff_gk_off_line", "num"), ("ff_gk_dist", "num"), ("ff_gk_angle", "num"),
    ("body_part", ("cat", BODY_PARTS)), ("technique", ("cat", TECHNIQUES)),
    ("shot_type", ("cat", SHOT_TYPES)), ("play_pattern", ("cat", PLAY_PATTERNS)),
    ("assist_type", ("cat", ASSIST_TYPES)),
]

PASS_SPEC = [
    ("x", "num"), ("y", "num"), ("end_x", "num"), ("end_y", "num"),
    ("length", "num"), ("angle_deg", "num"), ("dx", "num"), ("dy", "num"),
    ("start_dist_goal", "num"), ("end_dist_goal", "num"), ("progressive", "num"),
    ("into_box", "num"), ("under_pressure", "num"), ("is_cross", "num"),
    ("poss_time", "num"), ("poss_passes", "num"), ("ff_nearest_def", "num"),
    ("ff_def_near5", "num"),
    ("height", ("cat", PASS_HEIGHTS)), ("body_part", ("cat", BODY_PARTS)),
    ("pass_type", ("cat", PASS_TYPES)), ("technique", ("cat", TECHNIQUES)),
    ("play_pattern", ("cat", PLAY_PATTERNS)),
]

ACTION_SPEC = [
    ("x", "num"), ("y", "num"), ("dist", "num"), ("end_x", "num"), ("end_y", "num"),
    ("dx", "num"), ("dy", "num"), ("length", "num"), ("minute", "num"),
    ("under_pressure", "num"), ("poss_time", "num"), ("is_pass", "num"),
    ("is_carry", "num"), ("is_dribble", "num"), ("ff_nearest_def", "num"),
    ("ff_def_near5", "num"),
    ("action_type", ("cat", ACTION_TYPES)), ("play_pattern", ("cat", PLAY_PATTERNS)),
]

PROFILE_SPEC = [
    ("passes_p90", "num"), ("pass_ok_p90", "num"), ("prog_pass_p90", "num"),
    ("carries_p90", "num"), ("prog_carry_p90", "num"), ("shots_p90", "num"),
    ("goals_p90", "num"), ("pressures_p90", "num"), ("tackles_p90", "num"),
    ("interceptions_p90", "num"), ("clearances_p90", "num"), ("dribbles_p90", "num"),
    ("crosses_p90", "num"), ("touches_p90", "num"), ("final_third_share", "num"),
    ("box_share", "num"), ("def_third_share", "num"), ("avg_x", "num"), ("avg_y", "num"),
]

SPECS = {"shot": SHOT_SPEC, "pass": PASS_SPEC, "action": ACTION_SPEC, "profile": PROFILE_SPEC}


# ---------------------------------------------------------------- row builders


def _t(e) -> float:
    return e["minute"] * 60.0 + e.get("second", 0)


def _poss_ctx(e, ctx) -> tuple[float, int]:
    """Seconds since the possession started, and how many passes it already had."""
    if not ctx:
        return (None, None)
    return (ctx.get("poss_time"), ctx.get("poss_passes"))


def shot_row(e: dict, ctx: dict | None = None) -> dict:
    s = e["shot"]
    x, y = e["location"][:2]
    pt, pp = _poss_ctx(e, ctx)
    row = {
        "x": x, "y": y, "dist": dist(x, y), "angle": shot_angle(x, y),
        "centrality": abs(y - GOAL_Y),
        "first_time": 1.0 if s.get("first_time") else 0.0,
        "under_pressure": 1.0 if e.get("under_pressure") else 0.0,
        "open_goal": 1.0 if s.get("open_goal") else 0.0,
        "deflected": 1.0 if s.get("deflected") else 0.0,
        "poss_time": pt, "poss_passes": pp,
        "body_part": s.get("body_part", {}).get("name"),
        "technique": s.get("technique", {}).get("name"),
        "shot_type": s.get("type", {}).get("name"),
        "play_pattern": e.get("play_pattern", {}).get("name"),
        "assist_type": _assist_type(e, ctx),
    }
    row.update(freeze_stats(s.get("freeze_frame"), x, y, e.get("player", {}).get("id")))
    return row


def _assist_type(e: dict, ctx) -> str:
    kp = e["shot"].get("key_pass_id")
    if not kp:
        return "none"
    prev = (ctx or {}).get("key_pass")
    if not prev:
        return "pass"
    p = prev.get("pass", {})
    ptype = p.get("type", {}).get("name")
    if p.get("cross"):
        return "cross"
    if p.get("technique", {}).get("name") == "Through Ball":
        return "through_ball"
    return {"Corner": "corner", "Free Kick": "free_kick", "Throw-in": "throw_in"}.get(ptype, "pass")


def pass_row(e: dict, ctx: dict | None = None) -> dict:
    p = e["pass"]
    x, y = e["location"][:2]
    ex, ey = p["end_location"][:2]
    pt, pp = _poss_ctx(e, ctx)
    ptype = p.get("type", {}).get("name")
    row = {
        "x": x, "y": y, "end_x": ex, "end_y": ey,
        "length": p.get("length", dist(x, y, ex, ey)),
        "angle_deg": p.get("angle"),
        "dx": ex - x, "dy": ey - y,
        "start_dist_goal": dist(x, y), "end_dist_goal": dist(ex, ey),
        "progressive": 1.0 if (dist(x, y) - dist(ex, ey) >= 10 and x >= 40) else 0.0,
        "into_box": 1.0 if (not (x >= 102 and 18 <= y <= 62) and ex >= 102 and 18 <= ey <= 62) else 0.0,
        "under_pressure": 1.0 if e.get("under_pressure") else 0.0,
        "is_cross": 1.0 if p.get("cross") else 0.0,
        "poss_time": pt, "poss_passes": pp,
        "height": p.get("height", {}).get("name"),
        "body_part": p.get("body_part", {}).get("name"),
        "pass_type": ptype if ptype in PASS_TYPES else ("Other" if ptype else "none"),
        "technique": p.get("technique", {}).get("name"),
        "play_pattern": e.get("play_pattern", {}).get("name"),
    }
    ff = freeze_stats(p.get("freeze_frame"), x, y, e.get("player", {}).get("id"))
    row["ff_nearest_def"] = ff.get("ff_nearest_def")
    row["ff_def_near5"] = ff.get("ff_def_near5")
    return row


def action_row(e: dict, ctx: dict | None = None) -> dict:
    t = e["type"]["name"]
    x, y = e["location"][:2] if e.get("location") else (None, None)
    ex = ey = None
    if t == "Pass":
        ex, ey = e["pass"]["end_location"][:2]
    elif t == "Carry":
        ex, ey = e["carry"]["end_location"][:2]
    pt, _ = _poss_ctx(e, ctx)
    row = {
        "x": x, "y": y, "dist": dist(x, y) if x is not None else None,
        "end_x": ex, "end_y": ey,
        "dx": (ex - x) if (ex is not None and x is not None) else None,
        "dy": (ey - y) if (ey is not None and y is not None) else None,
        "length": math.hypot(ex - x, ey - y) if (ex is not None and x is not None) else None,
        "minute": float(e["minute"]),
        "under_pressure": 1.0 if e.get("under_pressure") else 0.0,
        "poss_time": pt,
        "is_pass": 1.0 if t == "Pass" else 0.0,
        "is_carry": 1.0 if t == "Carry" else 0.0,
        "is_dribble": 1.0 if t == "Dribble" else 0.0,
        "action_type": t if t in ACTION_TYPES else "Other",
        "play_pattern": e.get("play_pattern", {}).get("name"),
    }
    return row


POSITION_MAP = {
    "Goalkeeper": "GK",
    "Right Center Back": "CB", "Left Center Back": "CB", "Center Back": "CB",
    "Right Back": "FB", "Left Back": "FB",
    "Right Wing Back": "FB", "Left Wing Back": "FB",
    "Right Defensive Midfield": "DM", "Left Defensive Midfield": "DM",
    "Center Defensive Midfield": "DM",
    "Right Center Midfield": "CM", "Left Center Midfield": "CM", "Center Midfield": "CM",
    "Right Attacking Midfield": "AM", "Left Attacking Midfield": "AM",
    "Center Attacking Midfield": "AM",
    "Right Wing": "W", "Left Wing": "W",
    "Right Center Forward": "ST", "Left Center Forward": "ST", "Center Forward": "ST",
    "Striker": "ST", "Secondary Striker": "ST",
}


def starting_positions(events: list[dict]) -> dict:
    """player_id -> position group, from the Starting XI events."""
    out = {}
    for e in events:
        if e["type"]["name"] != "Starting XI":
            continue
        for p in e.get("tactics", {}).get("lineup", []):
            nm = p.get("position", {}).get("name")
            out[p["player"]["id"]] = POSITION_MAP.get(nm, "CM")
    return out


def profile_rows(events: list[dict], match_minutes: float) -> list[dict]:
    """Per-player, per-match event profile -> the input of the role classifier."""
    pos = starting_positions(events)
    acc: dict[int, dict] = {}
    for e in events:
        pl = e.get("player")
        if not pl:
            continue
        pid = pl["id"]
        if pid not in pos:
            continue
        a = acc.setdefault(pid, {"name": pl["name"], "x": [], "y": [], "passes": 0, "pass_ok": 0,
                                 "prog_pass": 0, "carries": 0, "prog_carry": 0, "shots": 0,
                                 "goals": 0, "pressures": 0, "tackles": 0, "interceptions": 0,
                                 "clearances": 0, "dribbles": 0, "crosses": 0, "touches": 0,
                                 "final": 0, "box": 0, "defth": 0})
        t = e["type"]["name"]
        loc = e.get("location")
        if loc:
            a["touches"] += 1
            a["x"].append(loc[0]); a["y"].append(loc[1])
            if loc[0] >= 80:
                a["final"] += 1
            if loc[0] >= 102 and 18 <= loc[1] <= 62:
                a["box"] += 1
            if loc[0] < 40:
                a["defth"] += 1
        if t == "Pass":
            p = e["pass"]
            a["passes"] += 1
            a["pass_ok"] += "outcome" not in p
            ex, ey = p["end_location"][:2]
            if loc and "outcome" not in p and dist(*loc) - dist(ex, ey) >= 10 and loc[0] >= 40:
                a["prog_pass"] += 1
            if p.get("cross"):
                a["crosses"] += 1
        elif t == "Carry":
            a["carries"] += 1
            ex, ey = e["carry"]["end_location"][:2]
            if loc and dist(*loc) - dist(ex, ey) >= 10:
                a["prog_carry"] += 1
        elif t == "Shot":
            a["shots"] += 1
            a["goals"] += e["shot"]["outcome"]["name"] == "Goal"
        elif t == "Pressure":
            a["pressures"] += 1
        elif t == "Duel":
            a["tackles"] += e["duel"]["type"]["name"] == "Tackle"
        elif t == "Interception":
            a["interceptions"] += 1
        elif t == "Clearance":
            a["clearances"] += 1
        elif t == "Dribble":
            a["dribbles"] += 1
    rows = []
    per90 = 90.0 / max(match_minutes, 1.0)
    for pid, a in acc.items():
        n_touch = max(a["touches"], 1)
        rows.append({
            "player_id": pid, "player": a["name"], "position": pos[pid],
            "touches": a["touches"],
            "passes_p90": a["passes"] * per90, "pass_ok_p90": a["pass_ok"] * per90,
            "prog_pass_p90": a["prog_pass"] * per90, "carries_p90": a["carries"] * per90,
            "prog_carry_p90": a["prog_carry"] * per90, "shots_p90": a["shots"] * per90,
            "goals_p90": a["goals"] * per90, "pressures_p90": a["pressures"] * per90,
            "tackles_p90": a["tackles"] * per90, "interceptions_p90": a["interceptions"] * per90,
            "clearances_p90": a["clearances"] * per90, "dribbles_p90": a["dribbles"] * per90,
            "crosses_p90": a["crosses"] * per90, "touches_p90": a["touches"] * per90,
            "final_third_share": a["final"] / n_touch, "box_share": a["box"] / n_touch,
            "def_third_share": a["defth"] / n_touch,
            "avg_x": sum(a["x"]) / n_touch if a["x"] else None,
            "avg_y": sum(a["y"]) / n_touch if a["y"] else None,
        })
    return rows


# ---------------------------------------------------------------- encoding


def encode(rows: list[dict], spec) -> "list[list[float]]":
    """Rows -> dense float matrix.  Categoricals become small integer codes (0 = missing);
    the gradient-boosted models treat those columns as categorical, which keeps the
    matrix compact enough to score a whole match in milliseconds on a free dyno."""
    out = []
    for r in rows:
        vec = []
        for name, kind in spec:
            v = r.get(name)
            if kind == "num":
                vec.append(float("nan") if v is None else float(v))
            else:
                vocab = kind[1]
                try:
                    vec.append(float(vocab.index(v) + 1))
                except (ValueError, AttributeError):
                    vec.append(0.0)
        out.append(vec)
    return out


def feature_names(spec) -> list[str]:
    return [name for name, _ in spec]


def cat_indices(spec) -> list[int]:
    return [i for i, (_, kind) in enumerate(spec) if kind != "num"]
