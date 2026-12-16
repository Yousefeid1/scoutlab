import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')

old_start = s.index('def formation_block(sc: Scout) -> str:')
old_end = s.index('def weakness_block(', old_start)
NEW = '''def formation_block(sc: Scout) -> str:
    """التشكيل المسجّل (Starting XI + Tactical Shift). سطر قصير لكل مباراة: شكل + عدد التغييرات + أول دقيقتين،
    والباقي في سطر تحته، علشان مفيش رقم يتقسم على سطرين ويبان تحت عمود تاني."""
    rows = []
    detail = []
    for r in sc.results:
        m = r["match"]
        tl = r["own"].get("formation") or []
        if not tl:
            rows.append([_d(m["match_date"]), "غير مسجّل (مجهول)", "-"])
            continue
        shapes = []
        for sh in tl:
            if not shapes or shapes[-1] != sh["formation"]:
                shapes.append(sh["formation"])
        n_ch = len(tl) - 1
        mins = [f"{c['min']:.0f}′" for c in tl[1:]]
        if n_ch == 0:
            cell = f"{shapes[0]} طول المباراة"
        elif n_ch <= 2:
            kind = "تغيير أدوار" if len(shapes) == 1 else "تغيير شكل"
            cell = f"{shapes[0]} · {n_ch} {kind} عند {'، '.join(mins)}"
        else:
            kind = "تغيير أدوار" if len(shapes) == 1 else "تغيير شكل"
            cell = f"{shapes[0]} · {n_ch} {kind} (أولها {mins[0]} و{mins[1]})"
            detail.append(f"{_d(m['match_date'])}: التغييرات عند {('، '.join(mins))}.")
        if len(shapes) > 1:
            detail.append(f"{_d(m['match_date'])}: تسلسل الأشكال {(' ← '.join(shapes))}.")
        rows.append([_d(m["match_date"]), cell, str(n_ch)])
    fm = sc.derived.get("formation_minutes") or {}
    tot = sum(fm.values())
    if fm:
        main = max(fm, key=fm.get)
        lines = [f"الشكل الأساسي: {main} في {fm[main] / tot * 100:.0f}% من الدقايق المسجّلة ({fm[main]:.0f} من {tot:.0f} دقيقة).",
                 "كل الأشكال: " + "، ".join(f"{k} ({v / tot * 100:.0f}%)" for k, v in sorted(fm.items(), key=lambda kv: -kv[1])) + "."]
    else:
        lines = ["التشكيل مجهول: الداتا مفيهاش حدث Starting XI أو Tactical Shift للمباريات دي."]
    lines += detail
    lines += ["المصدر: أحداث Starting XI وTactical Shift المسجّلة بإيد في الداتا، مش مستنتجة.",
              "الشكل المسجّل بيوصف التمركز الأساسي وقت الإعلان، مش الشكل الفعلي في كل لحظة."]
    return ("<h3>التشكيل المسجّل</h3>"
            + _tbl(["التاريخ", "التشكيل وتغييراته (الدقيقة)", "عدد التغييرات"], rows)
            + "<ul class='bul'>" + "".join(f"<li>{L(x)}</li>" for x in lines) + "</ul>")


'''
s = s[:old_start] + NEW + s[old_end:]
p.write_text(s, encoding='utf-8')
print('formation cell capped')
