import pathlib, re

# ---------- report.py ----------
p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')

# 1) every purely numeric cell isolated LTR, globally, through the one table helper
old = '''def _tbl(head: list[str], rows: list[list]) -> str:
    h = "".join(f"<th>{L(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{L(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"'''
new = '''_NUM = re.compile(r"^[+\\-\\u2212]?\\d[\\d.,]*\\s*%?$|^[+\\-\\u2212]?\\d[\\d.,]*\\s*\\([^)]*\\)$")


def _cell(c) -> str:
    """خلية جدول: الأرقام بتتعزل LTR علشان الإشارة والسالب يفضلوا في مكانهم في RTL."""
    t = str(c)
    if _NUM.match(t.strip()):
        return f'<bdi dir="ltr" class="numc">{html.escape(t)}</bdi>'
    return L(t)


def _tbl(head: list[str], rows: list[list]) -> str:
    h = "".join(f"<th>{L(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{_cell(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"'''
assert old in s
s = s.replace(old, new, 1)

# 2) winners block: one precision (2 decimals), clean intro, no stray parens
start = s.index('def winners_block(sc: Scout) -> str:')
end = s.index('def weakness_block(', start)
NEW_W = '''def winners_block(sc: Scout) -> str:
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
        mine = f"{r['mine']:.2f} ({r['percentile']:.0f}%)" if isinstance(r["mine"], (int, float)) else "-"
        rows.append([r["label"], f"{r['winners']:.2f}", f"{r['losers']:.2f}",
                     f"{r['diff']:+.2f}", f"{r['effect']:+.2f}", mine])
    tbl = _tbl(["المؤشر", "اللي كسبوا", "اللي خسروا", "الفرق", "حجم الأثر d", f"{sc.team} (مكانه بين الفرق)"], rows)
    strong = [r for r in w["rows"] if abs(r["effect"]) >= 0.4]
    like_losers = [r for r in strong
                   if isinstance(r["mine"], (int, float)) and ((r["mine"] < r["losers"]) == (r["diff"] > 0))]
    lines = [
        f"المقارنة بين أعلى {len(w['top'])} فريق بالنقاط وأوطى {len(w['bottom'])} فريق في البطولة ({w['n_teams']} فريق).",
        "اللي بيظهر بقوة: " + "، ".join(f"{r['label']} (d {r['effect']:+.2f})" for r in strong[:3]) + ".",
        ("الفريق ده أقرب لنمط اللي خسروا في: " + "، ".join(r["label"] for r in like_losers) + ".") if like_losers
        else "مفيش فرق قوي واضح الفريق ده واقف فيه ناحية اللي خسروا.",
        "ده ارتباط جوه البطولة دي: الفرق اللي كسبت كانت كده أكتر، مش سبب ومش ضمان، ومش معناه إن تقليد الرقم يكسب.",
    ]
    return ("<h2>إيه اللي بيفرّق اللي كسب</h2>"
            "<div class='def'>بيتقارن أعلى ستة فرق بالنقاط بأوطى ستة، وبيتعرض بس المؤشرات اللي مدرب يقدر يغيّرها، "
            "والفرق لازم يكون حجم أثره d أكبر من 0.4 علشان يظهر.</div>"
            + tbl + "<ul class='bul'>" + "".join(f"<li>{L(x)}</li>" for x in lines) + "</ul>")


'''
s = s[:start] + NEW_W + s[end:]

# 3) definitions: one item per line instead of a pipe run-on
s = s.replace(")} | {L(", ")}<br>{L(")
p.write_text(s, encoding='utf-8')
print('report patched')

# ---------- theme ----------
t = pathlib.Path('/downloads/scoutlab/scoutlab/theme.py')
ts = t.read_text(encoding='utf-8')
ts = ts.replace("bdi { white-space:nowrap; }",
                "bdi { white-space:nowrap; }\n.numc { unicode-bidi:isolate; direction:ltr; font-variant-numeric:tabular-nums; }")
ts = ts.replace(".def { font-size:9.2pt; color:#9DB3A7; background:#0C1713; border:1px solid #14211C; padding:7px 11px; margin:6px 0; }",
                ".def { font-size:9.2pt; color:#9DB3A7; background:#0C1713; border:1px solid #14211C; padding:7px 11px; "
                "margin:6px 0; line-height:2.0; word-break:keep-all; }")
t.write_text(ts, encoding='utf-8')
print('theme patched')
