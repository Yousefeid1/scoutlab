"""التشغيل الثقيل لوحدة الرؤية — اختياري بالكامل.

الصفحة كلها بتشتغل من غير الحزمة دي. لو opencv/ultralytics مش متثبّتين، الدالة
available() بترجّع False والسبب، وده اللي بيخلي الزرار معطّل مع سبب مكتوب بدل ما
يفشل في صمت.

المحرك نفسه (pitchvision) مش جوّه ريبو ScoutLab: بيتثبّت من المشروع اللي جانبنا
أو من requirements-vision.txt، وبيتستورد هنا وقت الحاجة بس.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import shutil
import threading
import time
import uuid
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parent / "engine"


def _ensure_engine() -> None:
    """المحرك مرفق جوّه الوحدة (scoutlab/vision/engine/pitchvision)."""
    if importlib.util.find_spec("pitchvision") is not None:
        return
    if str(ENGINE_ROOT) not in sys.path:
        sys.path.insert(0, str(ENGINE_ROOT))


WORK = Path("/tmp/scoutlab_vision")
WORK.mkdir(parents=True, exist_ok=True)

HEAVY = ("cv2", "numpy", "onnxruntime")
RETENTION_S = int(os.environ.get("SCOUTLAB_RETENTION_MINUTES", "30")) * 60
JOBS: dict[str, dict] = {}


def available() -> tuple[bool, str]:
    """هل نقدر نشغّل التحليل على الجهاز ده؟"""
    _ensure_engine()
    missing = [m for m in HEAVY if importlib.util.find_spec(m) is None]
    if missing:
        return False, "missing: " + ", ".join(missing)
    if importlib.util.find_spec("pitchvision") is None:
        return False, "missing: pitchvision (the vision engine package)"
    return True, ""


def _pipeline(fps: float | None = None):
    """المحرك: torch افتراضيًا، أو ONNX لو SCOUTLAB_VISION_WEIGHTS بيشاور على ملف .onnx.

    ONNX هو اللي بيخلي المحرك يدخل في 512 ميجا رام: torch لوحده ~470 ميجا،
    وonnxruntime ~300 ميجا على نفس المقطع.
    """
    _ensure_engine()
    from pitchvision import config as C
    from pitchvision.pipeline import VisionPipeline
    weights = os.environ.get("SCOUTLAB_VISION_WEIGHTS")
    if not weights:
        default_onnx = Path(__file__).resolve().parent.parent.parent / "models" / "vision" / "yolov8n512.onnx"
        if default_onnx.exists():
            weights = str(default_onnx)
    imgsz = int(os.environ.get("SCOUTLAB_VISION_IMGSZ", "512"))
    kwargs = {"imgsz": imgsz}
    if weights:
        kwargs["weights"] = weights
    if fps is None:
        fps = float(os.environ.get("SCOUTLAB_VISION_FPS", "1"))
    return VisionPipeline(C.PipelineConfig(fps=fps, **kwargs))


def probe_seconds(path: Path) -> float | None:
    import cv2
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
        if fps <= 1.0 or n <= 0:
            return None
        return float(n / fps)
    finally:
        cap.release()


def purge(retention_s: int | None = None) -> None:
    """مفيش تخزين دائم: أي رفع جديد بيمسح اللي قبله، وأي ملف أقدم من المدة بيتمسح."""
    if not WORK.exists():
        WORK.mkdir(parents=True, exist_ok=True)
        return
    limit = RETENTION_S if retention_s is None else retention_s
    now = time.time()
    for p in WORK.iterdir():
        try:
            if p.stat().st_mtime < now - limit:
                p.unlink(missing_ok=True)
        except OSError:
            pass


def purge_all() -> None:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)


def running_job():
    """أول مهمة شغالة دلوقتي، أو None. السيرفر المجاني ميقدرش يشغّل اتنين."""
    for jid, job in JOBS.items():
        if job.get("status") == "running":
            return jid, job
    return None


def start_job(path: Path, name: str) -> str:
    purge()                           # بيمسح القديم بس، مش الملف الجديد
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {"status": "running", "name": name, "started": time.time()}
    threading.Thread(target=_run, args=(job_id, path), daemon=True).start()
    return job_id


def _run(job_id: str, path: Path) -> None:
    job = JOBS[job_id]
    try:
        pipe = _pipeline()
        out_video = WORK / f"{job_id}_annotated.mp4"
        summary = pipe.run(f"file:{path}", out_video=out_video)
        job.update({
            "status": "done", "video": str(out_video),
            "events": summary.events,
            "stats": summary.diagnostics.get("stats"),
            "frames": summary.frames,
            "calibrated_frames": summary.calibrated_frames,
            "timing": summary.diagnostics.get("timing"),
        })
    except Exception as exc:                       # noqa: BLE001
        job.update({"status": "error", "message": str(exc)})


class LiveSession:
    """خطوة واحدة على كل إطار جاي من الشاشة. نفس مسار التحليل، بس إطار بإطار."""

    def __init__(self) -> None:
        import cv2  # noqa: F401
        import numpy as np  # noqa: F401
        # نفس مسار الرفع بالظبط: ONNX لو الوزن متسجّل، عشان مشاركة الشاشة متطلبش torch
        self.pipe = _pipeline(fps=4.0)
        self.cfg = self.pipe.cfg
        self.clock = 0.0
        self.frames = 0
        self.last_used = 0.0

    def step(self, frame):
        import cv2
        import numpy as np
        from pitchvision.events import FrameObservation
        from pitchvision.overlay import draw_frame

        t0 = time.time()
        self.frames += 1
        self.last_used = t0
        self.clock += 1.0 / self.cfg.fps
        pipe, clock = self.pipe, self.clock
        q = pipe.filter.score(frame, t=clock)
        region = cv2.dilate(cv2.inRange(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV),
                                        (30, 45, 35), (95, 255, 255)),
                            np.ones((25, 25), np.uint8))
        players, yolo_balls = pipe.detector.detect(frame, region)
        roi = None
        if pipe.ball.last is not None and pipe.ball.last.uv is not None:
            roi = (pipe.ball.last.uv[0], pipe.ball.last.uv[1], 55.0)
        cands = yolo_balls + pipe.blobs.detect(frame, region, players, roi=roi)
        if pipe.H is not None and cands:
            cands = pipe._filter_ball_candidates(cands, players)
        pipe.teams.observe(frame, players)
        if not pipe.teams.model.ready and self.frames % 25 == 0:
            pipe.teams.fit()
        if pipe.H is None and q.tactical and self.frames % 12 == 0:
            feet = np.array([[(d.xyxy[0] + d.xyxy[2]) / 2.0, d.xyxy[3]]
                             for d in players], float) if players else None
            pipe._try_anchor(frame, clock, player_uv=feet)
        elif pipe.H is not None:
            pipe._propagate(frame)
        tracks = pipe.tracker.update(players, frame=frame) if q.tactical else []
        labels = pipe.teams.assign(frame, players, [t.track_id for t in tracks]) if tracks else []
        pipe.ball.update(clock, cands, pipe.H)
        obs_players = []
        if pipe.H is not None:
            from pitchvision.pitch import pixel_to_pitch
            for tk, team in zip(tracks, labels):
                foot = ((tk.xyxy[0] + tk.xyxy[2]) / 2.0, tk.xyxy[3])
                xy = pixel_to_pitch(pipe.H, np.array([foot]))[0]
                obs_players.append({"track_id": tk.track_id, "team": team,
                                    "xy": (float(xy[0]), float(xy[1]))})
        st = pipe.ball.last
        obs = FrameObservation(t=clock, ball_xy=st.xy if st else None,
                               ball_uv=st.uv if st else None,
                               ball_interpolated=st.interpolated if st else False,
                               players=obs_players, homography_ok=pipe.H is not None)
        events = pipe.events.push(obs) if q.tactical else []
        if q.tactical:
            shot = pipe.events.detect_shot(obs, pipe.ball.speed_mps())
            if shot is not None:
                events.append(shot)
        vis = draw_frame(frame, tracks, labels, pipe.H, st, events, q, clock, self.cfg)
        ok, buf = cv2.imencode(".jpg", vis, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
        return {
            "jpeg": buf.tobytes() if ok else None,
            "latency_ms": round((time.time() - t0) * 1000, 1),
            "calibrated": pipe.H is not None,
            "players": len(tracks),
            "tactical": q.tactical,
            "ball_speed_mps": round(pipe.ball.speed_mps(), 1),
            "events": [{"kind": e.kind, "t": round(e.t, 2),
                        "confidence": round(e.confidence, 3)} for e in events],
        }
