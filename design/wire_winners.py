import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')

if 'from . import charts, data, gaps, plan, weakness' in s and 'winners' not in s.split('\n')[10]:
    s = s.replace('from . import charts, data, gaps, plan, weakness',
                  'from . import charts, data, gaps, plan, weakness, winners', 1)

BLOCK = '''def winners_block(sc: Scout) -> str:
    """إيه اللي بيفرّق الفرق اللي كسبت عن اللي خسرت في نفس البطولة، وفين الفريق ده منه."""
    try:
        w = winners.analyse(sc.competition_id, sc.season_id, sc.team)
    except Exception as exc:  # noqa: BLE001
        return f"<h2>إيه اللي بيفرّق اللي كسب</h2><div class='def'>مش متاح: {L(str(exc))}</div>"
    if w.get("error"):
        return f"<h2>إيه اللي بيفرّق اللي كسب</h2><div class='def'>{L(w['error'])}</div>"
    rows = []
    for r in w["rows"]:
        if abs(r["effect"]) < 0.25:
            continue
        arrow = "أعلى" if r["diff"] > 0 else "أوطى"
        rows.append([r["label"], f"{r['winners']:g}", f"{r['losers']:g}",
                     f"{r['diff']:+g}", f"{r['effect']:+.2f}",
                     f"{r['mine']:g} ({r['percentile']:.0f}%)" if isinstance(r["mine"], (int, float)) else "-"])
    tbl = _tbl(["المؤشر", "اللي كسبوا", "اللي خسروا", "الفرق", "حجم الأثر d", f"{sc.team} (مكانه بين الفرق)"], rows)
    strong = [r for r in w["rows"] if abs(r["effect"]) >= 0.4]
    lines = [f"المقارنة بين أعلى {len(w['top'])} وأوطى {len(w['bottom'])} فريق بالنقاط في البطولة ({w['n_teams']} فريق).",
             "اللي بيظهر بقوة: " + "، ".join(f"{r['label']} (d {r['effect']:+.2f})" for r in strong[:3]) + ".",
             f"الفريق ده أقرب لنمط اللي خسروا في: " + "، ".join(
                 r["label"] for r in strong
                 if isinstance(r["mine"], (int, float)) and ((r["mine"] < r["losers"]) == (r["diff"] > 0))) + "."
             if any(isinstance(r["mine"], (int, float)) and ((r["mine"] < r["losers"]) == (r["diff"] > 0)) for r in strong)
             else "مفيش فرق قوي واضح الفريق ده واقف فيه ناحية اللي خسروا.",
             "ده ارتباط جوه البطولة دي: الفرق اللي كسبت كانت كده أكتر. مش سبب ومش ضمان، ومش معناه إن تقليد الرقم يكسب."]
    return ("<h2>إيه اللي بيفرّق اللي كسب</h2>"
            "<div class='def'>بنقارن الفرق اللي جمعت أكتر نقاط باللي جمعت أقل، ونقيس الفرق بينهم بحجم الأثر "
            "(d أكبر من 0.4 يعني فرق واضح). المؤشرات هنا هي اللي مدرب يقدر يغيّرها، مش موهبة.</div>"
            + tbl + "<ul class='bul'>" + "".join(f"<li>{L(x)}</li>" for x in lines) + "</ul>")


'''

anchor = 'def weakness_block(sc: Scout, d: dict, R: Refs) -> str:'
assert anchor in s
s = s.replace(anchor, BLOCK + anchor, 1)

# insert into the document right after the plan section
old = "    parts.append(plan_block(sc, d, R))"
assert old in s
s = s.replace(old, old + "\n    parts.append(winners_block(sc))", 1)
p.write_text(s, encoding='utf-8')
print('winners block wired')
