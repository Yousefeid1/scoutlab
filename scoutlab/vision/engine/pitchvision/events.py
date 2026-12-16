"""From tracks to events, with a confidence on each one.

A track becomes an event when something *changes*:

    pass              the ball leaves one player of a team and reaches another
                      player of the same team
    shot              the ball leaves a player fast, towards the goal they attack
    possession_change the ball goes from a player of one team to the other

Every rule here is a heuristic on top of noisy tracks, so every event carries a
confidence in [0, 1]. The confidence is not decoration: it is what lets the web
app say "likely pass" instead of asserting something wrong, and it is what the
accuracy report is measured against at different thresholds.

What the confidence is built from:
  * ball track continuity - how many frames of the ball's flight we actually saw
    rather than interpolated
  * geometry - a 40 m pass is less certain than a 10 m one; a shot's alignment
    with the goal is checkable
  * how cleanly the possession handover happened (same player for several frames
    on both ends, no third player closer to the ball)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import (PITCH_LENGTH_M, PITCH_WIDTH_M, PipelineConfig,
                     m_to_sb)


@dataclass
class FrameObservation:
    t: float
    ball_xy: tuple[float, float] | None
    ball_uv: tuple[float, float] | None
    ball_interpolated: bool
    players: list[dict] = field(default_factory=list)   # {track_id, team, xy}
    homography_ok: bool = True


@dataclass
class VisionEvent:
    kind: str                 # "pass" | "shot" | "possession_change"
    t: float
    team: int
    player_track: int | None
    location_sb: tuple[float, float]
    end_location_sb: tuple[float, float] | None
    confidence: float
    detail: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "kind": self.kind, "t": round(self.t, 3), "team": self.team,
            "player_track": self.player_track,
            "location": [round(v, 2) for v in self.location_sb],
            "end_location": ([round(v, 2) for v in self.end_location_sb]
                             if self.end_location_sb else None),
            "confidence": round(self.confidence, 3), "detail": self.detail,
        }


class EventInferrer:
    """Consumes frame observations in time order and emits events."""

    def __init__(self, cfg: PipelineConfig):
        self.cfg = cfg
        self.possession: dict | None = None      # {track_id, team, since}
        self._candidate: dict | None = None
        self._candidate_count = 0
        self.events: list[VisionEvent] = []
        self._last_event_t = -99.0
        self._obs: list[FrameObservation] = []

    # -- possession ---------------------------------------------------------
    def _nearest_player(self, ball_xy):
        best, best_d = None, 1e9
        for p in self._cur_players:
            if p.get("xy") is None:
                continue
            d = float(np.hypot(p["xy"][0] - ball_xy[0], p["xy"][1] - ball_xy[1]))
            if d < best_d:
                best, best_d = p, d
        return best, best_d

    def _ball_seen_ratio(self, t_from: float, t_to: float) -> float:
        seg = [o for o in self._obs if t_from <= o.t <= t_to]
        if not seg:
            return 0.0
        seen = sum(1 for o in seg if o.ball_xy is not None and not o.ball_interpolated)
        return seen / len(seg)

    # -- main ---------------------------------------------------------------
    def push(self, obs: FrameObservation) -> list[VisionEvent]:
        self._obs.append(obs)
        if len(self._obs) > 400:
            self._obs.pop(0)
        self._cur_players = obs.players
        new_events: list[VisionEvent] = []
        if obs.ball_xy is None or not obs.players:
            return new_events

        cand, dist = self._nearest_player(obs.ball_xy)
        if cand is None or dist > self.cfg.possession_radius_m:
            self._candidate = None
            self._candidate_count = 0
            return new_events

        # require the same player near the ball for two consecutive frames
        if self._candidate is not None and self._candidate["track_id"] == cand["track_id"]:
            self._candidate_count += 1
        else:
            self._candidate = cand
            self._candidate_count = 1
        if self._candidate_count < 2:
            return new_events

        prev = self.possession
        if prev is not None and prev["track_id"] == cand["track_id"]:
            self.possession["since"] = prev["since"]
            return new_events

        # a handover: previous holder -> this player
        if prev is not None:
            ev = self._handover_event(prev, cand, obs)
            if ev is not None:
                new_events.append(ev)
                self.events.append(ev)
        self.possession = {"track_id": cand["track_id"], "team": cand["team"],
                           "since": obs.t, "xy": cand["xy"]}
        return new_events

    def _handover_event(self, prev: dict, cand: dict, obs: FrameObservation):
        if prev.get("xy") is None or cand.get("xy") is None:
            return None
        dt = obs.t - prev["since"]
        if dt < 0.08 or dt > 8.0:
            return None
        d = float(np.hypot(cand["xy"][0] - prev["xy"][0], cand["xy"][1] - prev["xy"][1]))
        if d < 1.5:
            return None

        continuity = self._ball_seen_ratio(prev["since"], obs.t)
        speed = d / max(dt, 1e-3)

        # a carry: the same player moved the ball forward before releasing it
        carry = float(np.hypot(obs.ball_xy[0] - prev["xy"][0],
                               obs.ball_xy[1] - prev["xy"][1]))
        self._pending_dribble = None
        if carry >= 3.5 and dt >= 0.4:
            self._pending_dribble = VisionEvent(
                kind="dribble", t=prev["since"], team=prev["team"],
                player_track=prev["track_id"], location_sb=m_to_sb(*prev["xy"]),
                end_location_sb=m_to_sb(*obs.ball_xy),
                confidence=float(np.clip(0.35 + 0.1 * min(carry / 8.0, 1.0)
                                         + 0.25 * continuity, 0.05, 0.9)),
                detail={"carry_m": round(carry, 1), "duration_s": round(dt, 2),
                        "ball_continuity": round(continuity, 2)})
            self.events.append(self._pending_dribble)

        kind = "pass" if cand["team"] == prev["team"] else "possession_change"
        conf = 0.35 + 0.35 * continuity
        if kind == "pass":
            conf += 0.15 * float(np.clip(1.0 - abs(d - 15.0) / 40.0, 0, 1))
            if speed < self.cfg.pass_min_speed_mps:
                conf -= 0.15
        else:
            conf += 0.10
        conf = float(np.clip(conf, 0.05, 0.95))

        loc = m_to_sb(*prev["xy"])
        end = m_to_sb(*cand["xy"])
        return VisionEvent(kind=kind, t=obs.t, team=prev["team"],
                           player_track=prev["track_id"], location_sb=loc,
                           end_location_sb=end, confidence=conf,
                           detail={"distance_m": round(d, 1),
                                   "duration_s": round(dt, 2),
                                   "ball_continuity": round(continuity, 2),
                                   "receiver_track": cand["track_id"]})

    # -- shots --------------------------------------------------------------
    def detect_shot(self, obs: FrameObservation, ball_speed: float,
                    max_distance_to_goal_m: float = 40.0) -> VisionEvent | None:
        """A fast ball leaving a player towards the goal their team attacks.

        Rules, all of them there because each one alone produced obvious false
        positives on real footage:
          * the ball must have been *seen* (not interpolated) in at least three
            of the last eight samples - otherwise the "speed" is invented
          * the ball must be inside 40 m of the goal - a 90 m "shot" is a long
            clearance, and we do not call those shots
          * the direction must be within ~30 degrees of the goal
          * no second shot within three seconds
        """
        if obs.ball_xy is None or self.possession is None:
            return None
        if ball_speed < self.cfg.shot_min_speed_mps:
            return None
        if obs.t - self._last_event_t < 3.0:
            return None
        recent = [o for o in self._obs[-8:] if o.ball_xy is not None]
        seen = sum(1 for o in recent if not o.ball_interpolated)
        if seen < 3:
            return None
        prev_xy = self.possession.get("xy")
        if prev_xy is None:
            return None
        dx = obs.ball_xy[0] - prev_xy[0]
        dy = obs.ball_xy[1] - prev_xy[1]
        norm = float(np.hypot(dx, dy))
        if norm < 1e-6:
            return None
        best_goal, best_align = None, -1.0
        for gx in (-PITCH_LENGTH_M / 2.0, PITCH_LENGTH_M / 2.0):
            vx, vy = gx - prev_xy[0], 0.0 - prev_xy[1]
            vn = float(np.hypot(vx, vy))
            if vn < 1e-6:
                continue
            align = (dx * vx + dy * vy) / (norm * vn)
            if align > best_align:
                best_goal, best_align = gx, align
        if best_goal is None:
            return None
        dist_to_goal = float(np.hypot(best_goal - prev_xy[0], prev_xy[1]))
        if best_align < 0.85 or dist_to_goal > max_distance_to_goal_m:
            return None
        conf = 0.30 + 0.30 * float(np.clip((ball_speed - self.cfg.shot_min_speed_mps) / 18.0, 0, 1))
        conf += 0.25 * float(np.clip((best_align - 0.85) / 0.15, 0, 1))
        conf += 0.10 * float(np.clip(1.0 - dist_to_goal / 40.0, 0, 1))
        conf += 0.05 * float(np.clip((seen - 3) / 4.0, 0, 1))
        conf = float(np.clip(conf, 0.05, 0.95))
        self._last_event_t = obs.t
        ev = VisionEvent(kind="shot", t=obs.t, team=self.possession["team"],
                         player_track=self.possession["track_id"],
                         location_sb=m_to_sb(*prev_xy),
                         end_location_sb=m_to_sb(*obs.ball_xy),
                         confidence=conf,
                         detail={"ball_speed_mps": round(ball_speed, 1),
                                 "goal_x_m": round(best_goal, 1),
                                 "distance_to_goal_m": round(dist_to_goal, 1),
                                 "alignment": round(best_align, 2),
                                 "frames_seen": seen})
        self.events.append(ev)
        return ev
