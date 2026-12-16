"""Pitch geometry, camera calibration from white lines, and homography helpers.

The job of this module: turn "where is this pixel in the image" into "where is
this point on the real 105 x 68 m pitch".

How it works
------------
1. Find the white markings (the lines) inside the green pitch area.
2. Assume a broadcast camera: it sits beside the pitch at a known height,
   looking at the pitch with an unknown pan, tilt, roll and zoom.
3. Project a template of the real pitch (touchlines, halfway line, boxes,
   centre circle) through that camera and move the camera parameters until the
   projected template lands on the detected white pixels.
4. The resulting mapping is a homography, so we can invert it and ask for any
   pixel's real-world position, or draw the pitch back onto the frame.

Between calibration frames we do not re-fit. A planar scene means the image
motion between two frames is itself a homography, so we estimate the inter-frame
motion from feature matches and compose it with the previous calibration. That
is faster and smoother than re-fitting every frame.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from . import config as C


# --------------------------------------------------------------------- template
def template_polylines(step: float = 0.5) -> list[np.ndarray]:
    """The real pitch as a list of polylines in metres (origin = centre spot)."""
    L, W = C.PITCH_LENGTH_M, C.PITCH_WIDTH_M
    hx, hy = L / 2.0, W / 2.0
    out: list[np.ndarray] = []

    def seg(x0, y0, x1, y1):
        n = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / step) + 1)
        xs = np.linspace(x0, x1, n)
        ys = np.linspace(y0, y1, n)
        out.append(np.stack([xs, ys], axis=1))

    seg(-hx, -hy, hx, -hy)          # touchlines
    seg(-hx, hy, hx, hy)
    seg(-hx, -hy, -hx, hy)          # goal lines
    seg(hx, -hy, hx, hy)
    seg(0, -hy, 0, hy)              # halfway line

    pd, pw = C.PENALTY_AREA_DEPTH_M, C.PENALTY_AREA_HALF_WIDTH_M
    gd, gw = C.GOAL_AREA_DEPTH_M, C.GOAL_AREA_HALF_WIDTH_M
    for side in (-1, 1):
        gx = side * hx
        px = side * (hx - pd)
        seg(gx, -pw, px, -pw)
        seg(px, -pw, px, pw)
        seg(px, pw, gx, pw)
        ax = side * (hx - gd)
        seg(gx, -gw, ax, -gw)
        seg(ax, -gw, ax, gw)
        seg(ax, gw, gx, gw)
        sx = side * (hx - C.PENALTY_SPOT_DISTANCE_M)
        seg(sx - 0.4, 0, sx + 0.4, 0)
        seg(sx, -0.4, sx, 0.4)

    th = np.linspace(0, 2 * np.pi, 180)
    out.append(np.stack([C.CENTRE_CIRCLE_RADIUS_M * np.cos(th),
                         C.CENTRE_CIRCLE_RADIUS_M * np.sin(th)], axis=1))
    seg(-0.4, 0, 0.4, 0)
    seg(0, -0.4, 0, 0.4)

    for sx in (-1, 1):
        for sy in (-1, 1):
            a = np.linspace(0, np.pi / 2, 12)
            out.append(np.stack([sx * hx - sx * 1.0 * np.cos(a),
                                 sy * hy - sy * 1.0 * np.sin(a)], axis=1))
    return out


_TEMPLATE = template_polylines()
_TEMPLATE_ALL = np.vstack(_TEMPLATE)
_SAMPLE_IDX = np.linspace(0, len(_TEMPLATE_ALL) - 1, 260).astype(int)
_TEMPLATE_SAMPLES = _TEMPLATE_ALL[_SAMPLE_IDX]


# ----------------------------------------------------------------- camera model
@dataclass(frozen=True)
class Camera:
    """Pinhole camera beside the pitch.

    cx, cy : camera position on the pitch plane, metres
    h      : camera height, metres
    yaw    : pan in radians, 0 = looking along +x, pi/2 = looking along +y
    tilt   : downward tilt, radians
    f      : focal length in pixels
    roll   : roll, radians
    """

    cx: float
    cy: float
    h: float
    yaw: float
    tilt: float
    f: float
    roll: float = 0.0
    width: int = 1024
    height: int = 576
    # Principal point. Negative means "centre of the frame". Broadcast frames
    # are often cropped from a wider original, so the optical axis is not
    # necessarily at the centre of the pixels we are given.
    u0: float = -1.0
    v0: float = -1.0

    @property
    def pu(self) -> float:
        return self.width / 2.0 if self.u0 < 0 else self.u0

    @property
    def pv(self) -> float:
        return self.height / 2.0 if self.v0 < 0 else self.v0

    def _basis(self):
        cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
        ct, st = math.cos(self.tilt), math.sin(self.tilt)
        fwd = np.array([cy_ * ct, sy_ * ct, -st])
        right = np.array([sy_, -cy_, 0.0])
        down = np.array([-cy_ * st, -sy_ * st, -ct])
        cr, sr = math.cos(self.roll), math.sin(self.roll)
        return cr * right + sr * down, -sr * right + cr * down, fwd

    def project(self, pts_m: np.ndarray) -> np.ndarray:
        """Project (N,2) ground points (z = 0) to (N,2) pixel coordinates."""
        pts = np.asarray(pts_m, dtype=np.float64).reshape(-1, 2)
        right, down, fwd = self._basis()
        rel = np.stack([pts[:, 0] - self.cx, pts[:, 1] - self.cy,
                        np.full(len(pts), -self.h)], axis=1)
        xc, yc, zc = rel @ right, rel @ down, rel @ fwd
        zs = np.where(np.abs(zc) < 1e-6, 1e-6, zc)
        uv = np.stack([self.f * xc / zs + self.pu,
                       self.f * yc / zs + self.pv], axis=1)
        uv[zc <= 0] = np.nan
        return uv

    def homography(self) -> np.ndarray:
        """3x3 world (metres, z=0) -> image homography, derived analytically.

        Valid even when some pitch corners fall behind the camera: the plane is
        mapped projectively, which is exactly what a homography describes.
        """
        right, down, fwd = self._basis()
        Cw = np.array([self.cx, self.cy, self.h])
        u0, v0 = self.pu, self.pv
        f = self.f

        def row(r, c0):
            return np.array([f * r[0] + c0 * fwd[0], f * r[1] + c0 * fwd[1],
                             -f * float(r @ Cw) - c0 * float(fwd @ Cw)])

        H = np.vstack([row(right, u0), row(down, v0),
                       np.array([fwd[0], fwd[1], -float(fwd @ Cw)])])
        return H

    def params(self) -> np.ndarray:
        return np.array([self.cx, self.cy, self.h, self.yaw, self.tilt, self.f,
                         self.roll, self.pu, self.pv])

    @staticmethod
    def from_params(p, width: int, height: int) -> "Camera":
        p = np.asarray(p, dtype=float)
        return Camera(float(p[0]), float(p[1]), float(p[2]), float(p[3]),
                      float(p[4]), float(p[5]), float(p[6]), width, height,
                      float(p[7]) if len(p) > 7 else -1.0,
                      float(p[8]) if len(p) > 8 else -1.0)


# ------------------------------------------------------- white-line extraction
def green_mask(bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (30, 45, 35), (95, 255, 255))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    return m


def white_line_points(bgr: np.ndarray, gmask: np.ndarray, max_pts: int = 900,
                      roi_dilate: int = 18) -> np.ndarray:
    """Pixels belonging to the painted pitch markings.

    Painted lines are thin and much brighter than the grass immediately around
    them. Mowing stripes are also bright but they are wide, so a difference
    against a large median filter removes the stripes and keeps the lines. This
    matters: feeding stripe pixels to the camera fit pulls the whole homography
    off the pitch.
    """
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bg = cv2.medianBlur(gray, 21)
    thin_bright = cv2.subtract(gray, bg)
    cand = ((thin_bright > 26) & (hsv[:, :, 1] < 95) & (hsv[:, :, 2] > 135))
    roi = cv2.dilate(gmask, np.ones((roi_dilate, roi_dilate), np.uint8))
    cand = cand & (roi > 0)
    cand = cand.astype(np.uint8) * 255
    cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    ys, xs = np.nonzero(cand)
    if len(xs) == 0:
        return np.zeros((0, 2), np.float32)
    if len(xs) > max_pts:
        idx = np.random.default_rng(0).choice(len(xs), max_pts, replace=False)
        xs, ys = xs[idx], ys[idx]
    return np.stack([xs, ys], axis=1).astype(np.float32)


# ------------------------------------------------------------------- fitting
class CameraFitter:
    """Fits a Camera so the projected pitch template lands on the white lines.

    Scoring is inlier-count based, not mean-distance based. A mean distance is
    easy to game: a camera that projects a tiny pitch somewhere in the frame
    still scores "close" for every white pixel. Counting how many white pixels
    sit within a few pixels of a projected line, and how much of the visible
    template is actually supported by white pixels, is much harder to game.
    """

    INLIER_PX = 4.0
    SUPPORT_PX = 6.0

    def __init__(self, width: int, height: int, camera_height: float = 18.0):
        self.width = width
        self.height = height
        self.camera_height = camera_height
        self._tmpl_small = _TEMPLATE_ALL[::4]

    # -- scoring ------------------------------------------------------------
    def score_camera(self, cam: Camera, white_pts: np.ndarray,
                     white_tree: cKDTree | None = None,
                     tol: float | None = None, support: float | None = None,
                     template: np.ndarray | None = None) -> dict:
        tol = self.INLIER_PX if tol is None else tol
        support = self.SUPPORT_PX if support is None else support
        tpl = _TEMPLATE_ALL if template is None else template
        uv = cam.project(tpl)
        ok = (~np.isnan(uv[:, 0]) &
              (uv[:, 0] > -20) & (uv[:, 0] < self.width + 20) &
              (uv[:, 1] > -20) & (uv[:, 1] < self.height + 20))
        uv_in = uv[ok]
        if len(uv_in) < 25 or len(white_pts) < 30:
            return {"inlier_ratio": 0.0, "coverage": 0.0, "med_d": 999.0, "score": 0.0}
        tree = cKDTree(uv_in)
        d = tree.query(white_pts, k=1)[0]
        inlier_ratio = float((d < tol).mean())
        wt = white_tree if white_tree is not None else cKDTree(white_pts)
        d2 = wt.query(uv_in, k=1)[0]
        coverage = float((d2 < support).mean())
        med_d = float(np.median(d))
        score = 0.62 * inlier_ratio + 0.38 * coverage
        return {"inlier_ratio": inlier_ratio, "coverage": coverage,
                "med_d": med_d, "score": score}

    def _fixed_residuals(self, p, white_subset):
        cam = Camera.from_params(p, self.width, self.height)
        uv = cam.project(_TEMPLATE_ALL)
        uv = uv[~np.isnan(uv[:, 0])]
        if len(uv) < 25:
            return np.full(len(white_subset), 60.0)
        return np.minimum(cKDTree(uv).query(white_subset, k=1)[0], 60.0)

    # -- public -------------------------------------------------------------
    LO = np.array([-115.0, -115.0, 4.5, -math.pi, 0.02, 330.0, -0.30, -200.0, -150.0])
    HI = np.array([115.0, 115.0, 43.0, math.pi, 1.20, 3200.0, 0.30, 1300.0, 750.0])

    def _pattern_search(self, p0, white_pts, white_tree, tol: float = 11.0,
                        rounds: int = 5, max_iter: int = 6):
        """Coordinate pattern search: hill-climb the inlier score.

        least_squares needs a start inside the right basin; from a random start
        it slides into nonsense. A pattern search on the score itself finds the
        basin first, then least_squares polishes inside it.
        """
        p = np.clip(np.asarray(p0, float), self.LO + 1e-6, self.HI - 1e-6)
        steps = np.array([9.0, 9.0, 3.5, 0.16, 0.09, 260.0, 0.04, 90.0, 60.0])
        best = self.score_camera(Camera.from_params(p, self.width, self.height),
                                 white_pts, white_tree, tol=tol)["score"]
        for _ in range(rounds):
            for _it in range(max_iter):
                improved = False
                for i in range(9):
                    for sgn in (1.0, -1.0):
                        q = p.copy()
                        q[i] = float(np.clip(q[i] + sgn * steps[i],
                                             self.LO[i] + 1e-6, self.HI[i] - 1e-6))
                        sc = self.score_camera(
                            Camera.from_params(q, self.width, self.height),
                            white_pts, white_tree, tol=tol)["score"]
                        if sc > best + 1e-4:
                            p, best, improved = q, sc, True
                if not improved:
                    break
            steps = steps * 0.55
        return p, best

    def fit(self, white_pts: np.ndarray, init: Camera | None = None,
            coarse: bool = True) -> tuple[Camera | None, float]:
        if len(white_pts) < 50:
            return None, 0.0
        white_tree = cKDTree(white_pts)
        starts: list[np.ndarray] = []
        if init is not None:
            starts.append(init.params().copy())
        if coarse:
            starts.extend(self._random_candidates(white_pts))
        if not starts:
            return None, 0.0

        polished: list[tuple[float, np.ndarray]] = []
        for p0 in starts[:40]:
            p, sc = self._pattern_search(p0, white_pts, white_tree)
            polished.append((sc, p))
        polished.sort(key=lambda t: -t[0])

        best_cam, best_sc = None, None
        for sc0, p0 in polished[:8]:
            if sc0 < 0.15:
                continue
            cam0 = Camera.from_params(p0, self.width, self.height)
            uv = cam0.project(_TEMPLATE_ALL)
            uv = uv[~np.isnan(uv[:, 0])]
            if len(uv) < 25:
                continue
            d = cKDTree(uv).query(white_pts, k=1)[0]
            sub = white_pts[d < 14.0]
            if len(sub) < 40:
                continue
            try:
                res = least_squares(self._fixed_residuals, p0, args=(sub,),
                                    bounds=(self.LO, self.HI), loss="soft_l1",
                                    f_scale=3.0, max_nfev=100, xtol=1e-8)
            except Exception:
                continue
            cam = Camera.from_params(res.x, self.width, self.height)
            sc = self.score_camera(cam, white_pts, white_tree)
            if best_sc is None or sc["score"] > best_sc["score"]:
                best_cam, best_sc = cam, sc
        if best_cam is None or best_sc is None or best_sc["score"] < 0.35:
            return None, 0.0
        return best_cam, float(best_sc["score"])

    def _random_candidates(self, white_pts, n: int = 20000, seed: int = 0,
                           keep: int = 40) -> list[np.ndarray]:
        """Random multi-start over the whole plausible camera box.

        A broadcast camera can be anywhere: behind a goal, high in the stand,
        tight on the far side. Rather than guess a grid, sample the box, score
        every sample cheaply with a generous tolerance, and keep the best few
        for least-squares refinement. Deterministic (fixed seed) so runs repeat.
        """
        rng = np.random.default_rng(seed)
        sub = white_pts[:: max(1, len(white_pts) // 300)]
        sub_tree = cKDTree(sub)
        tpl = self._tmpl_small
        scored: list[tuple[float, np.ndarray]] = []
        for _ in range(n):
            cam = Camera(
                cx=float(rng.uniform(-115, 115)),
                cy=float(rng.uniform(-115, 115)),
                h=float(rng.uniform(5.0, 42.0)),
                yaw=float(rng.uniform(-math.pi, math.pi)),
                tilt=float(rng.uniform(math.radians(1.5), math.radians(45.0))),
                f=float(rng.uniform(350.0, 3000.0)),
                roll=float(rng.uniform(-0.12, 0.12)),
                width=self.width, height=self.height,
                u0=float(rng.uniform(-150.0, 1200.0)),
                v0=float(rng.uniform(-120.0, 700.0)),
            )
            sc = self.score_camera(cam, sub, sub_tree, tol=13.0, support=16.0,
                                   template=tpl)
            if sc["score"] > 0.18:
                scored.append((sc["score"], cam.params()))
        scored.sort(key=lambda t: -t[0])
        return [p for _, p in scored[:keep]]


# ------------------------------------------------------- homography utilities
def homography_to_pitch(cam: Camera) -> np.ndarray:
    """3x3 image -> pitch-metres homography."""
    return np.linalg.inv(cam.homography())


def apply_h(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(pts, H).reshape(-1, 2)


def pixel_to_pitch(H_img2pitch: np.ndarray, uv: np.ndarray) -> np.ndarray:
    return apply_h(H_img2pitch, uv)


def pitch_to_pixel(H_img2pitch: np.ndarray, xy_m: np.ndarray) -> np.ndarray:
    return apply_h(np.linalg.inv(H_img2pitch), xy_m)


def interframe_homography(prev_gray: np.ndarray, gray: np.ndarray,
                          mask: np.ndarray | None = None) -> np.ndarray | None:
    """Homography mapping points of `gray` back into `prev_gray` coordinates."""
    orb = cv2.ORB_create(1500, scaleFactor=1.2, nlevels=6)
    m = mask if mask is not None else np.full(prev_gray.shape, 255, np.uint8)
    k1, d1 = orb.detectAndCompute(prev_gray, m)
    k2, d2 = orb.detectAndCompute(gray, m)
    if d1 is None or d2 is None or len(k1) < 12 or len(k2) < 12:
        return None
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(d1, d2)
    if len(matches) < 12:
        return None
    matches = sorted(matches, key=lambda mm: mm.distance)[:400]
    src = np.float32([k2[mm.trainIdx].pt for mm in matches]).reshape(-1, 1, 2)
    dst = np.float32([k1[mm.queryIdx].pt for mm in matches]).reshape(-1, 1, 2)
    H, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 3.0, maxIters=2000)
    if H is None or inliers is None or int(inliers.sum()) < 10:
        return None
    return H


def reprojection_error_m(H_img2pitch: np.ndarray, white_pts: np.ndarray) -> float:
    """Median distance (metres) from detected white pixels to the nearest
    projected template point. A rough but honest per-frame quality number."""
    if len(white_pts) == 0:
        return float("inf")
    try:
        uv = pitch_to_pixel(H_img2pitch, _TEMPLATE_ALL)
    except np.linalg.LinAlgError:
        return float("inf")
    uv = uv[~np.isnan(uv[:, 0])]
    inside = ((uv[:, 0] > 0) & (uv[:, 0] < 4000) & (uv[:, 1] > 0) & (uv[:, 1] < 4000))
    uv = uv[inside]
    if len(uv) < 20:
        return float("inf")
    d = cKDTree(uv).query(white_pts, k=1)[0]
    H_p2i = np.linalg.inv(H_img2pitch)
    # pixels per metre near the image centre
    p0 = pixel_to_pitch(H_img2pitch, np.array([[512.0, 288.0]]))[0]
    p1 = pixel_to_pitch(H_img2pitch, np.array([[532.0, 288.0]]))[0]
    ppm = 20.0 / max(np.linalg.norm(p1 - p0), 1e-6)
    return float(np.median(d) / max(ppm, 1e-6))


def draw_pitch_template(frame: np.ndarray, H_img2pitch: np.ndarray,
                        colour=(255, 0, 255), thickness: int = 2) -> np.ndarray:
    out = frame.copy()
    for line in _TEMPLATE:
        uv = pitch_to_pixel(H_img2pitch, line)
        if np.isnan(uv).any():
            continue
        pts = uv.astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(out, [pts], False, colour, thickness, cv2.LINE_AA)
    return out
