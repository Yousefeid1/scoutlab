"""CLI: python -m scoutlab report --competition 1267 --season 107 --team "Congo DR" --before 2024-01-28"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

from . import analysis, data, report
from .findings import CATALOG


def cmd_list(a):
    if a.competition and a.season:
        for m in data.matches(a.competition, a.season):
            h, aw = data.home_away(m)
            print(m["match_id"], m["match_date"], h, m["home_score"], "-", m["away_score"], aw, "|", m["competition_stage"]["name"])
    else:
        for c in data.competitions():
            print(c["competition_id"], c["season_id"], c["competition_name"], c["season_name"])


def cmd_report(a):
    sc = analysis.run(a.competition, a.season, a.team, a.match_id, a.before, a.last)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    doc, info = report.build_html(sc, a.for_team)  # الطابع الزمني بيتولد جوه report بتوقيت القاهرة
    (out / "report.html").write_text(doc, encoding="utf-8")
    report.to_pdf(out / "report.html", out / "report.pdf")
    d = sc.derived
    rows = []
    for i, k in enumerate(info["evidence_order"], 1):
        st = sc.stats.get(k, {})
        lvl, basis = report.confidence(k, d)
        rows.append({"id": f"E{i}", "key": k, "label": CATALOG[k]["label"], "value": d[k], "calc": d["calc"].get(k, ""),
                     "tournament_mean": st.get("mean"), "confidence": lvl, "basis": basis})
    with open(out / "evidence.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    dump = {"team": sc.team, "matches": [m["match_id"] for m in sc.sample],
            "derived": {k: v for k, v in d.items() if k not in ("players",)},
            "players": d["players"],
            "findings": [{k: v for k, v in f.items()} for f in sc.findings]}
    (out / "metrics.json").write_text(json.dumps(dump, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(f"تم: {out/'report.pdf'}  {out/'report.html'}  {out/'evidence.csv'}  {out/'metrics.json'}")


def cmd_validate(a):
    from . import validate
    raise SystemExit(1 if validate.run(a.competition, a.season, a.limit) else 0)


def cmd_warm(a):
    """بينزّل ملفات بطولة في الكاش (وبالاختيار يحسب تحليل كل مباراة) علشان `precomputed/` يتحدّث."""
    ms = data.matches(a.competition, a.season)
    print(f"مباريات {a.competition}/{a.season}: {len(ms)}")
    if a.events or a.analysis:
        data.prefetch([m["match_id"] for m in ms])
        print("أحداث كل المباريات نزلت في الكاش")
    if a.analysis:
        cache: dict = {}
        for m in ms:
            for t in data.home_away(m):
                analysis._analysed(m, t, cache)
            cache.clear()
        print("اتحسب تحليل كل مباراة لكل فريق (pickle في الكاش)")
    print(f"الكاش: {data.cache_dir()}")


def cmd_verdicts(a):
    """صفحة حكم لكل لاعب في مباراة فيها 360 (قرار مقابل تنفيذ)."""
    from . import theme, verdicts
    body = verdicts.build(a.match_id, a.home, a.away, a.title or f"{a.home} × {a.away}")
    from .report import _wrap_tables
    body = _wrap_tables(body)
    doc = ('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           f'<title>{a.home} × {a.away}</title><style>{theme.REPORT_CSS}</style></head><body>{body}</body></html>')
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "verdicts.html").write_text(doc, encoding="utf-8")
    from . import report as _report
    try:
        _report.to_pdf(out / "verdicts.html", out / "verdicts.pdf")
    except Exception as exc:  # noqa: BLE001
        print("HTML تمام، الـ PDF محتاج Chrome:", exc)
    print(f"تم: {out/'verdicts.html'}  {out/'verdicts.pdf'}")


def cmd_serve(a):
    from .web import create_app
    create_app().run(host=a.host, port=a.port, threaded=True)


def main(argv=None):
    p = argparse.ArgumentParser(prog="scoutlab")
    sub = p.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("list", help="عرض البطولات أو مباريات بطولة")
    l.add_argument("--competition", type=int); l.add_argument("--season", type=int)
    l.set_defaults(fn=cmd_list)
    r = sub.add_parser("report", help="تقرير سكاوتنج PDF + HTML")
    r.add_argument("--competition", type=int, required=True); r.add_argument("--season", type=int, required=True)
    r.add_argument("--team", required=True, help="الفريق المراد تحليله (الخصم الجاي)")
    r.add_argument("--for-team", help="فريقك (للعنوان فقط)")
    r.add_argument("--match-id", type=int, action="append", help="مباراة محددة (ممكن تتكرر)")
    r.add_argument("--before", help="YYYY-MM-DD: استخدم مباريات قبل التاريخ ده (سيناريو المباراة الجاية)")
    r.add_argument("--last", type=int, help="آخر N مباريات")
    r.add_argument("--out", default="out")
    r.set_defaults(fn=cmd_report)
    v = sub.add_parser("validate", help="فحوصات اتساق داخلية على بطولة")
    v.add_argument("--competition", type=int, required=True); v.add_argument("--season", type=int, required=True)
    v.add_argument("--limit", type=int)
    v.set_defaults(fn=cmd_validate)
    w = sub.add_parser("warm", help="تنزيل بطولة للكاش المحلي (لتحديث precomputed/ قبل النشر)")
    w.add_argument("--competition", type=int, required=True); w.add_argument("--season", type=int, required=True)
    w.add_argument("--events", action="store_true", help="نزّل أحداث كل مباريات البطولة")
    w.add_argument("--analysis", action="store_true", help="احسب تحليل كل مباراة لكل فريق (معناها --events كمان)")
    w.set_defaults(fn=cmd_warm)
    vd = sub.add_parser("verdicts", help="حكم لكل لاعب: قرار مقابل تنفيذ (محتاج 360)")
    vd.add_argument("--match-id", type=int, required=True)
    vd.add_argument("--home", required=True); vd.add_argument("--away", required=True)
    vd.add_argument("--title"); vd.add_argument("--out", default="out")
    vd.set_defaults(fn=cmd_verdicts)
    s = sub.add_parser("serve", help="تشغيل الموقع (تقرير + replay)")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8000)
    s.set_defaults(fn=cmd_serve)
    a = p.parse_args(argv)
    a.fn(a)
