"""Player and ball detection.

Two detectors, deliberately:

* `Detector` runs a YOLO model. On the CPU baseline that is stock COCO weights,
  which know "person" and "sports ball" but were never trained on broadcast
  football at 576p. Players come out well; the ball usually does not - it is a
  10 pixel blob. A fine-tuned model (see notebooks/) fixes that. The weights
  path is a config value, so the fine-tuned model drops straight in.

* `BallBlobDetector` is the CPU baseline's ball path: the ball is a small,
  compact, bright blob that moves between frames, so we look for blobs that are
  small, round-ish, brighter than the grass and NOT part of a painted line.
  Alone it is noisy; combined with the temporal tracker in tracking.py it is
  usable. Its recall is measured in eval/.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .config import PipelineConfig
from .pitch import green_mask


@dataclass
class Detection:
    xyxy: tuple[float, float, float, float]
    conf: float
    cls: int
    source: str = "yolo"      # "yolo" | "blob"

    @property
    def center(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.xyxy
        return (x1 + x2) / 2.0, (y1 + y2) / 2.0

    @property
    def foot(self) -> tuple[float, float]:
        """Bottom-centre: the point that is actually on the ground."""
        x1, _, x2, y2 = self.xyxy
        return (x1 + x2) / 2.0, y2

    @property
    def height(self) -> float:
        return self.xyxy[3] - self.xyxy[1]

    @property
    def width(self) -> float:
        return self.xyxy[2] - self.xyxy[0]


class Detector:
    """YOLO wrapper with football-specific post filtering."""

    def __init__(self, cfg: PipelineConfig):
        from ultralytics import YOLO  # imported lazily: slow to import

        self.cfg = cfg
        self.model = YOLO(cfg.weights)

    def detect(self, frame: np.ndarray, pitch_mask: np.ndarray | None = None
               ) -> tuple[list[Detection], list[Detection]]:
        res = self.model.predict(
            frame, imgsz=self.cfg.imgsz, conf=self.cfg.conf, iou=self.cfg.iou,
            classes=[self.cfg.person_class, self.cfg.ball_class],
            device=self.cfg.device, verbose=False,
        )[0]
        players: list[Detection] = []
        balls: list[Detection] = []
        if res.boxes is None or len(res.boxes) == 0:
            return players, balls
        xyxy = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        clss = res.boxes.cls.cpu().numpy().astype(int)
        h_img, w_img = frame.shape[:2]

        return filter_detections(self.cfg, xyxy, confs, clss, h_img, w_img, pitch_mask)


class BallBlobDetector:
    """Ball candidates without a trained ball model.

    Three cheap cues, combined, because any one of them alone is too noisy on
    broadcast video:
      * brightness  - the ball is much brighter than grass
      * shape       - it is a small, compact blob, not a long painted line
      * motion      - between two frames the ball moves further than anything
                      else of its size, so frame differencing highlights it

    A candidate needs to look like a ball and be moving. Candidates are then
    handed to the temporal tracker, which decides which one is really the ball.
    """

    def __init__(self, cfg: PipelineConfig):
        self.cfg = cfg
        self._prev_gray: np.ndarray | None = None

    def reset(self):
        self._prev_gray = None

    def detect(self, frame: np.ndarray, pitch_mask: np.ndarray,
               players: list[Detection] | None = None,
               roi: tuple[float, float, float] | None = None) -> list[Detection]:
        """Ball candidates. `roi` = (cx, cy, radius) around the predicted ball.

        When the tracker knows roughly where the ball should be, the search is
        restricted to that window and the thresholds are relaxed, because a
        candidate near the prediction is far more likely to be the ball than a
        bright speck anywhere else on the pitch.
        """
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        bright = (hsv[:, :, 2] > 130) & (hsv[:, :, 1] < 120)
        local = cv2.subtract(gray, cv2.medianBlur(gray, 21))
        bright = bright & (local > 12)

        motion = np.zeros_like(gray)
        if self._prev_gray is not None and self._prev_gray.shape == gray.shape:
            diff = cv2.absdiff(gray, self._prev_gray)
            motion = (diff > 14).astype(np.uint8) * 255
            motion = cv2.dilate(motion, np.ones((5, 5), np.uint8))
        self._prev_gray = gray

        cand = (bright.astype(np.uint8) * 255) & (pitch_mask > 0)
        if motion.any():
            relaxed = cv2.dilate(motion, np.ones((9, 9), np.uint8))
            if roi is not None:
                cand = cand & relaxed
            else:
                cand = cand & motion
        if roi is not None:
            cx, cy, r = roi
            win = np.zeros_like(cand)
            cv2.circle(win, (int(cx), int(cy)), int(max(r, 24)), 255, -1)
            cand = cand & win
        cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        # painted lines are long and thin: strip them out
        lines = cv2.morphologyEx(cand, cv2.MORPH_OPEN,
                                 cv2.getStructuringElement(cv2.MORPH_RECT, (9, 1)))
        lines |= cv2.morphologyEx(cand, cv2.MORPH_OPEN,
                                  cv2.getStructuringElement(cv2.MORPH_RECT, (1, 9)))
        cand = cand & ~cv2.dilate(lines, np.ones((3, 3), np.uint8))

        n, labels, stats, cents = cv2.connectedComponentsWithStats(cand, 8)
        out: list[Detection] = []
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if not (5 <= area <= 260):
                continue
            if w > 24 or h > 24 or w < 2 or h < 2:
                continue
            aspect = max(w, h) / max(1, min(w, h))
            if aspect > 2.0:
                continue
            fill = area / float(w * h)
            if fill < 0.4:
                continue
            cx, cy = cents[i]
            if players and roi is None:
                if any((d.xyxy[0] - 2 <= cx <= d.xyxy[2] + 2 and
                        d.xyxy[1] - 2 <= cy <= d.xyxy[3] + 2) for d in players):
                    continue
            patch = gray[max(0, y):y + h, max(0, x):x + w]
            bright_score = float(patch.mean() / 255.0) if patch.size else 0.0
            score = 0.5 * fill + 0.35 * bright_score + 0.15 * (1.0 - aspect / 2.0)
            out.append(Detection((x, y, x + w, y + h), float(score),
                                 self.cfg.ball_class, "blob"))
        out.sort(key=lambda d: -d.conf)
        return out[:15]


def pitch_region(frame: np.ndarray) -> np.ndarray:
    g = green_mask(frame)
    return cv2.dilate(g, np.ones((25, 25), np.uint8))


def filter_detections(cfg, xyxy, confs, clss, h_img: int, w_img: int,
                      pitch_mask=None):
    """فلترة الكشف: مشتركة بين torch وONNX."""
    players = []
    balls = []
    for (x1, y1, x2, y2), cf, cl in zip(xyxy, confs, clss):
        det = Detection((float(x1), float(y1), float(x2), float(y2)), float(cf), int(cl))
        if cl == cfg.person_class:
            h = det.height
            w = det.width
            if h < 14 or h > 0.75 * h_img:
                continue
            if w <= 0 or h / w < 1.15 or h / w > 6.0:   # players are upright
                continue
            fx, fy = det.foot
            if not (0 <= fx < w_img and 0 <= fy < h_img):
                continue
            if pitch_mask is not None:
                y0 = int(max(0, fy - 3))
                y1i = int(min(h_img - 1, fy + 3))
                x0 = int(max(0, fx - 3))
                x1i = int(min(w_img - 1, fx + 3))
                if pitch_mask[y0:y1i + 1, x0:x1i + 1].max() == 0:
                    continue      # feet are not on the pitch: crowd, bench, staff
            players.append(det)
        else:
            if det.height > 0.08 * h_img:              # too big to be the ball
                continue
            balls.append(det)
    return players, balls
