"""Live analysis server: one page with a screen-share button and a file upload.

This is the part a person can actually press. Two ways in, both feeding the same
pipeline:

  * Share screen - the browser captures a tab or window (getDisplayMedia), sends
    frames over a WebSocket, and gets back the *annotated* frame (boxes, ids,
    ball, pitch minimap) plus the events as they are inferred. He watches his own
    match with the overlay drawn on it, not a drawn pitch.
  * Upload a video - a file is analysed in the background; the page polls
    progress and then plays the annotated video with the numbers beside it.

Run:
    uvicorn pitchvision.live_server:app --host 0.0.0.0 --port 8000

What is realistic without a GPU: the pipeline costs 0.15-0.25 s per analysed
frame on one CPU core, so live analysis samples 3-5 frames per second and the
event stream trails the broadcast by a couple of seconds. The page shows the
measured latency of the last frame rather than a claim.
"""
from __future__ import annotations

import asyncio
import base64
import json
import threading
import time
import uuid
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from . import config as C
from . import i18n
from .events import FrameObservation
from .frames import TacticalFilter
from .overlay import draw_frame
from .pipeline import VisionPipeline

app = FastAPI(title="pitchvision live")
WEB = Path(__file__).resolve().parent.parent / "web"
WORK = Path("/tmp/pitchvision_live")
WORK.mkdir(parents=True, exist_ok=True)

JOBS: dict[str, dict] = {}


# --------------------------------------------------------------------- pages
@app.get("/", response_class=HTMLResponse)
def index():
    return (WEB / "live.html").read_text(encoding="utf-8")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/strings")
def api_strings():
    """The one strings table the page renders from, both languages at once."""
    return i18n.payload()


# ------------------------------------------------------------- synthetic demo
DEMO = WEB / "demo"


@app.get("/demo/manifest")
def demo_manifest():
    path = DEMO / "manifest.json"
    if not path.exists():
        return JSONResponse({"error": "demo not built"}, status_code=404)
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


@app.get("/demo/events")
def demo_events():
    path = DEMO / "events.json"
    if not path.exists():
        return JSONResponse({"error": "demo not built"}, status_code=404)
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


@app.get("/demo/video")
def demo_video():
    path = DEMO / "match.mp4"
    if not path.exists():
        return JSONResponse({"error": "demo not built"}, status_code=404)
    return FileResponse(path, media_type="video/mp4")


# ---------------------------------------------------------------- screen share
@app.websocket("/ws/live")
async def live(ws: WebSocket):
    await ws.accept()
    cfg = C.PipelineConfig(fps=4.0, imgsz=512)
    pipe = VisionPipeline(cfg)
    clock = 0.0
    frames = 0
    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            data = msg.get("bytes")
            if data is None:
                continue
            frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                continue
            t0 = time.time()
            frames += 1
            clock += 1.0 / cfg.fps
            q = pipe.filter.score(frame, t=t_clock if (t_clock := clock) else clock)
            region = cv2.dilate(cv2.inRange(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV),
                                            (30, 45, 35), (95, 255, 255)),
                                np.ones((25, 25), np.uint8))
            players, yolo_balls = pipe.detector.detect(frame, region)
            roi = None
            if pipe.ball.last is not None and pipe.ball.last.uv is not None:
                roi = (pipe.ball.last.uv[0], pipe.ball.last.uv[1], 55.0)
            blobs = pipe.blobs.detect(frame, region, players, roi=roi)
            cands = yolo_balls + blobs
            if pipe.H is not None and cands:
                cands = pipe._filter_ball_candidates(cands, players)
            pipe.teams.observe(frame, players)
            if not pipe.teams.model.ready and frames % 25 == 0:
                pipe.teams.fit()
            if pipe.H is None and q.tactical and frames % 12 == 0:
                feet = np.array([[(d.xyxy[0] + d.xyxy[2]) / 2.0, d.xyxy[3]]
                                 for d in players], float) if players else None
                pipe._try_anchor(frame, clock, player_uv=feet)
            elif pipe.H is not None:
                pipe._propagate(frame)
            tracks = pipe.tracker.update(players, frame=frame) if q.tactical else []
            labels = pipe.teams.assign(frame, players,
                                       [t.track_id for t in tracks]) if tracks else []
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
            obs = FrameObservation(t=clock, ball_xy=st.xy if st else None,
                                   ball_uv=st.uv if st else None,
                                   ball_interpolated=st.interpolated if st else False,
                                   players=obs_players,
                                   homography_ok=pipe.H is not None)
            events = pipe.events.push(obs) if q.tactical else []
            if q.tactical:
                shot = pipe.events.detect_shot(obs, pipe.ball.speed_mps())
                if shot is not None:
                    events.append(shot)

            vis = draw_frame(frame, tracks, labels, pipe.H, st, events, q, clock, cfg)
            ok, buf = cv2.imencode(".jpg", vis, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
            payload = {
                "type": "frame",
                "clock": round(clock, 2),
                "latency_ms": round((time.time() - t0) * 1000, 1),
                "calibrated": pipe.H is not None,
                "players": len(tracks),
                "tactical": q.tactical,
                "replay": q.replay,
                "ball_speed_mps": round(pipe.ball.speed_mps(), 1),
                "frame": (base64.b64encode(buf.tobytes()).decode() if ok else None),
                "events": [{"kind": e.kind, "t": round(e.t, 2),
                            "confidence": round(e.confidence, 3), "team": e.team}
                           for e in events],
            }
            await ws.send_text(json.dumps(payload))
    except WebSocketDisconnect:
        pass
    except Exception as exc:                      # never leave the page hanging
        try:
            await ws.send_text(json.dumps({"type": "error", "message": str(exc)}))
        except Exception:
            pass


# ------------------------------------------------------------------- upload
def _run_job(job_id: str, path: Path, cfg: C.PipelineConfig):
    job = JOBS[job_id]
    try:
        pipe = VisionPipeline(cfg)
        out_video = WORK / f"{job_id}_annotated.mp4"
        summary = pipe.run(f"file:{path}", out_video=out_video)
        job.update({
            "status": "done",
            "video": str(out_video),
            "events": summary.events,
            "stats": summary.diagnostics.get("stats"),
            "frames": summary.frames,
            "calibrated_frames": summary.calibrated_frames,
            "timing": summary.diagnostics.get("timing"),
            "calibration": summary.diagnostics.get("calibration"),
            "calibration_checks": summary.diagnostics.get("calibration_checks"),
        })
    except Exception as exc:
        job.update({"status": "error", "message": str(exc)})


def _probe_seconds(path: Path) -> float | None:
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
        if fps <= 1.0 or n <= 0:
            return None
        return float(n / fps)
    finally:
        cap.release()


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    """Accept a video only inside the limits the page prints.

    A refusal comes back as a reason key plus its numbers, so the page shows the
    same sentence in the user's language instead of a silent failure.
    """
    raw = await file.read()
    if not raw:
        return JSONResponse({"reason_key": "reject.empty"}, status_code=400)
    mb = len(raw) / (1024 * 1024)
    if mb > i18n.MAX_UPLOAD_MB:
        return JSONResponse({"reason_key": "reject.size",
                             "detail": {"mb": round(mb), "limit": i18n.MAX_UPLOAD_MB}},
                            status_code=400)
    job_id = uuid.uuid4().hex[:10]
    dest = WORK / f"{job_id}_{file.filename or 'upload.mp4'}"
    dest.write_bytes(raw)
    seconds = _probe_seconds(dest)
    if seconds is None:
        dest.unlink(missing_ok=True)
        return JSONResponse({"reason_key": "reject.format"}, status_code=400)
    if seconds > i18n.MAX_UPLOAD_SECONDS:
        dest.unlink(missing_ok=True)
        return JSONResponse({"reason_key": "reject.duration",
                             "detail": {"mins": round(seconds / 60.0, 1),
                                        "limit": i18n.MAX_UPLOAD_SECONDS // 60}},
                            status_code=400)
    JOBS[job_id] = {"status": "running", "name": file.filename, "started": time.time(),
                    "seconds": round(seconds, 1)}
    cfg = C.PipelineConfig(fps=4.0, imgsz=512)
    threading.Thread(target=_run_job, args=(job_id, dest, cfg), daemon=True).start()
    return {"job_id": job_id}


@app.get("/job/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        return JSONResponse({"error": "unknown job"}, status_code=404)
    out = {k: v for k, v in job.items() if k != "video"}
    if job.get("status") == "running":
        out["elapsed_s"] = round(time.time() - job["started"], 1)
    return out


@app.get("/job/{job_id}/video")
def job_video(job_id: str):
    job = JOBS.get(job_id)
    if not job or not job.get("video"):
        return JSONResponse({"error": "no video"}, status_code=404)
    return FileResponse(job["video"], media_type="video/mp4")


@app.get("/samples")
def samples():
    from .inputs import list_samples
    return {"samples": [p.name for p in list_samples()]}
