"""مسارات وحدة الرؤية (Flask blueprint).

كل حاجة هنا تحت سقف واحد: /vision صفحة واحدة فيها التلات أزرار، وجدول نصوص
واحد بيخدم العربي والإنجليزي. مفيش زرار صامت: كل زرار بيقرأ حالته من
/api/vision/status، ولو مش شغال بيقول السبب في الصفحة.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from flask import Blueprint, Response, abort, jsonify, render_template, request, send_file, send_from_directory

from .. import video_source
from . import i18n, live

vision_bp = Blueprint("vision", __name__)

ASSETS = Path(__file__).resolve().parent / "assets"
DEMO_SUMMARY = ASSETS / "demo_summary.json"
DEMO_CLIP = ASSETS / "demo_u17_nzcan.mp4"

# عنوان محرك الرؤية لو شغّال على سيرفر تاني (مثلًا Hugging Face Space).
# فاضي = نفس السيرفر، والسلوك زي ما هو.
ENGINE_URL = os.environ.get("SCOUTLAB_VISION_URL", "").rstrip("/")
ENGINE_KEY = os.environ.get("SCOUTLAB_VISION_KEY", "")   # سر الـSpace المشترك      # CC BY-SA 4.0، المصدر في assets/ATTRIBUTION.md
_SESSIONS: dict[str, object] = {}


def _drop_stale_sessions(window_s: float = 90.0) -> None:
    """أي مشاركة بقالها أكتر من دقيقة ونص مش بتبعت، بنقفلها: خط أنابيب واحد بس على الجهاز."""
    import time as _t
    now = _t.time()
    for sid in [k for k, v in _SESSIONS.items()
                if now - getattr(v, "last_used", 0.0) >= window_s]:
        _SESSIONS.pop(sid, None)


def _share_active(window_s: float = 90.0) -> bool:
    """في مشاركة شاشة بتستخدم المحرك دلوقتي؟"""
    import time as _t
    now = _t.time()
    return any(now - getattr(s, "last_used", 0.0) < window_s for s in _SESSIONS.values())


def _summary() -> dict:
    """أرقام العرض التجريبي المقاسة. مفيش فيديو في الريبو العام، الأرقام بس."""
    if DEMO_SUMMARY.exists():
        return json.loads(DEMO_SUMMARY.read_text(encoding="utf-8"))
    return {}


def _status() -> dict:
    keys = video_source.keys()
    playable_key = None
    for key in keys:
        if video_source.status(key).get("status") == "ready":
            playable_key = key
            break
    heavy, why = live.available()
    remote = bool(ENGINE_URL)
    engine_ok = heavy or remote
    engine_why = why if not engine_ok else ""
    demo_ready = bool(playable_key) or DEMO_CLIP.exists()
    return {
        "controls": {
            "demo": {
                "available": demo_ready,
                "reason_key": None if demo_ready else "why.demo_licence",
                "key": playable_key,
                "clip_url": ("/api/vision/demo_clip" if DEMO_CLIP.exists()
                             else (f"/api/video/file/{playable_key}/" if playable_key else None)),
            },
            "upload": {
                "available": engine_ok,
                "reason_key": None if engine_ok else "why.local",
                "detail": engine_why,
            },
            "share": {
                "available": engine_ok,
                "reason_key": None if engine_ok else "why.local",
                "detail": engine_why,
            },
        },
        "limits": {"max_upload_mb": i18n.MAX_UPLOAD_MB,
                   "max_upload_seconds": i18n.MAX_UPLOAD_SECONDS},
        "local_command": i18n.LOCAL_COMMAND,
        "engine_url": ENGINE_URL,
        "engine": ("remote" if remote else ("local" if heavy else "none")),
        "video_keys": keys,
    }


@vision_bp.get("/vision")
def vision_page():
    return render_template("vision.html", status=_status(), summary=_summary())


@vision_bp.get("/api/vision/strings")
def vision_strings():
    return jsonify(i18n.payload())


@vision_bp.get("/api/vision/status")
def vision_status():
    return jsonify(_status())


@vision_bp.get("/api/vision/demo")
def vision_demo():
    """بيانات العرض التجريبي: الأرقام دايمًا، والفيديو لو المقطع موجود على الجهاز."""
    out = {"numbers": _summary(), "playable": False, "reason_key": "why.demo_licence",
           "events": []}
    keys = video_source.keys()
    key = request.args.get("key") or (keys[0] if keys else None)
    if key and key in keys:
        st = video_source.status(key)
        man = st.get("manifest")
        if man:
            ev = json.loads((video_source.video_dir() / key / man["events"]).read_text(encoding="utf-8"))
            ev = ev.get("events", ev) if isinstance(ev, dict) else ev
            out.update({
                "playable": True, "reason_key": None, "key": key,
                "video_url": f"/api/video/file/{key}/{man['video']}",
                "manifest": man,
                "events": [{"kind": ((e.get("vision") or {}).get("kind")
                                     or (e.get("type") or {}).get("name", "")),
                            "t": e.get("second", 0) + 60 * e.get("minute", 0),
                            "confidence": e.get("confidence", 1.0)} for e in ev],
            })
    return jsonify(out)


@vision_bp.get("/api/vision/still")
def vision_still():
    p = ASSETS / "overlay_still.jpg"
    if not p.exists():
        abort(404)
    return send_file(p, mimetype="image/jpeg")


@vision_bp.get("/api/vision/demo_clip")
def vision_demo_clip():
    """مقطع محلَّل فعلاً بمحرك الرؤية على تصوير مرخّص CC BY-SA 4.0."""
    if not DEMO_CLIP.exists():
        abort(404)
    return send_file(DEMO_CLIP, mimetype="video/mp4", conditional=True)


@vision_bp.post("/api/vision/upload")
def vision_upload():
    if ENGINE_URL:
        return _proxy_upload()
    ok, why = live.available()
    if not ok:
        return jsonify({"reason_key": "why.local", "detail": why}), 503
    busy = live.running_job()
    if busy:
        return jsonify({"reason_key": "busy.job", "detail": {"name": busy[1].get("name", "")}}), 409
    if _share_active():
        return jsonify({"reason_key": "busy.share"}), 409
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"reason_key": "reject.empty"}), 400
    raw = f.read()
    if not raw:
        return jsonify({"reason_key": "reject.empty"}), 400
    mb = len(raw) / (1024 * 1024)
    if mb > i18n.MAX_UPLOAD_MB:
        return jsonify({"reason_key": "reject.size",
                        "detail": {"mb": round(mb), "limit": i18n.MAX_UPLOAD_MB}}), 400
    live.purge_all()                  # الرفع الجديد بيمسح اللي قبله قبل ما يكتب
    dest = live.WORK / f"{f.filename}"
    dest.write_bytes(raw)
    seconds = live.probe_seconds(dest)
    if seconds is None:
        dest.unlink(missing_ok=True)
        return jsonify({"reason_key": "reject.format"}), 400
    if seconds > i18n.MAX_UPLOAD_SECONDS:
        dest.unlink(missing_ok=True)
        return jsonify({"reason_key": "reject.duration",
                        "detail": {"mins": round(seconds / 60.0, 1),
                                   "limit": i18n.MAX_UPLOAD_SECONDS // 60}}), 400
    job_id = live.start_job(dest, f.filename)
    return jsonify({"job_id": job_id, "seconds": round(seconds, 1)})


@vision_bp.get("/api/vision/job/<job_id>")
def vision_job(job_id):
    if ENGINE_URL:
        return _proxy("GET", f"/job/{job_id}")
    job = live.JOBS.get(job_id)
    if not job:
        return jsonify({"error": "unknown job"}), 404
    out = {k: v for k, v in job.items() if k != "video"}
    if job.get("status") == "running":
        out["elapsed_s"] = round(__import__("time").time() - job["started"], 1)
    return jsonify(out)


@vision_bp.get("/api/vision/job/<job_id>/video")
def vision_job_video(job_id):
    if ENGINE_URL:
        return _proxy("GET", f"/job/{job_id}/video")
    job = live.JOBS.get(job_id)
    if not job or not job.get("video"):
        abort(404)
    return send_file(job["video"], mimetype="video/mp4")


@vision_bp.post("/api/vision/frame")
def vision_frame():
    """إطار واحد من مشاركة الشاشة: بيترجع الإطار نفسه معلَّم عليه."""
    if ENGINE_URL:
        return _proxy_frame()
    ok, why = live.available()
    if not ok:
        return jsonify({"reason_key": "why.local", "detail": why}), 503
    busy = live.running_job()
    if busy:
        return jsonify({"reason_key": "busy.job", "detail": {"name": busy[1].get("name", "")}}), 409
    sid = request.args.get("session") or "default"
    data = request.get_data()
    if not data:
        return jsonify({"error": "no frame"}), 400
    import cv2
    import numpy as np
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return jsonify({"error": "bad frame"}), 400
    sess = _SESSIONS.get(sid)
    if sess is None:
        _drop_stale_sessions()
        if _SESSIONS:
            return jsonify({"reason_key": "busy.share2"}), 409
        sess = _SESSIONS[sid] = live.LiveSession()
    out = sess.step(frame)
    jpeg = out.pop("jpeg")
    if jpeg is None:
        return jsonify({"error": "encode failed"}), 500
    return Response(jpeg, mimetype="image/jpeg", headers={"X-Vision-Meta": json.dumps(out)})


@vision_bp.delete("/api/vision/session/<sid>")
def vision_session_delete(sid):
    """قفل جلسة مشاركة: التاب اللي بيقفل أو بيوقف المشاركة بينضّف وراه."""
    _SESSIONS.pop(sid, None)
    return jsonify({"deleted": True})


# ---------------------------------------------------------------- المحرك البعيد
def _proxy(method: str, path: str, *, data=None, files=None, params=None):
    """تمرير الطلب لمحرك الرؤية على سيرفر تاني (Hugging Face Space مثلًا).

    بنمرر الرد زي ما هو عشان الصفحة متعرفش الفرق بين محلي وبعيد.
    """
    import urllib.error
    import urllib.parse
    import urllib.request

    url = ENGINE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    if files is not None:
        boundary = "----scoutlabvision"
        body = b""
        for name, (filename, content, ctype) in files.items():
            body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; "
                     f"filename=\"{filename}\"\r\nContent-Type: {ctype}\r\n\r\n").encode()
            body += content + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    else:
        body = data or b""
        headers = {"Content-Type": "application/octet-stream"} if body else {}
    if ENGINE_KEY:
        headers["X-Scoutlab-Key"] = ENGINE_KEY
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = resp.read()
            ctype = resp.headers.get("Content-Type", "application/json")
            out = Response(payload, status=resp.status, mimetype=ctype)
            meta = resp.headers.get("X-Vision-Meta")
            if meta:
                out.headers["X-Vision-Meta"] = meta
            return out
    except urllib.error.HTTPError as exc:
        return Response(exc.read(), status=exc.code, mimetype="application/json")
    except Exception as exc:                       # noqa: BLE001
        return jsonify({"reason_key": "why.remote_down", "detail": str(exc)}), 502


def _proxy_upload():
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"reason_key": "reject.empty"}), 400
    raw = f.read()
    if not raw:
        return jsonify({"reason_key": "reject.empty"}), 400
    return _proxy("POST", "/upload",
                  files={"file": (f.filename, raw, f.mimetype or "video/mp4")})


def _proxy_frame():
    data = request.get_data()
    if not data:
        return jsonify({"error": "no frame"}), 400
    return _proxy("POST", "/frame", data=data,
                  params={"session": request.args.get("session", "default")})
