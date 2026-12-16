import pathlib

# ---------- 1) theme: banner contrast, fixed table layout, no mid-value breaks ----------
t = pathlib.Path('/downloads/scoutlab/scoutlab/theme.py')
s = t.read_text(encoding='utf-8')

s = s.replace(""".banner { background:#1A0F12; border:1px solid #5A2430; border-right:4px solid #E4556B; padding:10px 14px;
          margin:10px 0; font-size:10.4pt; line-height:1.85; color:#F0DDE0; break-inside:avoid; }
.banner b { color:#E4556B; }""",
""".banner { background:#12211B; border:1px solid #26453A; border-right:5px solid #E4556B; padding:12px 16px;
          margin:10px 0; font-size:11.4pt; line-height:1.95; color:#F2F6F4; break-inside:avoid; }
.banner b { color:#FFFFFF; font-weight:700; }
.banner .lbl { color:#E4556B; font-weight:700; }
.banner ul { margin:8px 0 0; padding-inline-start:20px; }
.banner li { margin:4px 0; }""")

s = s.replace("""table { border-collapse:collapse; width:100%; font-size:9.4pt; margin:6px 0 12px; }""",
"""table { border-collapse:collapse; width:100%; font-size:9.4pt; margin:6px 0 12px; table-layout:fixed; }
td, th { overflow-wrap:anywhere; word-break:normal; }
bdi { white-space:nowrap; }
.split table td:first-child, .split table th:first-child { width:40%; }
.split table td:last-child { color:#9DB3A7; }""")

s = s.replace(""".two { display:grid; grid-template-columns:1fr 1fr; gap:10px; } .two > div { min-width:0; }""",
""".two { display:grid; grid-template-columns:1fr 1fr; gap:14px; } .two > div { min-width:0; overflow:hidden; }
.two table { width:100%; table-layout:fixed; }""")

s = s.replace(""".foot img { height:30px; vertical-align:middle; margin-left:10px; }""",
""".foot img { height:30px; vertical-align:middle; margin-left:10px; }
.fmrow { border-bottom:1px solid #14211C; padding:6px 0; }
.fmrow .d { color:#6E8A7C; font-size:8.8pt; }
.fmrow .f { font-family:'NMono','NAr'; font-weight:700; }
.bul { margin:6px 0 0; padding-inline-start:20px; font-size:9.4pt; color:#9DB3A7; line-height:1.9; }
.bul li { margin:3px 0; }""")
t.write_text(s, encoding='utf-8')
print('theme ok')

# ---------- 2) report: formation block rewritten, banner label class ----------
p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
r = p.read_text(encoding='utf-8')

start = r.index('def formation_block(sc: Scout) -> str:')
end = r.index('def weakness_block(', start)
NEW_FB = '''def formation_block(sc: Scout) -> str:
    """التشكيل المسجّل في الداتا (Starting XI + Tactical Shift). سطر قصير لكل مباراة، والتفاصيل في الملحق."""
    rows = []
    for r in sc.results:
        m = r["match"]
        tl = r["own"].get("formation") or []
        if not tl:
            rows.append([f"<bdi>{m['match_date']}</bdi>", "غير مسجّل (مجهول)", "<bdi>-</bdi>"])
            continue
        first = tl[0]["formation"]
        changes = tl[1:]
        if not changes:
            cell = f"<span class='f'>{first}</span> طول المباراة"
        else:
            mins = "، ".join(f"<bdi>{c['min']:.0f}′</bdi> <span class='f'>{c['formation']}</span>" for c in changes)
            cell = f"<span class='f'>{first}</span> ثم {mins}"
        rows.append([f"<bdi>{m['match_date']}</bdi>", cell, f"<bdi>{len(tl) - 1}</bdi>"])
    fm = sc.derived.get("formation_minutes") or {}
    tot = sum(fm.values())
    if fm:
        main = max(fm, key=fm.get)
        share = fm[main] / tot * 100
        lines = [f"الشكل الأساسي: <b>{main}</b> في <bdi>{share:.0f}%</bdi> من الدقايق المسجّلة (<bdi>{fm[main]:.0f}</bdi> من <bdi>{tot:.0f}</bdi> دقيقة).",
                 "كل الأشكال: " + "، ".join(f"{k} (<bdi>{v / tot * 100:.0f}%</bdi>)" for k, v in sorted(fm.items(), key=lambda kv: -kv[1])) + "."]
    else:
        lines = ["التشكيل مجهول: الداتا مفيهاش حدث Starting XI أو Tactical Shift للمباريات دي."]
    lines += ["المصدر: أحداث Starting XI وTactical Shift المسجّلة بإيد في الداتا، مش مستنتجة.",
              "الشكل المسجّل بيوصف التمركز الأساسي وقت الإعلان، مش الشكل الفعلي في كل لحظة."]
    return ("<h3>التشكيل المسجّل</h3>"
            + _tbl(["التاريخ", "التشكيل وتغييراته (الدقيقة)", "عدد التغييرات"], rows)
            + "<ul class='bul'>" + "".join(f"<li>{L(x)}</li>" for x in lines) + "</ul>")


'''
r = r[:start] + NEW_FB + r[end:]

r = r.replace("""f'<div class="banner"><b>حدود التقرير، قبل أي رقم:</b>'""",
              """f'<div class="banner"><span class="lbl">حدود التقرير، قبل أي رقم</span>'""")

# split block tables get the .split class for column widths
r = r.replace("\"<div class='two'><div><h3>مقيس من الأحداث</h3>", "\"<div class='two split'><div><h3>مقيس من الأحداث</h3>")
p.write_text(r, encoding='utf-8')
print('report ok')

g = pathlib.Path('/downloads/scoutlab/scoutlab/gaps.py')
gs = g.read_text(encoding='utf-8')
gs = gs.replace("\"<div class='two'><div><h3>مقيس من الأحداث</h3>", "\"<div class='two split'><div><h3>مقيس من الأحداث</h3>")
g.write_text(gs, encoding='utf-8')
print('gaps ok')
