"""طبقة الويب (Flask). رفيعة عن قصد: كل المنطق في المحرك (analysis/metrics/replay/report)."""
from __future__ import annotations

import base64
import hashlib
import os
import threading
from pathlib import Path

from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory
from markupsafe import Markup
from markupsafe import escape as html_escape

from .. import analysis, charts, data, replay, report, video_source
from ..ml import infer as ml_infer
from ..nlp import checker as nlp_checker
from ..nlp import gate as nlp_gate

ROOT = Path(__file__).resolve().parent.parent.parent
_LOCK = threading.Lock()        # تقرير واحد في المرة علشان الذاكرة على الاستضافة المجانية
DEFAULT = {"competition": 1267, "season": 107}


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(ROOT / "assets" / "fonts"), static_url_path="/static")

    @app.get("/health")
    def health():
        return "ok", 200

    @app.get("/health/charts")
    def health_charts():
        """Chart state read from the pixels: a broken Arabic render shows up here, not only bad input text.

        Returns 503 when the drawn chart itself has unjoined or reversed Arabic, not merely when the input string was wrong.
        """
        d = charts.diagnostics()
        return jsonify(d), (200 if d.get("ok_all") else 503)

    @app.get("/health/chart.png")
    def health_chart_png():
        """A probe chart drawn on this server: if its Arabic is unshaped, the fault is the environment."""
        png = charts.probe_png()
        return Response(png, mimetype="image/png", headers={"Cache-Control": "no-store"})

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


    @app.get("/model")
    def model_page():
        """كارت الموديلات: الأرقام المقيسة على مباريات مش في التدريب + معايرة الاحتمالات."""
        m = ml_infer.metrics()
        models = m.get("models", {})
        titles = {"shot_xg": "جودة التسديد (xG)", "pass_completion": "إكمال التمرير",
                  "possession_threat": "خطر الاستحواذ", "player_role": "تصنيف الدور"}
        cards = []
        for key, title in titles.items():
            mm = models.get(key)
            if not mm:
                continue
            unit = "macro-F1" if key == "player_role" else "AUC"
            rows = []
            for split, label in (("test_temporal", "موسم لاحق (2018-2023)"),
                                 ("test_ood", "بطولات تانية (2022-2024)")):
                d = mm.get(split) or {}
                score = d.get("macro_f1") if key == "player_role" else d.get("auc")
                base = (d.get("baseline_majority") or {}).get("macro_f1") if key == "player_role" else 0.5
                if score is None:
                    continue
                rate = d.get("positive_rate")
                rows.append({"name": label, "score": round(score, 3),
                             "baseline": round(base if base is not None else 0, 3),
                             "n": d.get("n"),
                             "rate": round(rate, 3) if rate is not None else None})
            extra = ""
            if key == "shot_xg":
                sb = (mm.get("test_temporal") or {}).get("statsbomb_xg_reference") or {}
                if sb.get("auc"):
                    extra = ("للمقارنة: xG بتاع StatsBomb نفسه على نفس الصفوف = "
                             f"{sb['auc']:.3f}. إحنا في نفس المستوى، مش أحسن.")
            if key == "player_role":
                extra = ("بيغلط أكتر بين صانع الألعاب والجناح، وده متوقع من بروفايل الأحداث وحده. "
                         "الأساس هنا هو macro-F1 لموديل بيقول الفئة الأكبر دايمًا، وده أضعف أساس ممكن "
                         "لأنه بياخد حوالي 1/8 لكل فئة.")
            used = mm.get("n_train")
            avail = mm.get("n_train_available")
            if not used:
                n_text = "—"
            elif mm.get("n_train_capped") and avail:
                n_text = f"{used:,} من {avail:,} (سقف الذاكرة)"
            else:
                n_text = f"{used:,}"
            cards.append({"title": title, "target": mm.get("target", ""), "model": mm.get("model", ""),
                          "n_train_text": n_text, "unit": unit, "rows": rows,
                          "importance": (mm.get("importance") or [])[:8], "extra": extra})
        charts = []
        for name, title in (("calibration_shot_xg.png", "معايرة xG"),
                            ("calibration_pass_completion.png", "معايرة إكمال التمرير")):
            p = ml_infer.MODELS / name
            if p.exists():
                charts.append({"title": title,
                               "data": base64.b64encode(p.read_bytes()).decode()})
        st = nlp_checker.status()
        nlp = {"available": st["available"], "reason": st["reason"]}
        if st["available"]:
            nm = st["metrics"]
            t = nm.get("test", {})
            rs = nm.get("rules_same_rows", {})
            nlp.update({"precision": t.get("precision_defective"), "recall": t.get("recall_defective"),
                        "f1": t.get("f1_defective"), "fpr": t.get("false_positive_rate"),
                        "rules_paren": (rs.get("recall_by_type") or {}).get("paren"),
                        "rules_double": (rs.get("recall_by_type") or {}).get("double_word"),
                        "note": nm.get("limitation", "")})
        gate_info = {"mode": nlp_gate.mode(), "allowlisted": len(nlp_gate.allowlist())}
        meta = m.get("meta", {})
        # كل قيمة لاتينية أو رقمية بتتلف في bdi dir=ltr، وإلا الترتيب في فقرة RTL
        # بيعكس الطابع الزمني ورقم الإصدار ويطلعوا مش مفهومين
        def ltr(v):
            return Markup('<bdi dir="ltr">{}</bdi>').format(v)

        def cairo(iso: str) -> str:
            """الطابع الزمني في metrics.json مكتوب UTC؛ بنعرضه بتوقيت القاهرة."""
            try:
                from datetime import datetime
                from zoneinfo import ZoneInfo
                dtv = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
                return dtv.astimezone(ZoneInfo("Africa/Cairo")).strftime("%Y-%m-%d %H:%M")
            except Exception:  # noqa: BLE001
                return str(iso)

        stamp = Markup(
            "آخر تدريب: {} بتوقيت القاهرة ({}) · sklearn {} · البيانات: {} · القاعدة: {}").format(
            ltr(cairo(meta.get("generated_at", ""))), ltr("Africa/Cairo"),
            ltr(meta.get("sklearn", "")), ltr(meta.get("data_source", "")),
            ltr(meta.get("split_rule", "")))
        return render_template("model.html", cards=cards, charts=charts, nlp=nlp, meta=stamp,
                               gate=gate_info)

    @app.get("/api/model")
    def model_json():
        """Same content as /model.  The NLP block reports availability first, so a
        consumer cannot read metrics for a model that is not in the checkout."""
        payload = dict(ml_infer.metrics())
        st = nlp_checker.status()
        payload["nlp"] = {"available": st["available"], "artifact": st["artifact"],
                          "reason": st["reason"],
                          "metrics": st["metrics"] if st["available"] else None}
        return jsonify(payload)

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
        # charts build tag is part of the key: a report built with broken charts must not be served after the fix
        key = hashlib.sha1(repr((c, s, team, before, for_team, match_id, charts.BUILD_TAG)).encode()).hexdigest()[:16]
        path = data.cache_dir() / "reports" / f"{key}.html"
        if not path.exists():
            with _LOCK:
                if not path.exists():
                    try:
                        sc = analysis.run(c, s, team, [match_id] if match_id else None, before, None)
                    except SystemExit as e:
                        return Response(f"<meta charset=utf-8><body dir=rtl style='font-family:sans-serif;padding:20px'>{e}</body>", 400)
                    try:
                        doc, _ = report.build_html(sc, for_team)  # report.local_stamp() makes the Cairo timestamp
                    except nlp_gate.ArabicQualityError as e:
                        # البوابة وقفت التقرير: بنعرض المخالفة بالجملة بتاعتها بدل صفحة فاضية
                        body = ("<meta charset=utf-8><body dir=rtl style='font-family:sans-serif;padding:20px;line-height:1.9'>"
                                "<h3>التقرير مطلعش: فحص العربي لقى مخالفة</h3><pre style='white-space:pre-wrap'>"
                                + html_escape(str(e)) + "</pre></body>")
                        return Response(body, 422, mimetype="text/html")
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

    # وحدة الرؤية: صفحة /vision + مساراتها. كل الكود في scoutlab/vision/
    from ..vision.web import vision_bp
    app.register_blueprint(vision_bp)

    return app


app = create_app()
