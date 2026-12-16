"""Live mode: the browser shares its screen, this analyses it, events come back.

Run:
    uvicorn pitchvision.server:app --host 0.0.0.0 --port 8000
Then open http://localhost:8000/ and press "Share screen", picking the tab or
window playing the match.

How it works
------------
The browser captures the screen with getDisplayMedia, draws frames to a canvas,
encodes them as JPEG and sends them over a WebSocket as binary messages. The
server keeps one pipeline per connection, feeds each frame in, and sends back
whatever the pipeline inferred for that frame: the events (with confidence) and
a small status object.

What is realistic without a GPU
-------------------------------
The pipeline costs roughly 0.25-0.6 s per frame on one CPU core depending on
resolution and model size, so live analysis of a full 1080p screen at 25 fps is
not possible. What is possible is sampling: send 2-5 frames per second, which is
enough for passes and shots (a pass lasts about a second) and keeps the event
stream a couple of seconds behind the broadcast. The page throttles the send
rate itself and shows the measured end-to-end lag, so the number on screen is
real rather than claimed.

The client downsizes frames to at most 960 px wide before sending, which keeps
the per-frame cost down and is close to the resolution the model was tuned on.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from . import config as C
from .events import FrameObservation
from .pipeline import VisionPipeline

app = FastAPI(title="pitchvision live analysis")
WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# one pipeline per websocket; created lazily so import stays cheap
SESSIONS: dict[str, dict] = {}


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "capture.html")


@app.get("/health")
def health():
    return {"ok": True, "fps_target": 5.0}


def _decode(buf: bytes) -> np.ndarray | None:
    arr = np.frombuffer(buf, np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


@app.websocket("/ws/screen")
async def screen(ws: WebSocket):
    await ws.accept()
    cfg = C.PipelineConfig(fps=5.0, imgsz=800)
    pipe = VisionPipeline(cfg)
    session_id = str(id(ws))
    SESSIONS[session_id] = {"started": time.time(), "frames": 0}
    clock = 0.0
    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                frame = _decode(msg["bytes"])
                if frame is None:
                    continue
                t0 = time.time()
                clock += 1.0 / cfg.fps
                SESSIONS[session_id]["frames"] += 1

                # the same stages as the file pipeline, one frame at a time
                region = cv2.dilate(cv2.inRange(
                    cv2.cvtColor(frame, cv2.COLOR_BGR2HSV),
                    (30, 45, 35), (95, 255, 255)), np.ones((25, 25), np.uint8))
                q = pipe.filter.score(frame)
                players, yolo_balls = pipe.detector.detect(frame, region)
                blobs = pipe.blobs.detect(frame, region, players)
                cands = yolo_balls + blobs
                if pipe.H is not None and cands:
                    cands = pipe._filter_ball_candidates(cands, players)
                pipe.teams.observe(frame, players)
                if not pipe.teams.model.ready and SESSIONS[session_id]["frames"] % 25 == 0:
                    pipe.teams.fit()
                if pipe.H is None and q.tactical:
                    pipe._try_anchor(frame, clock)
                elif pipe.H is not None:
                    pipe._propagate(frame)
                tracks = pipe.tracker.update(players) if q.tactical else []
                labels = pipe.teams.assign(frame, players,
                                           [tk.track_id for tk in tracks]) if tracks else []
                pipe.ball.update(clock, cands, pipe.H)
                obs_players = []
                if pipe.H is not None:
                    from .pitch import pixel_to_pitch
                    for tk, team in zip(tracks, labels):
                        foot = ((tk.xyxy[0] + tk.xyxy[2]) / 2.0, tk.xyxy[3])
                        xy = pixel_to_pitch(pipe.H, np.array([foot]))[0]
                        obs_players.append({"track_id": tk.track_id, "team": team,
                                            "xy": (float(xy[0]), float(xy[1]))})
                st = pipe.ball.last
                obs = FrameObservation(t=clock,
                                       ball_xy=st.xy if st else None,
                                       ball_uv=st.uv if st else None,
                                       ball_interpolated=st.interpolated if st else False,
                                       players=obs_players,
                                       homography_ok=pipe.H is not None)
                events = pipe.events.push(obs) if q.tactical else []
                if q.tactical:
                    shot = pipe.events.detect_shot(obs, pipe.ball.speed_mps())
                    if shot is not None:
                        events.append(shot)

                await ws.send_text(json.dumps({
                    "type": "frame",
                    "clock": round(clock, 2),
                    "latency_ms": round((time.time() - t0) * 1000, 1),
                    "calibrated": pipe.H is not None,
                    "players": len(tracks),
                    "tactical": q.tactical,
                    "ball": None if not st or st.uv is None else
                            [round(st.uv[0]), round(st.uv[1])],
                    "events": [{"kind": e.kind, "t": round(e.t, 2),
                                "confidence": round(e.confidence, 3),
                                "team": e.team,
                                "location": [round(v, 1) for v in e.location_sb]}
                               for e in events],
                }))
            else:
                # a text message: commands like {"cmd": "reset"}
                try:
                    cmd = json.loads(msg.get("text") or "{}")
                except json.JSONDecodeError:
                    continue
                if cmd.get("cmd") == "reset":
                    pipe.__init__(cfg)  # type: ignore[misc]
                    clock = 0.0
                    await ws.send_text(json.dumps({"type": "reset_ok"}))
    except WebSocketDisconnect:
        pass
    finally:
        SESSIONS.pop(session_id, None)


@app.get("/sessions")
def sessions():
    return JSONResponse(SESSIONS)
