"""The pipeline: video in, timestamped events with confidence out.

Stages, in order, once per sampled frame:

    frame -> is it a tactical pitch view?  (frames.py)
          -> detect players and ball        (detect.py)
          -> where is the pitch?            (calibrate.py / pitch.py)
          -> who is on which team?          (teams.py)
          -> track players and the ball     (tracking.py)
          -> what changed?                  (events.py)
          -> draw it and stream it          (overlay.py, server.py)

The homography is not re-fitted every frame. It is fitted on the first frame
that shows the pitch markings, then carried forward by matching features
between consecutive frames, and re-fitted when the picture cuts to a different
camera. Frames where it cannot be fitted are still tracked and drawn, but they
carry no pitch coordinates and cannot produce events that depend on distance.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from . import config as C
from .calibrate import structural_calibrate
from .detect import BallBlobDetector, Detector, pitch_region
from .events import EventInferrer, FrameObservation
from .frames import TacticalFilter
from .inputs import Source, open_source
from .pitch import (green_mask, interframe_homography, pixel_to_pitch,
                    white_line_points)
from .teams import TeamClusterer
from .tracking import BallTracker, PlayerTracker


@dataclass
class RunSummary:
    source: str
    frames: int = 0
    tactical_frames: int = 0
    calibrated_frames: int = 0
    events: list[dict] = field(default_factory=list)
    diagnostics: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"source": self.source, "frames": self.frames,
                "tactical_frames": self.tactical_frames,
                "calibrated_frames": self.calibrated_frames,
                "events": self.events, "diagnostics": self.diagnostics}


class VisionPipeline:
    def __init__(self, cfg: C.PipelineConfig | None = None,
                 weights: str | None = None):
        self.cfg = cfg or C.PipelineConfig()
        if weights:
            self.cfg.weights = weights
        if str(self.cfg.weights).lower().endswith(".onnx"):
            from .detect_onnx import OnnxDetector
            self.detector = OnnxDetector(self.cfg)
        else:
            self.detector = Detector(self.cfg)
        self.blobs = BallBlobDetector(self.cfg)
        self.filter = TacticalFilter(self.cfg)
        self.tracker = PlayerTracker(self.cfg)
        self.teams = TeamClusterer(self.cfg.n_team_clusters)
        self.ball = BallTracker(self.cfg)
        self.events = EventInferrer(self.cfg)
        self.H: np.ndarray | None = None
        self._prev_gray: np.ndarray | None = None
        self._last_anchor_t = -99.0
        self._last_cut_t = -99.0
        self.team_names: dict[int, str] = {0: "team_A", 1: "team_B"}
        self.track_history: dict[int, list] = {}
        self.track_team: dict[int, int] = {}
        self.ball_speeds: list[float] = []
        self.frame_records: list[dict] = []
        # the largest crop seen per track: jersey OCR is hopeless on a 40 px
        # player, so we keep the best chance we ever had for each track
        self.best_crop: dict[int, dict] = {}
        self._calib_checks = 0
        self._calib_rejects = 0
        self._H_frame_ok = True
        self._replay_frames = 0

    # -- calibration ---------------------------------------------------------
    def _try_anchor(self, frame: np.ndarray, t: float,
                    player_uv: np.ndarray | None = None) -> bool:
        g = green_mask(frame)
        wp = white_line_points(frame, g, max_pts=3000)
        H, diag = structural_calibrate(frame, wp, player_uv=player_uv)
        self._last_anchor_t = t
        if H is None:
            return False
        self.H = H
        self._last_diag = diag
        return True

    def _validate_homography(self, frame: np.ndarray) -> tuple[bool, float]:
        """Does the current homography still explain this frame's markings?

        Cheap proxy for re-fitting: project the template through the current
        homography and measure how far the detected white pixels sit from it.
        A camera that zoomed or cut away scores badly and the frame is dropped.
        """
        from .pitch import reprojection_error_m
        # half resolution: the check only needs the markings, and medianBlur on
        # a full frame is the single most expensive call in the loop
        small = cv2.resize(frame, (frame.shape[1] // 2, frame.shape[0] // 2))
        g = green_mask(small)
        wp = white_line_points(small, g, max_pts=300, roi_dilate=14)
        if len(wp) < 40:
            return False, float("inf")
        S = np.diag([0.5, 0.5, 1.0])
        try:
            err = reprojection_error_m(S @ self.H, wp)
        except np.linalg.LinAlgError:
            # مصفوفة شاذة = الهوموجرافي مش صالح للإطار ده، مش سبب لوقف التحليل كله
            return False, float("inf")
        return bool(err <= self.cfg.max_reproj_err_m), float(err)

    def _propagate(self, frame: np.ndarray) -> None:
        if self.H is None:
            return
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if self._prev_gray is None:
            self._prev_gray = gray
            return
        mask = cv2.dilate(green_mask(frame), np.ones((15, 15), np.uint8))
        H_img = interframe_homography(self._prev_gray, gray, mask)
        self._prev_gray = gray
        if H_img is None:
            return
        # H_img maps new pixels -> old pixels; compose with the old calibration
        self.H = self.H @ H_img

    def _filter_ball_candidates(self, cands, players):
        """Keep only candidates that land on the pitch and near a player."""
        out = []
        for c in cands:
            xy = pixel_to_pitch(self.H, np.array([c.center]))[0]
            if abs(xy[0]) > C.PITCH_LENGTH_M / 2 + 4 or abs(xy[1]) > C.PITCH_WIDTH_M / 2 + 4:
                continue
            near = False
            for tk in players:
                foot = ((tk.xyxy[0] + tk.xyxy[2]) / 2.0, tk.xyxy[3])
                pxy = pixel_to_pitch(self.H, np.array([foot]))[0]
                if np.hypot(pxy[0] - xy[0], pxy[1] - xy[1]) < 9.0:
                    near = True
                    break
            if near or not players:
                out.append(c)
        return out

    # -- main ---------------------------------------------------------------
    def run(self, source: str | Path, out_video: str | Path | None = None,
            max_seconds: float | None = None,
            start_s: float = 0.0, clock_offset_s: float = 0.0) -> RunSummary:
        src = open_source(source)
        info = src.probe()
        summary = RunSummary(source=str(source))
        summary.diagnostics["source"] = info

        writer = None
        t_start = time.time()
        frame_times: list[float] = []

        for t, frame in src.frames(fps=self.cfg.fps, max_seconds=max_seconds,
                                  start_s=start_s):
            t0 = time.time()
            t_clock = t - start_s + clock_offset_s
            summary.frames += 1
            q = self.filter.score(frame, t=t_clock)
            region = pitch_region(frame)
            players, yolo_balls = self.detector.detect(frame, region)
            roi = None
            if self.ball.last is not None and self.ball.last.uv is not None:
                roi = (self.ball.last.uv[0], self.ball.last.uv[1], 55.0)
            blobs = self.blobs.detect(frame, region, players, roi=roi)
            ball_cands = yolo_balls + blobs
            if self.H is not None and self._H_frame_ok and ball_cands:
                ball_cands = self._filter_ball_candidates(ball_cands, players)
            self.teams.observe(frame, players)
            if not self.teams.model.ready and summary.frames % 25 == 0:
                self.teams.fit()

            # calibration: anchor on a fresh tactical frame, else propagate
            cut = q.cut > self.cfg.cut_hist_threshold
            # Anchor throttling matters: a failed calibration used to retry on
            # every single frame, and each attempt is a full sweep over the
            # camera parameters (seconds of CPU). Retry at most every 3 s.
            due = (t - self._last_anchor_t) > 20 * self.cfg.anchor_every_s
            retry_ok = (t - self._last_anchor_t) > 3.0
            need_anchor = (self.H is None and retry_ok) or cut or due
            if q.tactical and need_anchor:
                feet = np.array([[(d.xyxy[0] + d.xyxy[2]) / 2.0, d.xyxy[3]]
                                 for d in players], float) if players else None
                self._try_anchor(frame, t, player_uv=feet)
                self._prev_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            else:
                self._propagate(frame)
                # validate the propagated calibration on THIS frame: if the
                # markings no longer line up (camera zoomed, panned onto a
                # close-up, wrong shot) then this frame gets no coordinates.
                # Validate the propagated calibration. A failed check drops the
                # coordinates for THIS frame only - it does not throw the
                # calibration away, because the next frame usually lines up
                # again and re-fitting from scratch costs seconds of CPU.
                self._H_frame_ok = True
                if self.H is not None and (summary.frames % 4 == 0):
                    ok, err = self._validate_homography(frame)
                    self._calib_checks += 1
                    self._H_frame_ok = bool(ok)
                    if not ok:
                        self._calib_rejects += 1

            use_H = self.H if self._H_frame_ok else None
            tracks = self.tracker.update(players, frame=frame) if q.tactical else []
            team_labels = self.teams.assign(frame, players, [tk.track_id for tk in tracks]) \
                if tracks else []
            self.ball.update(t_clock, ball_cands, use_H)
            ball_speed = self.ball.speed_mps()

            obs_players = []
            if use_H is not None:
                for tk, team in zip(tracks, team_labels):
                    foot = ((tk.xyxy[0] + tk.xyxy[2]) / 2.0, tk.xyxy[3])
                    xy = pixel_to_pitch(use_H, np.array([foot]))[0]
                    pt = (float(xy[0]), float(xy[1]))
                    obs_players.append({"track_id": tk.track_id, "team": team,
                                        "xy": pt, "uv": foot})
                    hbox = tk.xyxy[3] - tk.xyxy[1]
                    prev = self.best_crop.get(tk.track_id)
                    if prev is None or hbox > prev["h"]:
                        x1, y1, x2, y2 = [int(v) for v in tk.xyxy]
                        crop = frame[max(0, y1):y2, max(0, x1):x2].copy()
                        if crop.size:
                            self.best_crop[tk.track_id] = {
                                "crop": crop, "h": float(hbox), "team": team}
                    if abs(pt[0]) <= C.PITCH_LENGTH_M / 2 + 4 and abs(pt[1]) <= C.PITCH_WIDTH_M / 2 + 4:
                        self.track_history.setdefault(tk.track_id, []).append((t_clock, pt))
                        self.track_team.setdefault(tk.track_id, team)
                        if team >= 0:
                            self.track_team[tk.track_id] = team
            if q.replay:
                self._replay_frames += 1
            tactical = q.tactical and len(tracks) >= self.cfg.min_players_tactical
            if tactical:
                summary.tactical_frames += 1
            if use_H is not None:
                summary.calibrated_frames += 1

            state = self.ball.last
            if state is not None and state.xy is not None and not state.interpolated:
                self.ball_speeds.append(self.ball.speed_mps())
            obs = FrameObservation(t=t_clock,
                                   ball_xy=state.xy if state else None,
                                   ball_uv=state.uv if state else None,
                                   ball_interpolated=state.interpolated if state else False,
                                   players=obs_players, homography_ok=self.H is not None)
            new_events = self.events.push(obs) if tactical else []
            if tactical:
                shot = self.events.detect_shot(obs, ball_speed)
                if shot is not None:
                    new_events.append(shot)

            for ev in new_events:
                d = ev.as_dict()
                d["video_s"] = round(t, 3)
                summary.events.append(d)

            # per-frame record for the web app (tracking.json)
            h_img, w_img = frame.shape[:2]
            rec_players = []
            for tk, team in zip(tracks, team_labels):
                x1, y1, x2, y2 = tk.xyxy
                rec = {"id": int(tk.track_id), "team": team,
                       "x": round(x1 / w_img, 4), "y": round(y1 / h_img, 4),
                       "w": round((x2 - x1) / w_img, 4),
                       "h": round((y2 - y1) / h_img, 4),
                       "conf": None, "jersey": None}
                if use_H is not None:
                    foot = ((x1 + x2) / 2.0, y2)
                    xy = pixel_to_pitch(use_H, np.array([foot]))[0]
                    rec["pitch"] = {"x": round(float(xy[0]), 2), "y": round(float(xy[1]), 2)}
                rec_players.append(rec)
            brec = None
            if state is not None and state.uv is not None:
                brec = {"x": round(state.uv[0] / w_img, 4),
                        "y": round(state.uv[1] / h_img, 4),
                        "conf": round(float(state.conf), 3)}
                if state.xy is not None:
                    brec["pitch"] = {"x": round(float(state.xy[0]), 2),
                                     "y": round(float(state.xy[1]), 2)}
            self.frame_records.append({"t": round(t_clock, 3),
                                       "video_s": round(t, 3),
                                       "players": rec_players, "ball": brec})

            if out_video is not None:
                from .overlay import draw_frame
                vis = draw_frame(frame, tracks, team_labels, self.H, state,
                                 new_events, q, t, self.cfg)
                if writer is None:
                    h, w = vis.shape[:2]
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    writer = cv2.VideoWriter(str(out_video), fourcc,
                                             max(self.cfg.fps, 5.0), (w, h))
                writer.write(vis)

            frame_times.append(time.time() - t0)

        if writer is not None:
            writer.release()
        elapsed = time.time() - t_start
        summary.diagnostics["timing"] = {
            "seconds": round(elapsed, 1),
            "frames": summary.frames,
            "ms_per_frame": round(1000 * float(np.mean(frame_times)), 1) if frame_times else None,
            "effective_fps": round(summary.frames / elapsed, 2) if elapsed else None,
            "realtime_factor": round((summary.frames / max(self.cfg.fps, 1e-6)) / elapsed, 2)
            if elapsed else None,
        }
        summary.diagnostics["calibration"] = getattr(self, "_last_diag", None)
        summary.diagnostics["calibration_checks"] = {
            "checked_frames": self._calib_checks,
            "rejected_frames": self._calib_rejects,
            "rejected_share": (round(self._calib_rejects / self._calib_checks, 3)
                               if self._calib_checks else None),
        }
        summary.diagnostics["replay_frames"] = self._replay_frames

        # ---- match numbers: counts, ball speed, formations, ratings
        from . import stats as S
        ps = S.player_stats(self.track_history, self.track_team,
                            summary.events, elapsed)
        formations = {}
        for team in (0, 1):
            formations[team] = S.infer_formation(self.track_history, self.track_team, team)
        summary.diagnostics["stats"] = S.match_summary(
            summary.events, ps, self.ball_speeds, elapsed, formations)
        summary.diagnostics["stats"]["rating_method"]["note"] = (
            "rating is a weighted sum of measured on-ball events plus distance "
            "and top speed, normalised per 90 minutes; see not_included")
        return summary
