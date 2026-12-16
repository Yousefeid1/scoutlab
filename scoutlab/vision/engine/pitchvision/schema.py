"""Output schema: our events as the event engine's StatsBomb-shaped contract.

The contract lives in docs/EVENT_SCHEMA.md (owned by the event-engine agent).
This module is the single place where our events become that shape - one mapping
function, so a change to the contract is one edit here and nothing else moves.

The engine requires, per event:
    type.name, team.name, period, minute, second,
    possession, possession_team.name, play_pattern.name, location
plus `confidence` (0-1) and `source` ("video" | "statsbomb").

Two things about StatsBomb coordinates that are easy to get wrong and that this
module handles explicitly:

1. `location` is expressed in the *acting team's* attacking frame: that team
   attacks towards x=120 and y=0 is that team's left touchline. So the same
   physical point has two different coordinates depending on who made the event.
   We infer each team's attacking direction from its own passes and flip
   accordingly. The inference is reported in the output (`vision.team_direction`)
   so it can be checked rather than trusted.

2. `minute` is cumulative: the second half starts at 45. We only ever analyse
   whole periods, and we carry `period` through.

What we deliberately do not emit: `player.name` and `position.name` (we have no
reliable identity - jersey OCR on 576p broadcast does not produce names), and
`shot.statsbomb_xg` (we have no calibrated xG model, and inventing one would put
a made-up number in the engine's metrics). Our own shot quality estimate travels
in the namespaced `vision` block instead.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .config import PITCH_LENGTH_M, PITCH_WIDTH_M, SB_LENGTH, SB_WIDTH

TYPE_NAMES = {
    "pass": "Pass",
    "shot": "Shot",
    "carry": "Carry",
    "dribble": "Carry",
    "possession_change": "Ball Recovery",
}


@dataclass
class EmitContext:
    """Everything the mapping needs that is not on the event itself."""

    period: int = 1
    period_start_minute: float = 0.0     # 0 for the first half, 45 for the second
    team_direction: dict[int, int] = field(default_factory=dict)  # team -> +1/-1
    team_names: dict[int, str] = field(default_factory=lambda: {0: "Team A", 1: "Team B"})
    possession_team: dict[float, int] = field(default_factory=dict)
    match_id: str = "clip"

    def direction(self, team: int) -> int:
        return self.team_direction.get(team, 1)


def _to_team_frame(loc_sb_ours: tuple[float, float], direction: int) -> list[float]:
    """Our 120x80 coordinates -> the acting team's StatsBomb frame.

    Our events already carry x in [0, 120] and y in [0, 80] with y=0 on the
    touchline that is far from the camera (config.m_to_sb). For a team that
    attacks towards +x, that is already the StatsBomb convention: x grows
    towards the goal being attacked and y=0 is that team's left touchline. For
    the other team both axes are mirrored.
    """
    x_sb, y_sb = float(loc_sb_ours[0]), float(loc_sb_ours[1])
    if direction >= 0:
        return [round(x_sb, 2), round(y_sb, 2)]
    return [round(SB_LENGTH - x_sb, 2), round(SB_WIDTH - y_sb, 2)]


def _clock(t: float, ctx: EmitContext) -> tuple[str, int, int]:
    t = max(0.0, float(t))
    total = ctx.period_start_minute * 60.0 + t
    minute = int(total // 60)
    second = int(total % 60)
    return f"00:{minute:02d}:{second:02d}.000", minute, second


def infer_team_directions(events: list[dict], track_mean_x: dict[int, float] | None = None,
                          track_team: dict[int, int] | None = None) -> dict[int, int]:
    """Which goal does each team attack?

    Primary evidence: the x-displacement of that team's own passes (a team
    progresses towards the goal it attacks). Fallback when there are too few
    passes: the mean x of that team's tracked players - a team sits mostly in
    its own half, so it attacks away from where it sits.
    """
    disp: dict[int, float] = {}
    for ev in events:
        if ev.get("kind") != "pass":
            continue
        loc, end = ev.get("location"), ev.get("end_location")
        if not loc or not end:
            continue
        disp[ev["team"]] = disp.get(ev["team"], 0.0) + (end[0] - loc[0])
    # The two teams attack opposite goals. Use the stronger signal to fix the
    # direction of one team, then mirror the other - deciding each independently
    # can (and did) produce "both teams attack the same way", which is not a
    # thing.
    signal: dict[int, float] = {}
    for team in (0, 1):
        if abs(disp.get(team, 0.0)) > 1e-6:
            signal[team] = disp[team]
        elif track_mean_x and track_team:
            xs = [x for tid, x in track_mean_x.items() if track_team.get(tid, -1) == team]
            if xs:
                signal[team] = -sum(xs) / len(xs)     # sits in own half -> attacks away
    if not signal:
        return {0: 1, 1: -1}
    lead = max(signal, key=lambda t: abs(signal[t]))
    out = {lead: 1 if signal[lead] > 0 else -1}
    for team in (0, 1):
        out.setdefault(team, -out[lead])
    return out


def to_engine_event(ev, index: int, ctx: EmitContext) -> dict:
    """One of our VisionEvents (or its dict form) -> the engine's contract."""
    d = ev.as_dict() if hasattr(ev, "as_dict") else dict(ev)
    kind = d["kind"]
    type_name = TYPE_NAMES.get(kind, kind.title())
    team = int(d["team"])
    direction = ctx.direction(team)
    loc = _to_team_frame(tuple(d["location"]), direction)
    end = (_to_team_frame(tuple(d["end_location"]), direction)
           if d.get("end_location") else None)
    timestamp, minute, second = _clock(d["t"], ctx)
    team_name = ctx.team_names.get(team, f"Team {team}")

    out: dict = {
        "id": f"video-{ctx.match_id}-{index:05d}",
        "index": index,
        "period": ctx.period,
        "timestamp": timestamp,
        "minute": minute,
        "second": second,
        "type": {"name": type_name},
        "possession": int(d.get("possession", 1)),
        "possession_team": {"name": team_name},
        "play_pattern": {"name": "Regular Play"},
        "team": {"name": team_name},
        "location": loc,
        "confidence": round(float(d["confidence"]), 3),
        "source": "video",
        # namespaced extension: everything the engine does not model, kept out
        # of the StatsBomb fields so it can be ignored or accepted as-is
        "vision": {
            "kind": kind,
            "player_track": d.get("player_track"),
            "team_direction": direction,
            "evidence": d.get("detail") or {},
        },
    }

    if type_name == "Pass" and end is not None:
        length = math.dist(loc, end)
        angle = math.atan2(end[1] - loc[1], end[0] - loc[0])
        pass_obj = {"end_location": end,
                    "length": round(length, 2),
                    "angle": round(angle, 4),
                    "height": {"name": "Ground Pass"}}
        if d.get("pass_outcome"):
            pass_obj["outcome"] = {"name": d["pass_outcome"]}
        out["pass"] = pass_obj
    elif type_name == "Carry" and end is not None:
        out["carry"] = {"end_location": end}
    elif type_name == "Shot":
        shot = {"end_location": end or loc,
                "type": {"name": "Open Play"},
                "outcome": {"name": d.get("shot_outcome", "Saved")}}
        # no statsbomb_xg: we have no calibrated xG model. Our own estimate is
        # in the vision block, and it is not called xG.
        out["shot"] = shot
    elif type_name == "Ball Recovery":
        out["ball_recovery"] = {"recovery_failure": False}
    return out


def build_stream(events: list[dict], ctx: EmitContext,
                 min_confidence: float = 0.0) -> list[dict]:
    """Map a whole run's events, numbering possessions in order."""
    out: list[dict] = []
    possession = 1
    last_team = None
    for i, ev in enumerate(sorted(events, key=lambda e: e["t"])):
        team = int(ev["team"])
        if last_team is not None and team != last_team:
            possession += 1
        last_team = team
        d = dict(ev)
        d["possession"] = possession
        if float(d["confidence"]) < min_confidence:
            continue
        out.append(to_engine_event(d, len(out), ctx))
    return out


def validate_event(ev: dict) -> list[str]:
    """Mirror of the engine's validate_event, so we fail here and not there."""
    missing = []
    if not ev.get("type", {}).get("name"):
        missing.append("type.name")
    if not ev.get("team", {}).get("name"):
        missing.append("team.name")
    for k in ("period", "minute", "second", "location", "confidence", "source"):
        if ev.get(k) is None:
            missing.append(k)
    if ev.get("source") not in ("video", "statsbomb"):
        missing.append("source(value)")
    return missing
