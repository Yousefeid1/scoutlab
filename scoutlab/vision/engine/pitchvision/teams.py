"""Team assignment from jersey colour.

The ball doesn't tell you which team is which, and neither does the detector:
every player comes back as "person". But the outfield players of one team share
a shirt colour, so clustering the colours of their torsos separates the two
teams, and the small leftover clusters are usually the referee and the two
goalkeepers.

The cluster is fitted once per clip over many frames (colour is much more
stable than any single crop), then every detection is assigned to the nearest
cluster centre. Assignments are then smoothed over time per track id so a
player's team does not flicker.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .detect import Detection


@dataclass
class TeamModel:
    centroids: np.ndarray | None = None       # (k, 3) Lab
    labels: dict[int, int] = field(default_factory=dict)  # cluster -> team (0/1/-1)
    ready: bool = False


def torso_crop(frame: np.ndarray, det: Detection) -> np.ndarray | None:
    """The shirt region of a player box: upper-middle, away from head and legs."""
    x1, y1, x2, y2 = [int(v) for v in det.xyxy]
    w, h = x2 - x1, y2 - y1
    if w < 4 or h < 10:
        return None
    ty1 = y1 + int(0.18 * h)
    ty2 = y1 + int(0.55 * h)
    tx1 = x1 + int(0.22 * w)
    tx2 = x1 + int(0.78 * w)
    ty1, ty2 = max(0, ty1), min(frame.shape[0], ty2)
    tx1, tx2 = max(0, tx1), min(frame.shape[1], tx2)
    if ty2 - ty1 < 3 or tx2 - tx1 < 2:
        return None
    return frame[ty1:ty2, tx1:tx2]


def colour_features(crop: np.ndarray) -> np.ndarray | None:
    """Median Lab colour of the shirt, ignoring grass-coloured pixels."""
    if crop.size == 0:
        return None
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    green = (hsv[:, 0] > 30) & (hsv[:, 0] < 95) & (hsv[:, 1] > 60)
    keep = lab[~green]
    if len(keep) < 4:
        # players are small in a wide broadcast shot; four shirt pixels is
        # enough for a median colour, and demanding more dropped every player
        keep = lab
        if len(keep) < 4:
            return None
    return np.median(keep, axis=0)


class TeamClusterer:
    """Collects shirt colours, clusters them, and assigns teams."""

    def __init__(self, k: int = 3, max_samples: int = 4000):
        self.k = k
        self.max_samples = max_samples
        self.samples: list[np.ndarray] = []
        self.model = TeamModel()
        self._track_team: dict[int, list[int]] = {}

    def observe(self, frame: np.ndarray, dets: list[Detection]) -> None:
        if self.model.ready or len(self.samples) >= self.max_samples:
            return
        for d in dets:
            crop = torso_crop(frame, d)
            if crop is None:
                continue
            f = colour_features(crop)
            if f is not None:
                self.samples.append(f)

    def fit(self) -> bool:
        if len(self.samples) < 40:
            return False
        from sklearn.cluster import KMeans

        X = np.asarray(self.samples, np.float32)
        k = min(self.k, max(2, len(X) // 20))
        km = KMeans(n_clusters=k, n_init=6, random_state=0).fit(X)
        counts = np.bincount(km.labels_, minlength=k)
        centres = (km.cluster_centres_ if hasattr(km, "cluster_centres_")
                   else km.cluster_centers_)
        # الفريقين هما الكلسترين الأبعد عن بعض في مساحة اللون (الفرق بين لوني القميص)،
        # مش الأكبر عددًا: الكلستر الكبير ممكن يبقى خليط من لونين متقاربين.
        best = (None, None, -1.0)
        for i in range(k):
            for j in range(i + 1, k):
                d = float(np.linalg.norm(centres[i] - centres[j]))
                if d > best[2]:
                    best = (i, j, d)
        labels: dict[int, int] = {}
        if best[0] is not None:
            labels[int(best[0])] = 0
            labels[int(best[1])] = 1
        for cl in range(k):
            labels.setdefault(int(cl), -1)
        self.separation = best[2]
        self.model = TeamModel(centroids=centres, labels=labels, ready=True)
        return True

    def assign(self, frame: np.ndarray, dets: list[Detection],
               track_ids: list[int] | None = None) -> list[int]:
        """Team per detection: 0, 1, or -1 (referee / goalkeeper / unknown)."""
        if not self.model.ready or self.model.centroids is None:
            return [-1] * len(dets)
        out: list[int] = []
        for i, d in enumerate(dets):
            crop = torso_crop(frame, d)
            f = colour_features(crop) if crop is not None else None
            if f is None:
                out.append(-1)
                continue
            dist = np.linalg.norm(self.model.centroids - f[None, :], axis=1)
            team_centres = [(cl, c) for cl, c in self.model.labels.items() if c in (0, 1)]
            if team_centres:
                # كل لاعب بلون قميص بيتنسب لأقرب لون من لوني الفريقين، مش بيتساب من غير فريق
                team = min(team_centres,
                           key=lambda cc: float(np.linalg.norm(self.model.centroids[cc[0]] - f)))[1]
            else:
                team = -1
            if track_ids is not None and i < len(track_ids):
                hist = self._track_team.setdefault(track_ids[i], [])
                hist.append(team)
                if len(hist) > 15:
                    hist.pop(0)
                vals, cnts = np.unique([h for h in hist if h >= 0], return_counts=True)
                if len(vals):
                    team = int(vals[int(np.argmax(cnts))])
            out.append(team)
        return out
