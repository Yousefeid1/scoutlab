"""Tracking: players across frames, and the ball as a time series.

Players
-------
ByteTrack (through the `supervision` package) gives stable ids for people.
Tracking matters because an event is a *change* over time: without ids you
cannot say "the ball went from this player to that player", and a detection that
blinks for two frames would read as a possession change.

The ball
--------
A single-frame detector is hopeless for the ball on broadcast video: it is a
10-pixel blob, sometimes white on white lines, sometimes hidden behind a boot.
So the ball is tracked as a *series*: candidates come from the detector (fine
tuned) or the blob finder (baseline), a constant-velocity Kalman filter predicts
where the ball should be next, candidates are associated to the prediction, and
gaps are bridged by interpolating the trajectory. Ball positions are kept in
pitch metres when a homography is available, because a pass is defined by
distance on the grass, not pixels.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .config import PipelineConfig
from .detect import Detection


# ------------------------------------------------------------------- players
@dataclass
class Track:
    track_id: int
    xyxy: tuple[float, float, float, float]
    team: int = -1
    pitch: tuple[float, float] | None = None
    age: int = 0


def _appearance(frame: np.ndarray, box) -> np.ndarray | None:
    """Small colour histogram of a player crop: the "who is this" descriptor.

    Deliberately coarse (8x8 bins of hue and saturation, normalised). Two players
    in the same kit are similar in it, which is fine: the point is to stop the
    tracker from handing a lost id to whoever happens to be nearby. Combined with
    the predicted position it separates "the same player reappeared there" from
    "someone else is there now".
    """
    if frame is None:
        return None
    x1, y1, x2, y2 = [int(v) for v in box]
    x1, y1 = max(0, x1), max(0, y1)
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0 or crop.shape[0] < 8 or crop.shape[1] < 4:
        return None
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [8, 8], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
    return hist.flatten()


class SimpleTracker:
    """IoU + appearance + motion tracker for football at 4-5 fps.

    A player who disappears behind another must not be reattached to the nearest
    detection: in football the nearest detection is often an opponent. So a lost
    track keeps (a) a predicted position from its last velocity and (b) a colour
    histogram of its shirt, and a new detection is matched to it on the
    combination - position plausibility, appearance similarity - rather than on
    overlap alone. Overlap still decides the easy cases; appearance and motion
    decide the ones the easy rule gets wrong.
    """

    def __init__(self, iou_threshold: float = 0.25, max_age: int = 25,
                 appearance_weight: float = 0.55, max_speed_px: float = 90.0):
        self.iou_threshold = iou_threshold
        self.max_age = max_age
        self.appearance_weight = appearance_weight
        self.max_speed_px = max_speed_px
        self.tracks: dict[int, dict] = {}
        self._next_id = 1
        self._frame = None

    @staticmethod
    def _iou(a, b) -> float:
        ax1, ay1, ax2, ay2 = a
        bx1, by1, bx2, by2 = b
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
        inter = iw * ih
        if inter <= 0:
            return 0.0
        ua = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
        return float(inter / max(ua, 1e-6))

    @staticmethod
    def _predict(tr) -> tuple:
        x1, y1, x2, y2 = tr["box"]
        vx, vy = tr.get("v", (0.0, 0.0))
        k = min(tr["age"], 3)
        return (x1 + vx * k, y1 + vy * k, x2 + vx * k, y2 + vy * k)

    def update(self, dets: list[Detection], frame=None) -> list[Track]:
        self._frame = frame
        for tr in self.tracks.values():
            tr["age"] += 1
        # Pass 1: cheap IoU matching on the predicted boxes. Pass 2 (below, for
        # whatever is left over) is where appearance is computed, because that
        # is the only case where "who is this" actually has to be decided.
        scored: list[tuple[float, int, int]] = []
        for tid, tr in self.tracks.items():
            pred = self._predict(tr)
            for i, d in enumerate(dets):
                iou = self._iou(pred, d.xyxy)
                if iou >= self.iou_threshold:
                    scored.append((1.0 - iou, tid, i))
        scored.sort(key=lambda x: x[0])
        used_t, used_d = set(), set()
        out: list[Track] = []
        for cost, tid, i in scored:
            if tid in used_t or i in used_d:
                continue
            used_t.add(tid)
            used_d.add(i)
            tr = self.tracks[tid]
            old = tr["box"]
            new = dets[i].xyxy
            vx = (new[0] - old[0]) / max(tr["age"] + 1, 1)
            vy = (new[1] - old[1]) / max(tr["age"] + 1, 1)
            tr["v"] = (0.6 * tr.get("v", (0.0, 0.0))[0] + 0.4 * vx,
                       0.6 * tr.get("v", (0.0, 0.0))[1] + 0.4 * vy)
            tr["box"] = new
            tr["age"] = 0
            if frame is not None:
                h = _appearance(frame, new)
                if h is not None:
                    tr["hist"] = (h if tr.get("hist") is None else
                                  0.7 * tr["hist"] + 0.3 * h)
            out.append(Track(track_id=tid, xyxy=new))

        # Pass 2: unmatched tracks against unmatched detections, on appearance
        # and predicted motion. This is the occlusion case: the player is behind
        # someone, the boxes do not overlap, and proximity alone would give the
        # id to whoever stands nearest - usually an opponent.
        rest_t = [tid for tid in self.tracks if tid not in used_t and self.tracks[tid]["age"] > 0]
        rest_d = [i for i in range(len(dets)) if i not in used_d]
        if rest_t and rest_d and frame is not None:
            pairs2 = []
            for tid in rest_t:
                tr = self.tracks[tid]
                pred = self._predict(tr)
                pcx = (pred[0] + pred[2]) / 2.0
                pcy = (pred[1] + pred[3]) / 2.0
                for i in rest_d:
                    cx, cy = dets[i].center
                    dist = float(np.hypot(cx - pcx, cy - pcy))
                    if dist > self.max_speed_px * max(tr["age"], 1):
                        continue
                    cost = 0.4 * min(dist / max(self.max_speed_px, 1.0), 2.0)
                    h = _appearance(frame, dets[i].xyxy)
                    if h is not None and tr.get("hist") is not None:
                        sim = float(cv2.compareHist(tr["hist"], h, cv2.HISTCMP_CORREL))
                        cost += self.appearance_weight * (1.0 - max(sim, 0.0))
                        if sim < 0.35:
                            continue      # a different shirt is not this player
                    pairs2.append((cost, tid, i, h))
            pairs2.sort(key=lambda x: x[0])
            for cost, tid, i, h in pairs2:
                if tid in used_t or i in used_d:
                    continue
                used_t.add(tid)
                used_d.add(i)
                tr = self.tracks[tid]
                tr["box"] = dets[i].xyxy
                tr["age"] = 0
                if h is not None:
                    tr["hist"] = h if tr.get("hist") is None else 0.6 * tr["hist"] + 0.4 * h
                out.append(Track(track_id=tid, xyxy=dets[i].xyxy))

        for i, d in enumerate(dets):
            if i in used_d:
                continue
            tid = self._next_id
            self._next_id += 1
            self.tracks[tid] = {"box": d.xyxy, "age": 0, "v": (0.0, 0.0),
                                "hist": _appearance(frame, d.xyxy) if frame is not None else None}
            out.append(Track(track_id=tid, xyxy=d.xyxy))
        for tid in [k for k, v in self.tracks.items() if v["age"] > self.max_age]:
            self.tracks.pop(tid, None)
        return out


class PlayerTracker:
    """ByteTrack when the installed supervision still ships it, else SimpleTracker."""

    def __init__(self, cfg: PipelineConfig):
        self.cfg = cfg
        self._impl = None
        try:
            import supervision as sv
            self._sv = sv
            self._impl = sv.ByteTrack(
                track_activation_threshold=cfg.track_activation_threshold,
                lost_track_buffer=cfg.lost_track_buffer,
                minimum_matching_threshold=0.8,
                frame_rate=int(max(cfg.fps, 5)),
            )
        except Exception:
            self._impl = SimpleTracker()

    def update(self, dets: list[Detection], frame=None) -> list[Track]:
        if isinstance(self._impl, SimpleTracker):
            return self._impl.update(dets, frame=frame)
        sv = self._sv
        if not dets:
            self._impl.update_with_detections(sv.Detections.empty())
            return []
        xyxy = np.array([d.xyxy for d in dets], np.float32)
        conf = np.array([d.conf for d in dets], np.float32)
        det = sv.Detections(xyxy=xyxy, confidence=conf,
                            class_id=np.zeros(len(dets), int))
        out = self._impl.update_with_detections(det)
        tracks: list[Track] = []
        if out is None or len(out) == 0:
            return tracks
        for box, tid in zip(out.xyxy, out.tracker_id):
            tracks.append(Track(track_id=int(tid),
                                xyxy=(float(box[0]), float(box[1]),
                                      float(box[2]), float(box[3]))))
        return tracks


# ---------------------------------------------------------------------- ball
@dataclass
class BallState:
    t: float
    uv: tuple[float, float] | None
    xy: tuple[float, float] | None          # pitch metres
    conf: float
    interpolated: bool = False
    size: float | None = None               # apparent diameter in pixels


class BallTracker:
    """Temporal ball tracker with a constant-velocity Kalman filter.

    State: [u, v, du, dv] in pixels (image plane) - the ball's motion is smooth
    in the image even when the camera pans, because we re-detect every frame.
    Pitch coordinates are attached afterwards through the homography.
    """

    def __init__(self, cfg: PipelineConfig):
        self.cfg = cfg
        self.kf = None
        self.last: BallState | None = None
        self.history: list[BallState] = []
        self._missed = 0

    def _init_kf(self, uv):
        """Minimal constant-velocity Kalman filter: state [u, v, du, dv]."""
        class _KF:
            pass

        kf = _KF()
        kf.F = np.array([[1, 0, 1, 0], [0, 1, 0, 1], [0, 0, 1, 0], [0, 0, 0, 1]], float)
        kf.H = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], float)
        kf.R = np.eye(2) * 6.0
        kf.Q = np.eye(4) * 0.05
        kf.P = np.eye(4) * 30.0
        kf.x = np.zeros((4, 1))
        kf.x[:2, 0] = np.array(uv, float)

        def predict():
            kf.x = kf.F @ kf.x
            kf.P = kf.F @ kf.P @ kf.F.T + kf.Q

        def update(z):
            y = np.asarray(z, float).reshape(2, 1) - kf.H @ kf.x
            S = kf.H @ kf.P @ kf.H.T + kf.R
            K = kf.P @ kf.H.T @ np.linalg.inv(S)
            kf.x = kf.x + K @ y
            kf.P = (np.eye(4) - K @ kf.H) @ kf.P

        kf.predict = predict
        kf.update = update
        return kf

    def update(self, t: float, candidates: list[Detection], H=None,
               max_jump_px: float = 70.0, max_jump_m: float = 8.0,
               max_speed_mps: float = 36.0) -> BallState:
        """Pick the one candidate that continues the ball's trajectory.

        The gate is deliberately strict: a wrong ball position poisons every
        event downstream, so it is better to report "ball not visible" than to
        latch onto a white sock. Candidates are scored on how well they continue
        the last two observations (position, velocity direction, apparent size),
        and rejected outright if they imply an impossible speed.
        """
        pred_uv, pred_xy, last_size = None, None, None
        accepted = [h for h in self.history[-4:] if h.uv is not None and not h.interpolated]
        if accepted:
            last = accepted[-1]
            pred_uv = last.uv
            pred_xy = last.xy
            last_size = getattr(last, "size", None)
            if len(accepted) >= 2:
                prev = accepted[-2]
                dt = max(last.t - prev.t, 1e-3)
                pred_uv = (last.uv[0] + (last.uv[0] - prev.uv[0]),
                           last.uv[1] + (last.uv[1] - prev.uv[1]))
                if last.xy is not None and prev.xy is not None:
                    pred_xy = (last.xy[0] + (last.xy[0] - prev.xy[0]),
                               last.xy[1] + (last.xy[1] - prev.xy[1]))

        chosen, chosen_score = None, 1e9
        from .pitch import pixel_to_pitch
        for c in candidates:
            cx, cy = c.center
            size = max(c.width, c.height)
            score = 0.0
            if pred_uv is not None:
                d = float(np.hypot(cx - pred_uv[0], cy - pred_uv[1]))
                if d > max_jump_px:
                    continue
                score += d / max_jump_px
            if H is not None and pred_xy is not None:
                xy = pixel_to_pitch(H, np.array([[cx, cy]]))[0]
                step = float(np.hypot(xy[0] - pred_xy[0], xy[1] - pred_xy[1]))
                if step > max_jump_m:
                    continue
                if step / 0.2 > max_speed_mps:      # 0.2 s between samples
                    continue
                score += 0.6 * step / max_jump_m
            if last_size is not None and last_size > 0:
                score += 0.4 * abs(size - last_size) / max(last_size, 4.0)
            score -= 0.5 * float(c.conf)
            if score < chosen_score:
                chosen, chosen_score = c, score

        if chosen is not None:
            uv = chosen.center
            if self.kf is None:
                try:
                    self.kf = self._init_kf(uv)
                except Exception:
                    self.kf = None
            else:
                self.kf.predict()
                self.kf.update(np.array(uv, float))
            self._missed = 0
            state = BallState(t, uv, None, float(chosen.conf), False)
            state.size = max(chosen.width, chosen.height)
        else:
            self._missed += 1
            gap_ok = self._missed * (1.0 / max(self.cfg.fps, 1)) <= self.cfg.ball_max_gap_s
            if pred_uv is not None and gap_ok and 0 < self._missed <= 3:
                state = BallState(t, pred_uv, pred_xy, 0.2, True)
            else:
                state = BallState(t, None, None, 0.0, False)

        if H is not None and state.uv is not None:
            xy = pixel_to_pitch(H, np.array([state.uv]))[0]
            state.xy = (float(xy[0]), float(xy[1]))

        self.last = state
        self.history.append(state)
        return state

    def speed_mps(self, window: float = 0.6) -> float:
        """Ball speed over the last `window` seconds, in metres per second."""
        pts = [(s.t, s.xy) for s in self.history[-12:] if s.xy is not None]
        if len(pts) < 2:
            return 0.0
        t0, p0 = pts[0]
        t1, p1 = pts[-1]
        dt = t1 - t0
        if dt <= 1e-6:
            return 0.0
        return float(np.hypot(p1[0] - p0[0], p1[1] - p0[1]) / dt)

    def interpolate_gaps(self) -> list[BallState]:
        """Fill short gaps between two confident observations."""
        hist = self.history
        out = list(hist)
        for i in range(1, len(hist) - 1):
            s = hist[i]
            if s.uv is not None:
                continue
            prev = next((h for h in reversed(hist[:i]) if h.uv is not None), None)
            nxt = next((h for h in hist[i + 1:] if h.uv is not None), None)
            if prev is None or nxt is None:
                continue
            span = nxt.t - prev.t
            if span <= 0 or span > 2.0 * self.cfg.ball_max_gap_s:
                continue
            a = (s.t - prev.t) / span
            uv = (prev.uv[0] + a * (nxt.uv[0] - prev.uv[0]),
                  prev.uv[1] + a * (nxt.uv[1] - prev.uv[1]))
            xy = None
            if prev.xy is not None and nxt.xy is not None:
                xy = (prev.xy[0] + a * (nxt.xy[0] - prev.xy[0]),
                      prev.xy[1] + a * (nxt.xy[1] - prev.xy[1]))
            out[i] = BallState(s.t, uv, xy, 0.35, True)
        self.history = out
        return out
