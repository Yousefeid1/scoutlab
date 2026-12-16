"""مسارات وحدة الرؤية (Flask blueprint).

كل حاجة هنا تحت سقف واحد: /vision صفحة واحدة فيها التلات أزرار، وجدول نصوص
واحد بيخدم العربي والإنجليزي. مفيش زرار صامت: كل زرار بيقرأ حالته من
/api/vision/status، ولو مش شغال بيقول السبب في الصفحة.
"""
from __future__ import annotations

import json
from pathlib import Path

from flask import Blueprint, Response, abort, jsonify, render_template, request, send_file, send_from_directory

from .. import video_source
from . import i18n, live

vision_bp = Blueprint("vision", __name__)

ASSETS = Path(__file__).resolve().parent / "assets"
DEMO_SUMMARY = ASSETS / "demo_summary.json"
_SESSIONS: dict[str, object] = {}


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
    return {
        "controls": {
            "demo": {
                "available": bool(playable_key),
                "reason_key": None if playable_key else "why.demo_licence",
                "key": playable_key,
            },
            "upload": {
                "available": heavy,
                "reason_key": None if heavy else "why.local",
                "detail": why,
            },
            "share": {
                "available": heavy,
                "reason_key": None if heavy else "why.local",
                "detail": why,
            },
        },
        "limits": {"max_upload_mb": i18n.MAX_UPLOAD_MB,
                   "max_upload_seconds": i18n.MAX_UPLOAD_SECONDS},
        "local_command": i18n.LOCAL_COMMAND,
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


@vision_bp.post("/api/vision/upload")
def vision_upload():
    ok, why = live.available()
    if not ok:
        return jsonify({"reason_key": "why.local", "detail": why}), 503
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
    job = live.JOBS.get(job_id)
    if not job:
        return jsonify({"error": "unknown job"}), 404
    out = {k: v for k, v in job.items() if k != "video"}
    if job.get("status") == "running":
        out["elapsed_s"] = round(__import__("time").time() - job["started"], 1)
    return jsonify(out)


@vision_bp.get("/api/vision/job/<job_id>/video")
def vision_job_video(job_id):
    job = live.JOBS.get(job_id)
    if not job or not job.get("video"):
        abort(404)
    return send_file(job["video"], mimetype="video/mp4")


@vision_bp.post("/api/vision/frame")
def vision_frame():
    """إطار واحد من مشاركة الشاشة: بيترجع الإطار نفسه معلَّم عليه."""
    ok, why = live.available()
    if not ok:
        return jsonify({"reason_key": "why.local", "detail": why}), 503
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
        sess = _SESSIONS[sid] = live.LiveSession()
    out = sess.step(frame)
    jpeg = out.pop("jpeg")
    if jpeg is None:
        return jsonify({"error": "encode failed"}), 500
    return Response(jpeg, mimetype="image/jpeg", headers={"X-Vision-Meta": json.dumps(out)})
