"""Frame quality: throw away the frames that are not a tactical pitch view.

Broadcast football is not 90 minutes of one wide camera. It is wide shots,
replays, slow-motion close-ups, crowd shots, dugout shots, graphics. Anything
measured on a close-up is meaningless, so the pipeline gates on frame quality
before it spends time on detection.

Two stages, because they cost different amounts:

  cheap stage (no model): is this a wide pitch view?  green ratio, how much of
      the frame height the pitch spans, whether the frame is a hard cut from
      the previous one, and whether a broadcast graphic / replay wipe is in the
      corner. This is what we run on every frame.

  confirmation stage (after detection): a tactical frame shows a plausible
      number of players. Fewer than `min_players_tactical` boxes means we are
      looking at a close-up of two players, so the frame is dropped for event
      inference even if it looked green.

Both stages are heuristics. They are measured against hand labels in
eval/frame_filter_eval.py - read the numbers there before trusting them.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .config import PipelineConfig
from .pitch import green_mask


@dataclass
class FrameQuality:
    green_ratio: float
    pitch_span: float        # fraction of image height covered by the pitch
    cut: float               # 0..1 histogram distance to the previous frame
    corner_activity: float   # edge density in the broadcast-graphic corner
    tactical: bool
    reason: str
    motion: float = 0.0      # frame-to-frame difference, absolute
    motion_ratio: float = 1.0  # motion relative to the recent median
    slowmo: bool = False
    replay: bool = False

    def as_dict(self) -> dict:
        return {"green_ratio": round(self.green_ratio, 3),
                "pitch_span": round(self.pitch_span, 3),
                "cut": round(self.cut, 3),
                "corner_activity": round(self.corner_activity, 3),
                "motion": round(self.motion, 2),
                "motion_ratio": round(self.motion_ratio, 2),
                "slowmo": self.slowmo, "replay": self.replay,
                "tactical": self.tactical, "reason": self.reason}


def _hist(frame: np.ndarray) -> np.ndarray:
    small = cv2.resize(frame, (64, 36))
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    h = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
    cv2.normalize(h, h, 0, 1, cv2.NORM_MINMAX)
    return h


class TacticalFilter:
    """Frame gate: is this a live, tactical, trustworthy frame?

    Replays matter as much as close-ups. A replay is the same football played
    again, usually in slow motion, and if it is counted as live play it adds
    events that already happened - the clock runs backwards and every distance
    and speed derived from it is wrong. Broadcasters give two usable signals:
    a hard cut into the replay, and the fact that slow motion has far less
    frame-to-frame change than live action. Both are cheap, so both are used.
    """

    SLOWMO_RATIO = 0.45      # motion below this fraction of the recent median
    REPLAY_WINDOW = 8.0      # seconds a replay is assumed to last after a cut

    def __init__(self, cfg: PipelineConfig):
        self.cfg = cfg
        self._prev_hist: np.ndarray | None = None
        self._prev_small: np.ndarray | None = None
        self._motion_history: list[float] = []
        self._replay_until = -1e9
        self._t = 0.0

    def reset(self):
        self._prev_hist = None
        self._prev_small = None
        self._motion_history.clear()
        self._replay_until = -1e9
        self._t = 0.0

    def score(self, frame: np.ndarray, t: float | None = None) -> FrameQuality:
        if t is not None:
            self._t = float(t)
        h, w = frame.shape[:2]
        g = green_mask(frame)
        green_ratio = float((g > 0).mean())

        rows = np.nonzero((g > 0).sum(axis=1) > 0.15 * w)[0]
        pitch_span = float((rows.max() - rows.min() + 1) / h) if len(rows) else 0.0

        hist = _hist(frame)
        cut = 0.0 if self._prev_hist is None else float(
            1.0 - cv2.compareHist(self._prev_hist, hist, cv2.HISTCMP_CORREL))
        self._prev_hist = hist

        # Broadcast graphics / replay wipes live in the top strip. High edge
        # density with no pitch behind it is a good cheap signal.
        # motion: mean absolute difference on a small grey copy
        small = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
        motion = 0.0
        if self._prev_small is not None:
            motion = float(np.abs(small.astype(np.int16) -
                                  self._prev_small.astype(np.int16)).mean())
        self._prev_small = small
        if motion > 0:
            self._motion_history.append(motion)
            if len(self._motion_history) > 60:
                self._motion_history.pop(0)
        med = float(np.median(self._motion_history)) if self._motion_history else 0.0
        ratio = (motion / med) if med > 1e-6 else 1.0
        slowmo = bool(med > 0.5 and ratio < self.SLOWMO_RATIO and motion > 0)

        top = frame[: int(h * 0.18), : int(w * 0.55)]
        gray = cv2.cvtColor(top, cv2.COLOR_BGR2GRAY)
        corner_activity = float((cv2.Canny(gray, 90, 180) > 0).mean() * 10.0)

        tactical, reason = True, "tactical"
        if green_ratio < self.cfg.min_green_ratio:
            tactical, reason = False, "not a pitch view (green ratio)"
        elif pitch_span < 0.35:
            tactical, reason = False, "pitch too small in frame (close-up)"
        elif cut > self.cfg.cut_hist_threshold and corner_activity > 0.45:
            tactical, reason = False, "scene cut with graphic overlay (replay/graphic)"

        # a cut into a slow-motion shot is a replay: stop counting play until
        # the picture returns to normal speed or the window expires
        if cut > self.cfg.cut_hist_threshold and (slowmo or corner_activity > 0.6):
            self._replay_until = self._t + self.REPLAY_WINDOW
        replay = self._t < self._replay_until
        if replay:
            tactical, reason = False, "replay (cut into slow motion)"
        return FrameQuality(green_ratio, pitch_span, cut, corner_activity, tactical,
                            reason, motion, ratio, slowmo, replay)

    @staticmethod
    def confirm(n_players: int, cfg: PipelineConfig) -> bool:
        return n_players >= cfg.min_players_tactical


def pitch_roi_mask(frame: np.ndarray) -> np.ndarray:
    """Where the pitch is, dilated a little. Used to ignore crowd and ad boards."""
    g = green_mask(frame)
    return cv2.dilate(g, np.ones((31, 31), np.uint8))
