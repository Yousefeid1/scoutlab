"""طبقة الويب (Flask). رفيعة عن قصد: كل المنطق في المحرك (analysis/metrics/replay/report)."""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory

from .. import analysis, data, replay, report, video_source

ROOT = Path(__file__).resolve().parent.parent.parent
_LOCK = threading.Lock()        # تقرير واحد في المرة علشان الذاكرة على الاستضافة المجانية
DEFAULT = {"competition": 1267, "season": 107}


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(ROOT / "assets" / "fonts"), static_url_path="/static")

    @app.get("/health")
    def health():
        return "ok", 200

    @app.get("/")
    def index():
        samples = sorted(p.name for p in (ROOT / "samples").glob("*.html"))
        return render_template("index.html", samples=samples)

    @app.get("/samples/<path:name>")
    def samples(name):
        return send_from_directory(ROOT / "samples", name)

    @app.get("/api/competitions")
    def competitions():
        return jsonify([{"competition": c["competition_id"], "season": c["season_id"],
                         "name": f"{c['competition_name']} {c['season_name']}"} for c in data.competitions()])

    @app.get("/api/matches")
    def matches():
        c, s = int(request.args["competition"]), int(request.args["season"])
        return jsonify([{"id": m["match_id"], "date": m["match_date"], "home": data.home_away(m)[0],
                         "away": data.home_away(m)[1], "score": f"{m['home_score']}-{m['away_score']}",
                         "stage": m["competition_stage"]["name"]} for m in data.matches(c, s)])

    @app.get("/api/teams")
    def teams():
        c, s = int(request.args["competition"]), int(request.args["season"])
        return jsonify(sorted({t for m in data.matches(c, s) for t in data.home_away(m)}))

    @app.get("/report")
    def report_form():
        return render_template("report.html", default=DEFAULT)

    @app.get("/report/view")
    def report_view():
        try:
            c, s = int(request.args["competition"]), int(request.args["season"])
        except (KeyError, ValueError):
            abort(400)
        team = request.args.get("team", "")
        before = request.args.get("before") or None
        for_team = request.args.get("for_team") or None
        match_id = request.args.get("match_id", type=int)
        key = hashlib.sha1(repr((c, s, team, before, for_team, match_id)).encode()).hexdigest()[:16]
        path = data.cache_dir() / "reports" / f"{key}.html"
        if not path.exists():
            with _LOCK:
                if not path.exists():
                    try:
                        sc = analysis.run(c, s, team, [match_id] if match_id else None, before, None)
                    except SystemExit as e:
                        return Response(f"<meta charset=utf-8><body dir=rtl style='font-family:sans-serif;padding:20px'>{e}</body>", 400)
                    doc, _ = report.build_html(sc, for_team, "")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(doc, encoding="utf-8")
        return Response(path.read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/replay")
    def replay_page():
        return render_template("replay.html", default=DEFAULT)

    @app.get("/api/replay/state")
    def replay_state():
        c, s = int(request.args["competition"]), int(request.args["season"])
        mid = int(request.args["match_id"])
        ms = data.matches(c, s)
        info = replay.match_info(mid, ms)
        st = replay.state_at(mid, c, s, info["home"], info["away"], float(request.args.get("t", 0)),
                             float(request.args.get("since", 0)))
        st["info"] = info
        return jsonify(st)

    @app.get("/api/video/status")
    def video_status():
        key = request.args.get("key") or request.args.get("match_id")
        ks = video_source.keys()
        if key not in ks and ks and not request.args.get("key"):
            key = None
        st = video_source.status(key if key in ks else None)
        st["available"] = ks
        st["expected"] = {"folder": "video_data/<key>/", "files": ["manifest.json", "match.mp4", "events.json", "tracking.json"],
                          "doc": "docs/EVENT_SCHEMA.md"}
        st.pop("root", None)
        st["folder"] = "video_data"
        return jsonify(st)

    @app.get("/api/video/file/<key>/<name>")
    def video_file(key, name):
        st = video_source.status(key)
        man = st.get("manifest")
        if not man or name not in (man["video"], man["tracking"]):
            abort(404)
        return send_from_directory(video_source.video_dir() / key, name, conditional=True)

    @app.get("/api/video/state")
    def video_state():
        key = request.args["key"]
        return jsonify(video_source.state(key, float(request.args.get("t", 0)), float(request.args.get("since", 0)),
                                          float(request.args.get("min_conf", 0.5))))

    return app


app = create_app()
