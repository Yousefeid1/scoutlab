import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')

old = """        ev_rows.append([f"E{i}", lbl, fmt.format(d[k]), d["calc"].get(k, "-"), cmp_, f"{lvl}: {basis}"])
    parts.append(_tbl(["#", "المؤشر", "القيمة", "الحساب", "متوسط البطولة | الترتيب", "الثقة والأساس"], ev_rows))"""
new = """        src, covers = gaps.source_of(k)
        ev_rows.append([f"E{i}", lbl, fmt.format(d[k]), d["calc"].get(k, "-"), cmp_, f"{lvl}: {basis}",
                        f"{src}<br><span class='ev'>{covers}</span>"])
    parts.append(_tbl(["#", "المؤشر", "القيمة", "الحساب", "متوسط البطولة | الترتيب", "الثقة والأساس",
                       "المصدر واللي مش بيغطيه"], ev_rows))"""
assert old in s
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')
print('appendix widened')
