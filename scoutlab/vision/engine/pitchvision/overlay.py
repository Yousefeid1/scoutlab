"""Drawing: the annotated video you can actually look at and check.

Two things go on the frame:
  * what the pipeline thinks it sees - player boxes coloured by team, track ids,
    the ball, its recent path
  * where that is on the real pitch - a small minimap with the pitch drawn to
    scale and every tracked player placed by their real coordinates

The minimap is the honest part of the picture: if the homography is wrong, the
dots scatter outside the pitch or bunch on one line, and you can see it.
"""
from __future__ import annotations

import cv2
import numpy as np

from . import config as C
from .frames import FrameQuality


def _team_colour(team: int):
    if team == 0:
        return C.COLOUR_TEAM_A
    if team == 1:
        return C.COLOUR_TEAM_B
    return C.COLOUR_UNKNOWN


def draw_minimap(frame: np.ndarray, players: list[dict], ball_xy, size=(260, 170)):
    h, w = frame.shape[:2]
    mw, mh = size
    x0, y0 = w - mw - 12, h - mh - 12
    panel = frame[y0:y0 + mh, x0:x0 + mw]
    panel[:] = (panel * 0.25 + np.array([30, 45, 30]) * 0.75).astype(np.uint8)

    def to_px(x_m, y_m):
        px = x0 + int((x_m + C.PITCH_LENGTH_M / 2) / C.PITCH_LENGTH_M * (mw - 16)) + 8
        py = y0 + int((C.PITCH_WIDTH_M / 2 - y_m) / C.PITCH_WIDTH_M * (mh - 12)) + 6
        return px, py

    cv2.rectangle(frame, (x0 + 8, y0 + 6), (x0 + mw - 8, y0 + mh - 6), (200, 220, 200), 1)
    cv2.line(frame, to_px(0, -34), to_px(0, 34), (200, 220, 200), 1)
    cv2.circle(frame, to_px(0, 0), 6, (200, 220, 200), 1)
    for p in players:
        if p.get("xy") is None:
            continue
        px, py = to_px(*p["xy"])
        if x0 < px < x0 + mw and y0 < py < y0 + mh:
            cv2.circle(frame, (px, py), 3, _team_colour(p.get("team", -1)), -1)
    if ball_xy is not None:
        px, py = to_px(*ball_xy)
        if x0 < px < x0 + mw and y0 < py < y0 + mh:
            cv2.circle(frame, (px, py), 3, C.COLOUR_BALL, -1)
    cv2.putText(frame, "pitch coords", (x0 + 10, y0 + mh - 2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.35, (180, 200, 180), 1, cv2.LINE_AA)


def draw_frame(frame: np.ndarray, tracks, team_labels, H, ball_state,
               events, quality: FrameQuality, t: float, cfg) -> np.ndarray:
    vis = frame.copy()
    h, w = vis.shape[:2]

    # players
    for tk, team in zip(tracks, team_labels):
        x1, y1, x2, y2 = [int(v) for v in tk.xyxy]
        col = _team_colour(team)
        cv2.rectangle(vis, (x1, y1), (x2, y2), col, 2)
        cv2.putText(vis, f"{tk.track_id}", (x1, max(10, y1 - 3)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, col, 1, cv2.LINE_AA)

    # ball
    if ball_state is not None and ball_state.uv is not None:
        bx, by = int(ball_state.uv[0]), int(ball_state.uv[1])
        col = C.COLOUR_BALL if not ball_state.interpolated else (140, 140, 0)
        cv2.circle(vis, (bx, by), 7, col, 2)
        cv2.circle(vis, (bx, by), 2, col, -1)

    # header
    status = "tactical" if quality.tactical else f"skip: {quality.reason}"
    cal = "pitch: OK" if H is not None else "pitch: no calibration"
    cv2.rectangle(vis, (0, 0), (w, 26), (20, 20, 20), -1)
    cv2.putText(vis, f"t={t:6.1f}s  {cal}  players={len(tracks)}  {status}",
                (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (240, 240, 240), 1, cv2.LINE_AA)

    # latest event banner
    if events:
        ev = events[-1]
        label = f"{ev.kind}  conf {ev.confidence:.2f}  team {ev.team}"
        cv2.rectangle(vis, (0, h - 30), (min(w, 420), h), (20, 20, 20), -1)
        cv2.putText(vis, label, (8, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (90, 230, 90), 1, cv2.LINE_AA)

    if cfg.draw_minimap:
        players_px = []
        if H is not None:
            from .pitch import pixel_to_pitch
            for tk, team in zip(tracks, team_labels):
                foot = np.array([[(tk.xyxy[0] + tk.xyxy[2]) / 2.0, tk.xyxy[3]]])
                xy = pixel_to_pitch(H, foot)[0]
                players_px.append({"xy": (float(xy[0]), float(xy[1])), "team": team})
        ball_xy = ball_state.xy if ball_state is not None else None
        draw_minimap(vis, players_px, ball_xy)
    return vis
