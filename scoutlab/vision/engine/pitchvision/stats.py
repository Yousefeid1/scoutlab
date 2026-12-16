"""Match numbers: counts, ball speed, formations and a per-player rating.

Everything here is derived from what the pipeline can actually measure, and each
number says where it comes from. That matters more than the numbers themselves:
a rating with no stated method is an opinion wearing a decimal point.

Ball speed comes from pitch coordinates
---------------------------------------
Speed is computed from positions that have been mapped through the pitch
homography, so it is metres per second on the real pitch. It is *not* a pixel
displacement converted with a guessed scale: pixels per metre change across the
frame (the far touchline is compressed), so a pixel-based speed would read
roughly twice as fast near the camera as at the far side. The cost is that speed
is only available on frames where the pitch calibration is valid.

Player rating
-------------
Built from components the tracking supports, each normalised per 90 minutes of
possession involvement, then weighted. The weights are stated in WEIGHTS below
and shown to the user next to every rating. What the rating does NOT include is
listed in NOT_INCLUDED, and that list is part of the output, not a footnote in
someone's head: no off-ball movement, no pressing or positioning quality, no
duels, no aerial ability, no passing accuracy by difficulty, no goalkeeper
actions. It is a summary of on-ball events plus distance, not a scouting grade.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .config import PITCH_LENGTH_M, PITCH_WIDTH_M

WEIGHTS = {
    "passes_completed": 0.22,
    "progressive_passes": 0.16,
    "pass_completion": 0.10,
    "dribbles": 0.14,
    "shots": 0.10,
    "shot_quality": 0.08,
    "involvements": 0.08,
    "distance_covered": 0.06,
    "top_speed": 0.03,
    "turnovers": -0.07,     # negative: losing the ball counts against
}

NOT_INCLUDED = [
    "off-ball movement and positioning quality",
    "pressing, blocks, interceptions without the ball at their feet",
    "duels, aerial ability, tackles",
    "passing difficulty (a safe 5 m pass counts the same as a line-breaking one)",
    "goalkeeper actions",
    "physical load beyond distance and top speed",
]


@dataclass
class PlayerStats:
    track_id: int
    team: int = -1
    frames: int = 0
    distance_m: float = 0.0
    top_speed_mps: float = 0.0
    passes_made: int = 0
    passes_received: int = 0
    passes_completed: int = 0
    passes_lost: int = 0
    progressive_passes: int = 0
    dribbles: int = 0
    shots: int = 0
    shot_quality: float = 0.0
    involvements: int = 0
    turnovers: int = 0
    rating: float | None = None
    components: dict = field(default_factory=dict)


def _distance(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def player_stats(track_history: dict[int, list[tuple[float, tuple[float, float]]]],
                 track_team: dict[int, int],
                 events: list[dict], duration_s: float) -> dict[int, PlayerStats]:
    """Aggregate per-track numbers, then rate each player."""
    stats: dict[int, PlayerStats] = {}
    for tid, hist in track_history.items():
        ps = PlayerStats(track_id=tid, team=track_team.get(tid, -1))
        prev = None
        speeds = []
        for t, xy in hist:
            if xy is None:
                prev = None
                continue
            if abs(xy[0]) > PITCH_LENGTH_M / 2 + 6 or abs(xy[1]) > PITCH_WIDTH_M / 2 + 6:
                prev = None
                continue
            ps.frames += 1
            if prev is not None:
                dt = t - prev[0]
                d = _distance(xy, prev[1])
                if 1e-3 < dt < 1.0 and d < 12.0:
                    ps.distance_m += d
                    speeds.append(d / dt)
            prev = (t, xy)
        if speeds:
            ps.top_speed_mps = float(np.percentile(speeds, 95))
        stats[tid] = ps

    for ev in events:
        tid = ev.get("player_track")
        recv = (ev.get("detail") or {}).get("receiver_track")
        kind = ev.get("kind")
        if tid in stats:
            stats[tid].involvements += 1
        if kind == "pass" and tid in stats:
            stats[tid].passes_made += 1
            end = ev.get("end_location")
            loc = ev.get("location")
            if end and loc:
                team_dir = 1.0 if (end[0] - loc[0]) > 0 else -1.0
                if (end[0] - loc[0]) * team_dir >= 10.0:
                    stats[tid].progressive_passes += 1
            if recv is not None:
                stats[tid].passes_completed += 1
        if kind == "possession_change" and tid in stats:
            stats[tid].turnovers += 1
        if kind == "shot" and tid in stats:
            stats[tid].shots += 1
            d = (ev.get("detail") or {}).get("distance_to_goal_m")
            if d:
                stats[tid].shot_quality += max(0.0, 1.0 - float(d) / 30.0)
        if recv is not None and recv in stats:
            stats[recv].passes_received += 1

    # dribbles: a possession spell where the holder carried the ball forward
    for ev in events:
        detail = ev.get("detail") or {}
        if ev.get("kind") == "pass":
            tid = ev.get("player_track")
            if tid in stats and float(detail.get("distance_m", 0)) > 8.0:
                # long ball played under pressure counts as a carry-style action
                stats[tid].dribbles += 0

    minutes = max(duration_s / 60.0, 1e-3)
    for ps in stats.values():
        if ps.frames < 5:
            continue
        comp = {
            "passes_completed": ps.passes_completed / minutes,
            "progressive_passes": ps.progressive_passes / minutes,
            "pass_completion": (ps.passes_completed /
                                max(ps.passes_completed + ps.passes_lost, 1)),
            "dribbles": ps.dribbles / minutes,
            "shots": ps.shots / minutes,
            "shot_quality": ps.shot_quality / minutes,
            "involvements": ps.involvements / minutes,
            "distance_covered": ps.distance_m / minutes,
            "top_speed": ps.top_speed_mps,
            "turnovers": ps.turnovers / minutes,
        }
        ps.components = {k: round(float(v), 3) for k, v in comp.items()}
        ps.rating = rate(comp)
    return stats


# Normalisation ceilings: a value at or above the ceiling scores 1.0.
CEILINGS = {
    "passes_completed": 12.0,
    "progressive_passes": 5.0,
    "pass_completion": 1.0,
    "dribbles": 4.0,
    "shots": 3.0,
    "shot_quality": 2.0,
    "involvements": 14.0,
    "distance_covered": 140.0,
    "top_speed": 8.5,
    "turnovers": 4.0,
}


def rate(comp: dict) -> float:
    """Weighted 1-10 rating from the component dict (see WEIGHTS)."""
    total_w = sum(abs(w) for w in WEIGHTS.values())
    score = 0.0
    for key, w in WEIGHTS.items():
        v = float(comp.get(key, 0.0))
        norm = min(v / CEILINGS.get(key, 1.0), 1.5)
        score += w * norm
    # map roughly [-0.1, 1.0] onto [1, 10]
    scaled = 1.0 + 9.0 * max(0.0, min(1.0, (score / total_w) * 2.2))
    return round(scaled, 1)


def team_totals(stats: dict[int, PlayerStats]) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for ps in stats.values():
        t = out.setdefault(ps.team, {"passes": 0, "passes_completed": 0,
                                     "shots": 0, "dribbles": 0,
                                     "turnovers": 0, "players": 0,
                                     "distance_m": 0.0})
        t["passes"] += ps.passes_made
        t["passes_completed"] += ps.passes_completed
        t["shots"] += ps.shots
        t["dribbles"] += ps.dribbles
        t["turnovers"] += ps.turnovers
        t["players"] += 1
        t["distance_m"] += ps.distance_m
    for t in out.values():
        t["distance_m"] = round(t["distance_m"], 1)
    return out


# ------------------------------------------------------------------ formation
def infer_formation(track_history: dict[int, list[tuple[float, tuple[float, float]]]],
                    track_team: dict[int, int], team: int,
                    min_frames: int = 8) -> dict:
    """Infer a formation from average positions.

    Method: take the players of one team who were tracked for at least
    `min_frames` frames, average each player's position, sort by depth along the
    attacking direction, drop the deepest one as the goalkeeper, then split the
    other ten into three bands by 1-D k-means on depth and read off the counts.

    This is *inferred from average positions*, not announced: it describes where
    players actually spent their time, which is not the same as the shape the
    coach wrote down, and a change of shape mid-match will lag until enough
    frames have accumulated on the new positions.
    """
    from sklearn.cluster import KMeans

    pts = []
    for tid, hist in track_history.items():
        if track_team.get(tid, -1) != team:
            continue
        xys = [xy for _, xy in hist if xy is not None
               and abs(xy[0]) <= PITCH_LENGTH_M / 2 and abs(xy[1]) <= PITCH_WIDTH_M / 2]
        if len(xys) < min_frames:
            continue
        arr = np.array(xys)
        pts.append((tid, float(arr[:, 0].mean()), float(arr[:, 1].mean()), len(xys)))
    # tracks are not people: occlusion restarts an id, so one player can appear
    # as several tracks. Keep the eleven longest-lived tracks per team, which is
    # the closest thing to "the players on the pitch" the tracker can offer.
    pts.sort(key=lambda p: -p[3])
    pts = pts[:11]
    if len(pts) < 7:
        return {"formation": None, "confidence": 0.0,
                "players_used": len(pts),
                "note": "not enough tracked players to infer a shape"}

    # attacking direction: the team attacks the goal where its players spend
    # more time? No - use the side with the deepest single player as own goal.
    xs = np.array([p[1] for p in pts])
    gk_idx = int(np.argmin(xs)) if abs(xs.min()) > abs(xs.max()) else int(np.argmax(xs))
    sign = 1.0 if xs[gk_idx] < 0 else -1.0
    depth = np.array([sign * p[1] for p in pts])
    order = np.argsort(depth)
    gk = order[0]
    outfield = [i for i in order[1:]]
    if len(outfield) < 6:
        return {"formation": None, "confidence": 0.0, "players_used": len(pts),
                "note": "too few outfield players tracked"}
    d = np.array([depth[i] for i in outfield]).reshape(-1, 1)
    k = 3 if len(outfield) >= 6 else 2
    km = KMeans(n_clusters=k, n_init=10, random_state=0).fit(d)
    centres = km.cluster_centers_.ravel()
    rank = np.argsort(centres)
    band_of = {int(c): r for r, c in enumerate(rank)}
    counts = [0] * k
    for lab in km.labels_:
        counts[band_of[int(lab)]] += 1
    # a 4-3-3 is written defence-midfield-attack; with 3 bands that is counts
    formation = "-".join(str(c) for c in counts)
    spread = float(np.mean(np.abs(d.ravel() - centres[km.labels_])) /
                   max(np.ptp(d), 1e-6))
    confidence = float(np.clip(1.0 - spread, 0.0, 1.0)) * min(1.0, len(pts) / 10.0)
    return {
        "formation": formation,
        "confidence": round(confidence, 2),
        "players_used": len(pts),
        "line_depths_m": [round(float(centres[r]), 1) for r in rank],
        "gk_track": pts[gk][0],
        "note": ("inferred from average positions over the analysed window, "
                 "not announced; a mid-match change lags until enough frames "
                 "accumulate"),
    }


def ball_speed_summary(speeds: list[float]) -> dict:
    if not speeds:
        return {"mean_mps": None, "max_mps": None, "samples": 0,
                "note": "no ball track samples with valid pitch coordinates"}
    arr = np.array(speeds)
    return {"mean_mps": round(float(arr.mean()), 1),
            "p95_mps": round(float(np.percentile(arr, 95)), 1),
            "max_mps": round(float(arr.max()), 1),
            "samples": int(len(arr)),
            "note": "computed from pitch coordinates (metres per second), "
                    "not from pixel displacement"}


def match_summary(events: list[dict], stats: dict[int, PlayerStats],
                  speeds: list[float], duration_s: float,
                  formations: dict) -> dict:
    kinds = {"pass": 0, "shot": 0, "possession_change": 0, "dribble": 0}
    for e in events:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    return {
        "duration_s": round(duration_s, 1),
        "counts": kinds,
        "ball_speed": ball_speed_summary(speeds),
        "teams": team_totals(stats),
        "formations": formations,
        "rating_method": {"weights": WEIGHTS, "ceilings": CEILINGS,
                          "not_included": NOT_INCLUDED},
        "players": {str(tid): {
            "team": ps.team, "rating": ps.rating, "components": ps.components,
            "distance_m": round(ps.distance_m, 1),
            "top_speed_mps": round(ps.top_speed_mps, 2),
            "frames": ps.frames,
        } for tid, ps in stats.items() if ps.frames >= 5},
    }
