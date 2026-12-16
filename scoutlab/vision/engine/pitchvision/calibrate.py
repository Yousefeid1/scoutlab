"""Pitch calibration: from white pixels to a homography, without a camera model.

Why this file exists
--------------------
Fitting a physical camera model (position, height, pan, tilt, zoom) to broadcast
frames is brittle: the model has to be exactly right, and one wrong assumption -
a principal point that is not at the centre of the frame, say - makes every fit
fail in a way that is hard to see. This module instead solves for the homography
directly from the *structures* that are visible in the frame, using constraints
that only need the pitch dimensions:

    "these pixels lie on the halfway line"      -> x = 0
    "these pixels lie on the far touchline"     -> y = +34
    "these pixels lie on the centre circle"     -> x^2 + y^2 = 9.15^2

Each constraint gives one residual per pixel after mapping the pixel back onto
the pitch plane through the current homography. A robust least-squares solve
then nudges all 8 homography parameters until the whole set agrees. Because it
uses hundreds of pixels instead of 4 clicked points, it is stable, and because
it does not assume a camera, it survives cropping and unknown zoom.

The initial guess comes from four approximate point correspondences (either
clicked in web/calibrate.html, or read off the detected structures). They only
have to be roughly right: the solver does the rest.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

from .config import CENTRE_CIRCLE_RADIUS_M, PITCH_WIDTH_M
from .pitch import Camera, CameraFitter, homography_to_pitch


# --------------------------------------------------------------- structures
@dataclass
class Constraint:
    """One pitch structure and the pixels that belong to it."""

    kind: str            # "x" | "y" | "circle"
    value: float         # constant for x/y, radius for circle
    centre: tuple[float, float] = (0.0, 0.0)
    mask_fn: object = None      # callable(points Nx2) -> bool mask
    weight: float = 1.0

    def residual(self, pts_m: np.ndarray) -> np.ndarray:
        if self.kind == "x":
            return (pts_m[:, 0] - self.value) * self.weight
        if self.kind == "y":
            return (pts_m[:, 1] - self.value) * self.weight
        d = np.hypot(pts_m[:, 0] - self.centre[0], pts_m[:, 1] - self.centre[1])
        return (d - self.value) * self.weight


def _pack(H: np.ndarray) -> np.ndarray:
    return np.array([H[0, 0], H[0, 1], H[0, 2],
                     H[1, 0], H[1, 1], H[1, 2],
                     H[2, 0], H[2, 1]], float)


def _unpack(p: np.ndarray) -> np.ndarray:
    H = np.eye(3)
    H[0, 0], H[0, 1], H[0, 2] = p[0], p[1], p[2]
    H[1, 0], H[1, 1], H[1, 2] = p[3], p[4], p[5]
    H[2, 0], H[2, 1] = p[6], p[7]
    return H


def homography_from_points(image_pts, pitch_pts) -> np.ndarray:
    """Exact 4-point homography (image -> pitch metres)."""
    src = np.asarray(image_pts, np.float32).reshape(-1, 1, 2)
    dst = np.asarray(pitch_pts, np.float32).reshape(-1, 1, 2)
    if len(src) == 4:
        return cv2.getPerspectiveTransform(src, dst)
    H, _ = cv2.findHomography(src, dst, 0)
    return H


def refine_with_structures(H0: np.ndarray, white_pts: np.ndarray,
                           constraints: list[Constraint], max_nfev: int = 200
                           ) -> tuple[np.ndarray, float]:
    """Least-squares polish of H0 against every pixel/constraint pair."""
    groups = []
    for c in constraints:
        if c.mask_fn is None:
            continue
        m = np.asarray(c.mask_fn(white_pts), bool)
        if m.sum() >= 6:
            groups.append((c, white_pts[m]))
    if not groups:
        return H0, float("inf")

    def residuals(p):
        H = _unpack(p)
        out = []
        for c, pts in groups:
            q = cv2.perspectiveTransform(pts.reshape(-1, 1, 2).astype(np.float64), H)
            q = q.reshape(-1, 2)
            r = c.residual(q)
            out.append(np.clip(r, -25.0, 25.0))
        return np.concatenate(out)

    p0 = _pack(H0)
    try:
        res = least_squares(residuals, p0, loss="soft_l1", f_scale=0.6,
                            max_nfev=max_nfev, xtol=1e-10)
    except Exception:
        return H0, float("inf")
    H = _unpack(res.x)
    r = residuals(res.x)
    return H, float(np.median(np.abs(r)))


# --------------------------------------------------- structure detection
@dataclass
class StructureGuess:
    """What the frame seems to show, and the constraints that follow."""

    kind: str                     # "halfway+circle" | "goalbox+arc" | "custom"
    u_line: float                 # image column of the vertical pitch line
    v_top: float                  # image row of the far touchline / goal line
    arc_pixels: np.ndarray | None = None
    centre_img: tuple[float, float] | None = None
    radius_px: float | None = None

    def describe(self) -> str:
        return (f"{self.kind}: line at u={self.u_line:.0f}, top line at "
                f"v={self.v_top:.0f}, centre at {self.centre_img}, "
                f"radius {self.radius_px}px")


def detect_structures(frame: np.ndarray, white_pts: np.ndarray) -> StructureGuess:
    """Find the strong vertical pitch line, the top boundary line and the arc.

    This is the automatic part. It looks for:
      * the longest near-vertical run of white pixels (halfway line or a box line)
      * the top edge of the green pitch region (far touchline or goal line)
      * the remaining white pixels, which should be the arc of a circle
    """
    h, w = frame.shape[:2]
    # vertical line: histogram of columns among white points that form long runs
    col_counts = np.bincount(white_pts[:, 0].astype(int), minlength=w)
    # smooth a little so a dashed/dotted line still wins
    k = np.ones(7) / 7.0
    col_smooth = np.convolve(col_counts, k, mode="same")
    u_line = float(np.argmax(col_smooth))

    # top boundary: highest row with a wide green band
    from .pitch import green_mask
    g = green_mask(frame)
    rows = np.nonzero((g > 0).sum(axis=1) > 0.25 * w)[0]
    v_top = float(rows.min()) if len(rows) else 0.0

    near_line = np.abs(white_pts[:, 0] - u_line) < 10
    near_top = white_pts[:, 1] < (v_top + 22)
    arc_mask = ~(near_line | near_top)
    arc = white_pts[arc_mask]

    centre_img, radius = None, None
    if len(arc) >= 40:
        ys, xs = arc[:, 1], arc[:, 0]
        # the arc hugs the vertical line on one side: use its extent
        radius = float(np.percentile(np.abs(xs - u_line), 95))
        centre_img = (u_line, float(np.median(ys)))

    return StructureGuess(kind="auto", u_line=u_line, v_top=v_top,
                          arc_pixels=arc, centre_img=centre_img,
                          radius_px=radius)


def build_constraints(guess: StructureGuess, frame_shape) -> list[Constraint]:
    h, w = frame_shape[:2]
    u_line = guess.u_line
    v_top = guess.v_top
    cx_img, cy_img = guess.centre_img or (u_line, v_top + 150.0)
    r_px = guess.radius_px or (u_line * 0.3)

    def on_line(pts):
        return np.abs(pts[:, 0] - u_line) < 9

    def on_top(pts):
        return pts[:, 1] < v_top + 20

    def on_arc(pts):
        return ((np.abs(pts[:, 0] - u_line) > 12) & (pts[:, 1] > v_top + 24)
                & (np.abs(pts[:, 1] - cy_img) < 1.6 * max(r_px, 40)))

    return [
        Constraint("x", 0.0, mask_fn=on_line, weight=1.0),
        Constraint("y", PITCH_WIDTH_M / 2.0, mask_fn=on_top, weight=1.0),
        Constraint("circle", CENTRE_CIRCLE_RADIUS_M, centre=(0.0, 0.0),
                   mask_fn=on_arc, weight=1.2),
    ]


def initial_homography(guess: StructureGuess) -> np.ndarray | None:
    """Four approximate correspondences from the detected structures.

    world (x, y) in metres -> image pixels:
      (0, 34)   halfway line meets the far touchline
      (0, 0)    centre spot (on the halfway line, one radius below the top line)
      (-9.15,0) left edge of the centre circle
      (-6.47,6.47) a point up-left on the circle
    """
    if guess.centre_img is None or guess.radius_px is None:
        return None
    u_line, v_top = guess.u_line, guess.v_top
    _, cy_img = guess.centre_img
    r_px = guess.radius_px
    img = [(u_line, v_top), (u_line, cy_img),
           (u_line - r_px, cy_img),
           (u_line - 0.707 * r_px, cy_img - 0.35 * r_px)]
    world = [(0.0, PITCH_WIDTH_M / 2.0), (0.0, 0.0),
             (-CENTRE_CIRCLE_RADIUS_M, 0.0),
             (-0.707 * CENTRE_CIRCLE_RADIUS_M, 0.707 * CENTRE_CIRCLE_RADIUS_M)]
    try:
        return homography_from_points(img, world)
    except cv2.error:
        return None


# ------------------------------------------------------------------ storage
@dataclass
class Calibration:
    clip: str
    shots: list[dict] = field(default_factory=list)   # [{start_s, H (3x3 list)}]
    source: str = "auto"                              # auto | manual | mixed
    residual_m: float | None = None

    def to_json(self) -> dict:
        return {"clip": self.clip, "source": self.source,
                "residual_m": self.residual_m, "shots": self.shots}

    @staticmethod
    def from_json(d: dict) -> "Calibration":
        return Calibration(clip=d["clip"], shots=d.get("shots", []),
                           source=d.get("source", "auto"),
                           residual_m=d.get("residual_m"))

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=2))

    @staticmethod
    def load(path: Path) -> "Calibration | None":
        if not path.exists():
            return None
        return Calibration.from_json(json.loads(path.read_text()))

    def homography_at(self, t: float) -> np.ndarray | None:
        """Calibration in force at time t (last shot that started before t)."""
        if not self.shots:
            return None
        chosen = None
        for s in sorted(self.shots, key=lambda s: s["start_s"]):
            if s["start_s"] <= t:
                chosen = s
        if chosen is None:
            chosen = min(self.shots, key=lambda s: s["start_s"])
        return np.array(chosen["H"], float)


def pitch_region_mask(frame: np.ndarray) -> np.ndarray:
    """The largest connected green blob: the pitch, not green crowd clothing."""
    from .pitch import green_mask
    g = green_mask(frame)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(g, 8)
    if n <= 1:
        return g
    idx = 1 + int(np.argmax(stats[1:, 4]))
    out = (lab == idx).astype(np.uint8) * 255
    return cv2.morphologyEx(out, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))


def touchline_points(frame: np.ndarray, step: int = 3) -> np.ndarray:
    """Top boundary of the pitch per column: the far touchline, in pixels.

    Advertising boards and green crowd clothing sit above the grass, so using
    "any green pixel" gives a boundary that wanders into the stand. Taking the
    largest connected green component fixes that: its top edge is the painted
    touchline, give or take a pixel of anti-aliasing.
    """
    m = pitch_region_mask(frame)
    h, w = m.shape
    pts = []
    for x in range(0, w, step):
        col = np.nonzero(m[:, x] > 0)[0]
        if len(col) > 40:
            pts.append((float(x), float(col.min())))
    return np.array(pts, np.float32) if pts else np.zeros((0, 2), np.float32)


def detect_vertical_line(white_pts: np.ndarray, width: int,
                         min_share: float = 0.25) -> float | None:
    """Column of the strongest near-vertical run of white pixels.

    A broadcast camera parked on the halfway line (or on a goal line) puts that
    line at a single image column for its whole visible height. That is a very
    strong cue and it pins the principal point, which is otherwise the hardest
    parameter to recover.
    """
    if len(white_pts) < 60:
        return None
    counts = np.bincount(white_pts[:, 0].astype(int), minlength=width).astype(float)
    counts = np.convolve(counts, np.ones(7) / 7.0, mode="same")
    u = int(np.argmax(counts))
    if counts[u] < min_share * counts.sum() / max(width / 7.0, 1.0):
        return None
    return float(u)


def arc_ellipse(white_pts: np.ndarray, u_line: float, v_top: float,
                frame_shape) -> tuple[tuple[float, float], float, float] | None:
    """Fit an ellipse to the curved marking, ignoring the straight lines."""
    h, w = frame_shape[:2]
    pts = white_pts
    keep = (np.abs(pts[:, 0] - u_line) > 8) & (pts[:, 1] > v_top + 18)
    pts = pts[keep]
    if len(pts) < 60:
        return None
    # keep the densest blob: the arc, not stray white shirts
    from sklearn.cluster import DBSCAN
    try:
        lab = DBSCAN(eps=14, min_samples=6).fit_predict(pts)
    except Exception:
        return None
    vals, counts = np.unique(lab[lab >= 0], return_counts=True)
    if len(vals) == 0:
        return None
    main = vals[int(np.argmax(counts))]
    arc = pts[lab == main]
    if len(arc) < 50:
        return None
    (cx, cy), (ax1, ax2), ang = cv2.fitEllipse(arc.astype(np.float32))
    rx, ry = max(ax1, ax2) / 2.0, min(ax1, ax2) / 2.0
    return (float(cx), float(cy)), float(rx), float(ry)


def _touchline_agreement(cam: "Camera", tl_tree, w: int, h: int) -> float:
    """Fraction of detected far-touchline pixels within 6 px of the projection
    of y = +34."""
    if tl_tree is None:
        return 0.0
    xs = np.linspace(-52.5, 52.5, 160)
    line = np.stack([xs, np.full_like(xs, PITCH_WIDTH_M / 2)], axis=1)
    uv = cam.project(line)
    uv = uv[~np.isnan(uv[:, 0])]
    uv = uv[(uv[:, 0] > 0) & (uv[:, 0] < w) & (uv[:, 1] > 0) & (uv[:, 1] < h)]
    if len(uv) < 20:
        return 0.0
    d = tl_tree.query(uv, k=1)[0]
    return float((d < 6.0).mean())


def _player_spread_score(cam, player_uv) -> float:
    """How plausible is the resulting spread of players across the pitch?

    An independent check on the calibration: twenty-two players on a 68 m wide
    pitch spread over most of its width, so the standard deviation of their
    pitch y should be roughly 10-20 m. A calibration that squeezes everyone into
    a narrow strip is wrong, however well it fits the white lines - that is how
    the earlier fits failed, and this catches them.
    """
    if player_uv is None or len(player_uv) < 8:
        return 0.0
    try:
        Hi = np.linalg.inv(cam.homography())
    except Exception:
        return 0.0
    q = cv2.perspectiveTransform(np.asarray(player_uv, float).reshape(-1, 1, 2), Hi).reshape(-1, 2)
    q = q[np.isfinite(q).all(axis=1)]
    if len(q) < 8:
        return 0.0
    sy = float(np.std(q[:, 1]))
    if not (2.0 < sy < 40.0):
        return 0.0
    return float(np.clip((sy - 4.0) / 8.0, 0.0, 1.0))


def structural_calibrate(frame: np.ndarray, white_pts: np.ndarray | None = None,
                         tol: float = 5.0,
                         player_uv: np.ndarray | None = None) -> tuple[np.ndarray | None, dict]:
    """Calibrate from the halfway line + centre circle, in three steps.

    1. Find the vertical line (halfway line) and the arc (centre circle).
    2. The arc's shape fixes the camera's foreshortening ratio and, together
       with the known 9.15 m radius, the focal length for any assumed height.
       Sweep the few remaining unknowns and score each candidate by how many
       white pixels land on the projected pitch.
    3. Keep the best candidate; its homography is the calibration.

    Returns (H_img2pitch, diagnostics). H is None when the frame does not show
    the structures this method needs.
    """
    from .pitch import green_mask, white_line_points

    if white_pts is None:
        white_pts = white_line_points(frame, green_mask(frame), max_pts=3000)
    if len(white_pts) < 80:
        return None, {"error": "not enough white pixels"}
    h_img, w_img = frame.shape[:2]

    u_line = detect_vertical_line(white_pts, w_img)
    if u_line is None:
        return None, {"error": "no strong vertical pitch line"}
    g = green_mask(frame)
    rows = np.nonzero((g > 0).sum(axis=1) > 0.25 * w_img)[0]
    v_top = float(rows.min()) if len(rows) else 0.0

    ell = arc_ellipse(white_pts, u_line, v_top, frame.shape)
    if ell is None:
        return None, {"error": "no arc found", "u_line": u_line}
    (uc, vc), rx, ry = ell
    if rx < 30:
        return None, {"error": "arc too small", "u_line": u_line, "rx": rx}
    ratio0 = float(np.clip(ry / rx, 0.05, 0.6))

    best = None
    from scipy.spatial import cKDTree
    wt = cKDTree(white_pts)
    fitter = CameraFitter(w_img, h_img, 18.0)
    tl = touchline_points(frame)
    tl_tree = cKDTree(tl) if len(tl) > 20 else None
    for h in (14.0, 20.0, 26.0):
        for ratio in np.arange(max(0.06, ratio0 - 0.06), ratio0 + 0.09, 0.015):
            A = h / ratio
            D = math.sqrt(max(A * A - h * h, 1.0))
            f = (rx / CENTRE_CIRCLE_RADIUS_M) * A
            for u0 in (u_line,):
                for v0 in (vc - 8, vc, vc + 8):
                    cam = Camera(cx=0.0, cy=-D, h=h, yaw=math.pi / 2,
                                 tilt=math.atan2(h, D), f=f, width=w_img,
                                 height=h_img, u0=u0, v0=v0)
                    sc = fitter.score_camera(cam, white_pts, wt, tol=tol)
                    # the far touchline pins the depth: without it the pitch
                    # scale along y is free, which is what compressed every
                    # position towards the middle of the pitch
                    # The far-touchline agreement is measured and reported but
                    # NOT used to pick the camera: the pitch boundary wanders
                    # (advertising boards, occlusion, green clothing) and
                    # weighting it produced a fit whose touchline sat 100 px
                    # below the real one. It stays a diagnostic.
                    tscore = _touchline_agreement(cam, tl_tree, w_img, h_img)
                    pscore = _player_spread_score(cam, player_uv)
                    sc = dict(sc)
                    sc["touchline"] = round(tscore, 3)
                    sc["player_spread"] = round(pscore, 3)
                    sc["score"] = 0.7 * sc["score"] + 0.3 * pscore
                    if best is None or sc["score"] > best[0]["score"]:
                        best = (sc, cam)
    if best is None:
        return None, {"error": "sweep produced nothing"}
    sc, cam = best
    diag = {"u_line": u_line, "v_top": v_top, "ellipse_centre": (uc, vc),
            "touchline_agreement": sc.get("touchline"),
            "player_spread": sc.get("player_spread"),
            "ellipse_axes": (rx, ry), "ratio": round(ratio0, 3),
            "score": round(sc["score"], 3),
            "inlier_ratio": round(sc["inlier_ratio"], 3),
            "coverage": round(sc["coverage"], 3),
            "median_px": round(sc["med_d"], 2),
            "camera": {"h": round(cam.h, 1), "dist": round(-cam.cy, 1),
                       "f": round(cam.f), "u0": round(cam.pu), "v0": round(cam.pv)}}
    # Accept only a fit that actually explains the markings. The composite score
    # includes a player-spread bonus, which can be earned by a wrong fit, so the
    # gate is on the two numbers that predict whether a pass will match: how far
    # the white pixels sit from the projected markings, and how much of the
    # visible template is supported at all. No coordinates beats wrong ones.
    if sc["med_d"] > 12.0 or sc["coverage"] < 0.35:
        diag["error"] = ("weak calibration: median %.1f px, coverage %.2f"
                         % (sc["med_d"], sc["coverage"]))
        return None, diag
    return homography_to_pitch(cam), diag


def calibrate_frame(frame: np.ndarray, white_pts: np.ndarray | None = None
                    ) -> tuple[np.ndarray | None, float, dict]:
    H, diag = structural_calibrate(frame, white_pts)
    return H, float(diag.get("median_px", float("inf"))), diag
