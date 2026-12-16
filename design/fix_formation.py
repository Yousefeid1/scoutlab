import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
r = p.read_text(encoding='utf-8')

start = r.index('def formation_block(sc: Scout) -> str:')
end = r.index('def weakness_block(', start)
NEW = '''NBH = "\\u2011"          # شرطة غير قابلة للكسر، علشان التاريخ ما يتقسمش على سطرين


def _d(date: str) -> str:
    return str(date).replace("-", NBH)


def formation_block(sc: Scout) -> str:
    """التشكيل المسجّل في الداتا (Starting XI + Tactical Shift). سطر قصير لكل مباراة، والتفاصيل في الملحق."""
    rows = []
    for r in sc.results:
        m = r["match"]
        tl = r["own"].get("formation") or []
        if not tl:
            rows.append([_d(m["match_date"]), "غير مسجّل (مجهول)", "-"])
            continue
        shapes = []
        for s in tl:
            if not shapes or shapes[-1] != s["formation"]:
                shapes.append(s["formation"])
        n_ch = len(tl) - 1
        if n_ch == 0:
            cell = f"{shapes[0]} طول المباراة"
        elif len(shapes) == 1:
            mins = "، ".join(f"{c['min']:.0f}′" for c in tl[1:])
            cell = f"{shapes[0]} · {n_ch} تغيير أدوار عند {mins}"
        else:
            mins = "، ".join(f"{c['min']:.0f}′" for c in tl[1:])
            cell = f"{' ← '.join(shapes)} · التغييرات عند {mins}"
        rows.append([_d(m["match_date"]), cell, str(n_ch)])
    fm = sc.derived.get("formation_minutes") or {}
    tot = sum(fm.values())
    if fm:
        main = max(fm, key=fm.get)
        lines = [f"الشكل الأساسي: {main} في {fm[main] / tot * 100:.0f}% من الدقايق المسجّلة ({fm[main]:.0f} من {tot:.0f} دقيقة).",
                 "كل الأشكال: " + "، ".join(f"{k} ({v / tot * 100:.0f}%)" for k, v in sorted(fm.items(), key=lambda kv: -kv[1])) + "."]
    else:
        lines = ["التشكيل مجهول: الداتا مفيهاش حدث Starting XI أو Tactical Shift للمباريات دي."]
    lines += ["المصدر: أحداث Starting XI وTactical Shift المسجّلة بإيد في الداتا، مش مستنتجة.",
              "الشكل المسجّل بيوصف التمركز الأساسي وقت الإعلان، مش الشكل الفعلي في كل لحظة."]
    return ("<h3>التشكيل المسجّل</h3>"
            + _tbl(["التاريخ", "التشكيل وتغييراته (الدقيقة)", "عدد التغييرات"], rows)
            + "<ul class='bul'>" + "".join(f"<li>{L(x)}</li>" for x in lines) + "</ul>")


'''
r = r[:start] + NEW + r[end:]

# dates in the matches table at the top
r = r.replace('rows = [[_d(m["match_date"]), f"{data.home_away(m)[0]} {m[\'home_score\']}-{m[\'away_score\']} {data.home_away(m)[1]}", m["competition_stage"]["name"]] for m in sc.sample]',
              'rows = [[_d(m["match_date"]), f"{data.home_away(m)[0]} {m[\'home_score\']}-{m[\'away_score\']} {data.home_away(m)[1]}", m["competition_stage"]["name"]] for m in sc.sample]')
p.write_text(r, encoding='utf-8')
print('formation ok', 'NBH' in r)
