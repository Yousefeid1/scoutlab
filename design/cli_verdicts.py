import pathlib

# CLI: verdicts command
p = pathlib.Path('/downloads/scoutlab/scoutlab/cli.py')
s = p.read_text(encoding='utf-8')
if 'cmd_verdicts' not in s:
    s = s.replace('def cmd_serve(a):', '''def cmd_verdicts(a):
    """صفحة حكم لكل لاعب في مباراة فيها 360 (قرار مقابل تنفيذ)."""
    from . import theme, verdicts
    body = verdicts.build(a.match_id, a.home, a.away, a.title or f"{a.home} × {a.away}")
    doc = ('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
           f'<title>{a.home} × {a.away}</title><style>{theme.REPORT_CSS}</style></head><body>{body}</body></html>')
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "verdicts.html").write_text(doc, encoding="utf-8")
    from . import report as _report
    try:
        _report.to_pdf(out / "verdicts.html", out / "verdicts.pdf")
    except Exception as exc:  # noqa: BLE001
        print("HTML تمام، الـ PDF محتاج Chrome:", exc)
    print(f"تم: {out/'verdicts.html'}  {out/'verdicts.pdf'}")


def cmd_serve(a):''')
    s = s.replace('''    s = sub.add_parser("serve", help="تشغيل الموقع (تقرير + replay)")''',
'''    vd = sub.add_parser("verdicts", help="حكم لكل لاعب: قرار مقابل تنفيذ (محتاج 360)")
    vd.add_argument("--match-id", type=int, required=True)
    vd.add_argument("--home", required=True); vd.add_argument("--away", required=True)
    vd.add_argument("--title"); vd.add_argument("--out", default="out")
    vd.set_defaults(fn=cmd_verdicts)
    s = sub.add_parser("serve", help="تشغيل الموقع (تقرير + replay)")''')
    p.write_text(s, encoding='utf-8')
    print('cli verdicts added')
else:
    print('already there')
