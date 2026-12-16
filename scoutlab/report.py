"""مولّد تقرير السكاوتنج: HTML (RTL) + PDF عن طريق Chrome headless."""
from __future__ import annotations

import base64
import html
import math
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from . import charts, data, gaps, plan, weakness, winners
from .nlp.ar import fix_counts as _fix_counts
from .analysis import Scout, player_phases
from .findings import CATALOG
from .metrics import CH3, CH5, DEFINITIONS, merge_details

LOGO = Path(__file__).resolve().parent.parent / "assets" / "statsbomb-logo.png"

# التقرير بيتقري في القاهرة، فأي طابع زمني بيتعرض لازم يكون بتوقيت القاهرة ومكتوب
# جنبه اسم المنطقة. zoneinfo مش إزاحة ثابتة، علشان التوقيت الصيفي لو رجع تاني.
TZ_NAME = "Africa/Cairo"


def local_stamp(moment=None) -> str:
    """الوقت الحالي بتوقيت القاهرة زي 2026-12-16 20:40."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        tz = ZoneInfo(TZ_NAME)
    except Exception:  # noqa: BLE001 - لو مفيش tzdata نرجع UTC بدل ما نقع
        tz = None
    now = (moment or datetime.now(tz))
    if tz is not None and now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    if tz is not None:
        now = now.astimezone(tz)
    return now.strftime("%Y-%m-%d %H:%M")
# كل نص بيتعرض على المستخدم بيمر من L، فبنجمعه علشان بوابة الجودة تفحص المصدر بالظبط
# مش الـHTML (حدود الخلايا والوسوم بتخلق إنذارات غلط)
_RENDERED: list[str] = []

_LAT = re.compile(r"[+\-\u2212]?[A-Za-z0-9\u00C0-\u024F][A-Za-z0-9\u00C0-\u024F\.\-\+/%'’ ×÷]*[A-Za-z0-9\u00C0-\u024F%]|[+\-\u2212]?[A-Za-z0-9]")


def L(s) -> str:
    """escape + لفّ الأرقام والكلام الإنجليزي في bdi علشان الترتيب يفضل صح جوه نص RTL.

    قبل الـescape بيتظبط مطابقة العدد للجمع/المفرد (8 ثغرة ← 8 ثغرات) من خريطة
    الأسماء في scoutlab/nlp/ar.py، وبعد كده بوابة الجودة بتتأكد إن التصحيح مسك كل حاجة.
    """
    s = _fix_counts(str(s))
    _RENDERED.append(s)
    out, pos = [], 0
    for m in _LAT.finditer(s):
        out.append(html.escape(s[pos:m.start()]))
        out.append(f'<bdi dir="ltr">{html.escape(m.group(0))}</bdi>')
        pos = m.end()
    out.append(html.escape(s[pos:]))
    return "".join(out)


def img(png: bytes, cap: str = "") -> str:
    b = base64.b64encode(png).decode()
    return f'<figure><img src="data:image/png;base64,{b}"><figcaption>{L(cap)}</figcaption></figure>'


def wilson(a: float, b: float, z: float = 1.645):
    if not b:
        return 0.0, 0.0
    p = a / b
    den = 1 + z * z / b
    c = (p + z * z / (2 * b)) / den
    h = z * math.sqrt(p * (1 - p) / b + z * z / (4 * b * b)) / den
    return max(0, c - h) * 100, min(1, c + h) * 100


def matches_ar(n: int) -> str:
    return "مباراة واحدة" if n == 1 else ("مباراتين" if n == 2 else (f"{n} مباريات" if n <= 10 else f"{n} مباراة"))


def confidence(key: str, d: dict) -> tuple[str, str]:
    """(مستوى الثقة، الأساس). الثقة هنا = ثقة إحصائية في استقرار الرقم، مش دقة الداتا نفسها."""
    n = d["n"]
    nd = d.get("ratio_nd", {}).get(key)
    if nd:
        a, b = nd
        lo, hi = wilson(a, b)
        lvl = "عالية" if b >= 150 else ("متوسطة" if b >= 40 else "منخفضة")
        return lvl, f"نسبة من {b:g} حالة، مجال ثقة 90%: {lo:.0f}% إلى {hi:.0f}%"
    lvl = "متوسطة" if n >= 6 else ("منخفضة" if n >= 3 else "منخفضة جدًا")
    return lvl, f"متوسط {matches_ar(n)} (مجال الثقة مش بيتحسب لعينة صغيرة)"


CHART_LABELS = {
    "ppda": "شدة الضغط PPDA (أقل = أقوى)", "press_regain": "نجاح الضغط", "bu_final_rate": "نجاح البناء من الخلف",
    "gk_long_share": "كرات الحارس الطويلة", "loss_own_half_shot_pm": "تسديدات بعد خسارتهم الكرة",
    "xg_pm": "xG لهم", "xga_pm": "xG عليهم", "box_conceded_pm": "دخول الخصوم لمنطقتهم",
    "sp_xg_for_share": "حصة الثوابت من xG", "sp_xga_pm": "xG ثوابت ضدهم", "pass_share": "حصة التمريرات",
    "cross_pm": "العرضيات"}

from .theme import REPORT_CSS as CSS


class Refs:
    def __init__(self):
        self.order: list[str] = []

    def __call__(self, key: str) -> str:
        if key not in self.order:
            self.order.append(key)
        return f"E{self.order.index(key) + 1}"


def _fcard(f: dict, R: Refs, d: dict) -> str:
    kind = {"threat": "خطر", "weak": "نقطة ضعف", "style": "سمة لعب"}[f["kind"]]
    lvl, basis = confidence(f["key"], d)
    return (f'<div class="card {f["kind"]}"><span class="tag {f["kind"]}">{kind}</span>{L(f["obs"])} '
            f'<span class="ev">[{R(f["key"])}]</span>'
            f'<div class="rec"><b>التصرف:</b> {L(f["rec"])}</div>'
            f'<div class="conf">ثقة {lvl}: {L(basis)}</div></div>')


_NUM = re.compile(r"^[+\-\u2212]?\d[\d.,]*\s*%?$|^[+\-\u2212]?\d[\d.,]*\s*\([^)]*\)$")


def _wrap_tables(html: str) -> str:
    """كل جدول جوه حاوية سكرول أفقية: الصفحة نفسها متبقاش أوسع من الشاشة، الجدول بس هو اللي بيتزحلق."""
    html = re.sub(r"<table([^>]*)>", lambda m: '<div class="tblwrap"><table%s>' % m.group(1), html)
    return html.replace("</table>", '</table></div><div class="tblhint">اسحب الجدول أفقيًا تشوف باقي الأعمدة ←</div>')

class Raw(str):
    """خلية فيها HTML متبني ومُهرَّب بالفعل (زي <br> بين المصدر واللي بيغطيه)."""


def _cell(c) -> str:
    """خلية جدول: الأرقام بتتعزل LTR علشان الإشارة والسالب يفضلوا في مكانهم في RTL."""
    if isinstance(c, Raw):
        return str(c)
    t = str(c)
    if "<bdi" in t:          # already isolated by L()/_d(): متلفّهاش تاني وإلا تبقى كتلة واحدة مش بتتكسر
        return t
    if _NUM.match(t.strip()):
        return f'<bdi dir="ltr" class="numc">{html.escape(t)}</bdi>'
    return L(t)


def _tbl(head: list[str], rows: list[list]) -> str:
    h = "".join(f"<th>{L(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{_cell(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


def _short(nm: str) -> str:
    p = nm.split()
    return f"{p[0]} {p[-1]}" if len(p) > 2 else nm


def _fx(x) -> str:
    return f"{x:g}"


NBH = "\u2011"          # شرطة غير قابلة للكسر، علشان التاريخ ما يتقسمش على سطرين


def _d(date: str) -> str:
    return str(date).replace("-", NBH)


def _teams(n: int) -> str:
    """فريق/فرق حسب العدد: 3-10 جمع، 11+ مفرد."""
    from .nlp.ar import counted
    return counted(n, "فريق", "فرق")


def formation_block(sc: Scout) -> str:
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
        what = "في الأدوار" if len(shapes) == 1 else "في الشكل"
        if n_ch == 0:
            cell = f"{shapes[0]} طول المباراة"
        elif n_ch == 1:
            cell = f"{shapes[0]} · تغيير واحد {what} عند {mins[0]}"
        elif n_ch == 2:
            cell = f"{shapes[0]} · تغييرين {what} عند {'، '.join(mins)}"
        elif n_ch <= 10:
            cell = f"{shapes[0]} · {n_ch} تغييرات {what} (أولها {mins[0]} و{mins[1]})"
        else:
            cell = f"{shapes[0]} · {n_ch} تغيير {what} (أولها {mins[0]} و{mins[1]})"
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


def winners_block(sc: Scout) -> str:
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
        f"المقارنة بين أعلى {len(w['top'])} {_teams(len(w['top']))} بالنقاط وأوطى {len(w['bottom'])} {_teams(len(w['bottom']))} في البطولة ({w['n_teams']} {_teams(w['n_teams'])}).",
        "اللي بيظهر بقوة: " + "، ".join(f"{r['label']} (d {r['effect']:+.2f})" for r in strong[:3]) + ".",
        ("الفريق ده أقرب لنمط اللي خسروا في: " + "، ".join(r["label"] for r in like_losers) + ".") if like_losers
        else "مفيش فرق قوي واضح الفريق ده واقف فيه ناحية اللي خسروا.",
        "ده ارتباط جوه البطولة دي: الفرق اللي كسبت كانت كده أكتر، مش سبب ومش ضمان، ومش معناه إن تقليد الرقم يكسب.",
    ]
    return ("<h2>إيه اللي بيفرّق اللي كسب</h2>"
            "<div class='def'>بيتقارن أعلى ستة فرق بالنقاط بأوطى ستة، وبيتعرض بس المؤشرات اللي مدرب يقدر يغيّرها، "
            "والفرق لازم يكون حجم أثره d أكبر من 0.4 علشان يظهر.</div>"
            + tbl + "<ul class='bul'>" + "".join(f"<li>{L(x)}</li>" for x in lines) + "</ul>")


def weakness_block(sc: Scout, d: dict, R: Refs) -> str:
    w = weakness.analyse(d, sc.details, merge_details(sc.results, "opp"))
    n = d["n"]
    rows = []
    for i, it in enumerate(w["items"], 1):
        bk = it.get("bench_key")
        bench = CATALOG[bk]["fmt"].format(sc.stats[bk]["mean"]) if bk and bk in sc.stats else "-"
        ev = f" ({R(bk)})" if bk else ""
        rows.append([i, it["title"] + ev, f"{it['xg_pm']:.2f}", f"{it['cases']:g}", it["confidence"], bench, it["detail"]])
    out = ["<h2>نقاط الضعف مرتبة بتأثيرها على النتيجة</h2>",
           "<div class='def'><b>إزاي الترتيب:</b> بالـ xG المستقبَل لكل مباراة من كل نقطة ضعف (xG = الأهداف المتوقعة اللي بتتخسر، فهو أقرب مقياس لتأثيرها على النتيجة). "
           "الفئات بتتداخل (مرتدة ممكن تكون بعد خسارة كرة مثلًا) فالأرقام مش بتتجمع. عدد الحالات هو عدد التسديدات أو الأحداث اللي الرقم مبني عليها، "
           f"والثقة بتجمع عدد الحالات (أقل من 10 منخفضة، 10 إلى 29 متوسطة، 30 فأكتر عالية) وعدد المباريات ({L(matches_ar(n))}).</div>",
           _tbl(["#", "نقطة الضعف", "xG مستقبَل / مباراة", "عدد الحالات", "الثقة", "متوسط البطولة", "الأساس"], rows)]
    if w["channels"]:
        out.append("<h3>من أي جهة بيتكسروا (تسديدات ضدهم حسب الجهة، من وجهة نظر المهاجم)</h3>" + _tbl(
            ["الجهة", "تسديدات", "xG", "أهداف", "دخول الثلث الأخير"],
            [[c["name"], c["shots"], f"{c['xg']:.2f}", c["goals"], f"{c['entries']:g}"] for c in w["channels"]]))
    if w["zones"]:
        out.append("<h3>المناطق اللي بيتسدد منها عليهم</h3>" + _tbl(
            ["المنطقة", "تسديدات", "xG", "xG / مباراة", "أهداف"],
            [[z["name"], z["shots"], f"{z['xg']:.2f}", f"{z['xg_pm']:.2f}", z["goals"]] for z in w["zones"]]))
    if w["loss_bands"]:
        out.append("<h3>فين بيخسروا الكرة في نصفهم (من وجهة نظرهم)</h3>" + _tbl(
            ["الجهة", "خسائر", "انتهت بتسديدة ضدهم خلال 15 ث"],
            [[b["name"], b["losses"], b["dangerous"]] for b in w["loss_bands"]]))
    out.append("<div class='def'>تقسيم المناطق: six-yard = x≥114 و30≤y≤50. المنطقة = x≥102 و18≤y≤62. الجناح داخل المنطقة = برّه عرض 30 إلى 50. "
               "التسديدات من غير ركلات الجزاء. الجهات بنفس تقسيم الخمس جهات في القسم 5.</div>")
    return "".join(out)


def plan_block(sc: Scout, d: dict, R: Refs) -> str:
    p = plan.build(sc)
    weaks = [f for f in sc.findings if f["kind"] == "weak"][:4]
    thr = [f for f in sc.findings if f["kind"] == "threat"][:3]
    o = ["<h2>الخطة المقترحة ضدهم: فرضية للتجربة</h2>",
         "<div class='banner'><b>دي فرضية مبنية على الأرقام مش ضمان.</b> الداتا مفيهاش حاجة عن لاعبينك ولا حالتهم ولا عن نتايج شكل ضد شكل، "
         "والمدرب بيشوف اللاعبين كل يوم. اعتبر كل بند اقتراح تجرّبه وتصحّحه، وكل بند تحته الرقم اللي طلّعه.</div>"]
    fm = sc.derived.get("formation_minutes") or {}
    if fm:
        main = max(fm, key=fm.get)
        o.append(f"<p>شكلهم المسجّل الأساسي: <b>{L(main)}</b>. الداتا مفيهاش نتايج بتقول إن شكل معيّن بيكسب ضده، فاختيار الشكل تحت استنتاج من مؤشراتهم مش من نتايج.</p>")
    else:
        o.append("<p>شكلهم المسجّل: مجهول في الداتا.</p>")
    o.append("<h3>الشكل المقترح ولماذا</h3><ol class='plan'>" + "".join(
        f"<li><b>{L(s['shape'])}</b>: {L(s['why'])} " + " ".join(f"<span class='ev'>[{R(k)}]</span>" for k in s["keys"]) + "</li>"
        for s in p["shapes"]) + "</ol>")
    if p["lanes"]:
        o.append("<h3>الجهات</h3><ul>" + "".join(f"<li>{L(l['text'])} " + " ".join(f"<span class='ev'>[{R(k)}]</span>" for k in l["keys"]) + "</li>" for l in p["lanes"]) + "</ul>")
    o.append("<h3>التوصيات (كل واحدة مربوطة برقمها)</h3><ol class='plan'>")
    seen = set()
    for f in weaks + thr:
        if f["rec"] in seen:
            continue
        seen.add(f["rec"])
        lvl, _ = confidence(f["key"], d)
        o.append(f"<li>{L(f['rec'])} <span class='ev'>[{R(f['key'])}]</span> <span class='conf'>(الرقم: {L(f['obs'])} | ثقة {lvl})</span></li>")
    o.append("</ol>")
    if p["readings"]:
        o.append("<h3>لما الأرقام بتحتمل قراءتين</h3>")
        for rd in p["readings"]:
            ra, rb = rd["A"], rd["B"]
            refs = lambda keys: " ".join(f"<span class='ev'>[{R(k)}]</span>" for k in keys)   # noqa: E731
            o.append(f"<div class='card'><b>{L(rd['theme'])}</b><div class='two'><div><b>القراءة الأولى:</b> {L(ra['text'])} {refs(ra['keys'])}</div>"
                     f"<div><b>القراءة التانية:</b> {L(rb['text'])} {refs(rb['keys'])}</div></div>"
                     "<div class='conf'>الداتا لوحدها مش بتحسم بين القراءتين، القرار للمدرب.</div></div>")
    return "".join(o)


def build_html(sc: Scout, for_team: str | None = None, generated: str = "") -> tuple[str, dict]:
    d = dict(sc.derived)
    d["_team"] = sc.team
    R = Refs()
    F = d["totals_for"]
    n = d["n"]
    comp = sc.meta["competition"]
    by_sec: dict[str, list] = {}
    for f in sc.findings:
        by_sec.setdefault(f["sec"], []).append(f)
    _RENDERED.clear()
    parts: list[str] = []

    # الغلاف
    rows = []
    for r in sc.results:
        m = r["match"]
        h, a = data.home_away(m)
        rows.append([m["match_date"], f"{h} {m['home_score']}-{m['away_score']} {a}", m["competition_stage"]["name"]])
    title = f"تقرير سكاوتنج: {sc.team}"
    parts.append(f"<h1>{L(title)}</h1><div class='sub'>{L(comp['competition_name'] + ' ' + comp['season_name'])}"
                 + (f" | تجهيز لمواجهة {L(for_team)}" if for_team else "") + "</div>")
    parts.append(_tbl(["التاريخ", "المباراة", "الدور"], rows))
    closed = sum(1 for g in gaps.GAPS if "مفيش حل" not in g[4])
    parts.append(
        f'<div class="banner"><span class="lbl">حدود التقرير، قبل أي رقم</span>'
        f'<ul style="margin:6px 0 0;padding-inline-start:18px">'
        f'<li>مبني على {matches_ar(n)} للفريق، ومقارنة بمتوسط {sc.meta["n_teams"]} فريق في البطولة لحد تاريخ القطع '
        f'<bdi>{L(sc.meta["cutoff"])}</bdi>. اتجاهات مش حقائق ثابتة.</li>'
        f'<li>{len(gaps.MEASURED)} أرقام مقيسة من أحداث مسجّلة، و{len(gaps.INFERRED)} حاجات مستنتجة (القايمة كاملة في «المقيس مقابل المستنتج»).</li>'
        f'<li>{len(gaps.GAPS)} ثغرات معروفة: {closed} ليها حل من نفس الداتا وهيتقاس قبل وبعد، '
        f'{len(gaps.GAPS) - closed} مالهاش حل غير ببيانات مش موجودة (تتبع/كاميرات). التفاصيل في قسم «الثغرات وحلولها».</li>'
        f'<li>مفيش بيانات لاعبين بدون كرة، ومفيش مواقع لاعبين لحظة الكرات الثابتة، فالحكم على المراقبة استنتاج.</li>'
        f'</ul></div>')

    parts.append(gaps.split_block())

    parts.append(formation_block(sc))

    # الملخص
    threats = [f for f in sc.findings if f["kind"] == "threat"][:4]
    weaks = [f for f in sc.findings if f["kind"] == "weak"][:4]
    parts.append("<h2>الملخص التنفيذي</h2>")
    parts.append("<h3>اللي لازم تخاف منه</h3>" + ("".join(_fcard(f, R, d) for f in threats) or "<p>مفيش مؤشر خطر خارج عن المتوسط بشكل واضح في العينة دي.</p>"))
    parts.append("<h3>اللي تقدر تستغله</h3>" + ("".join(_fcard(f, R, d) for f in weaks) or "<p>مفيش نقطة ضعف واضحة في العينة دي.</p>"))
    plan_src = (weaks + threats)
    plan_src.sort(key=lambda f: -abs(f["z"]))
    seen, plan = set(), []
    for f in plan_src:
        if f["rec"] not in seen:
            seen.add(f["rec"]); plan.append(f)
        if len(plan) == 6:
            break
    parts.append("<h3>خطة المدرب (مختصرة)</h3><ol class='plan'>" + "".join(
        f"<li>{L(f['rec'])} <span class='ev'>[{R(f['key'])}]</span></li>" for f in plan) + "</ol>")
    pk = [k for k in ("ppda", "press_regain", "bu_final_rate", "gk_long_share", "loss_own_half_shot_pm", "xg_pm", "xga_pm",
                      "box_conceded_pm", "sp_xg_for_share", "sp_xga_pm", "pass_share", "cross_pm") if k in sc.stats]
    labels = {k: CHART_LABELS.get(k, CATALOG[k]["label"]) for k in pk}
    parts.append(img(charts.chart_percentiles(d, sc.stats, pk, labels),
                     "مكان الفريق بين فرق البطولة: طول العمود مئين الترتيب (0-100). الرقم الرمادي عند نهاية العمود هو المئين، "
                     "والفاتح بعده هو القيمة الخام للمؤشر. المقياس الأفقي واحد للكل، والقيم الخام بوحدات مختلفة فمقارنتها ببعضها مالهاش معنى."))

    parts.append(weakness_block(sc, d, R))
    parts.append(plan_block(sc, d, R))
    parts.append(winners_block(sc))

    # بناء اللعب
    parts.append("<h2>3. بناء اللعب من الخلف وخسارة الكرة</h2>")
    parts.append(f"<div class='def'><b>تعريفات:</b> {L(DEFINITIONS['bu_final_rate'])}<br>{L(DEFINITIONS['loss_own_half_pm'])}<br>{L(DEFINITIONS['loss_own_half_shot_pm'])}<br>{L(DEFINITIONS['gk_long_share'])}</div>")
    parts.append("".join(_fcard(f, R, d) for f in by_sec.get("build", [])) or "<p>مفيش انحراف واضح عن المتوسط في البناء.</p>")
    parts.append(img(charts.chart_losses(sc.details), "أماكن خسارة الكرة في نصفهم الدفاعي. الأحمر = اتسجّلت عليهم تسديدة خلال 15 ثانية"))
    parts.append(_tbl(["المؤشر", "القيمة", "الأساس"], [
        ["استحواذات بدأت في ثلثهم الدفاعي (للمباراة)", f"{d['bu_poss_pm']:.1f}", d["calc"]["bu_poss_pm"]],
        ["وصلت للثلث الأخير", f"{d['bu_final_rate']:.1f}%", d["calc"]["bu_final_rate"]],
        ["خسارة في نصفهم (للمباراة)", f"{d['loss_own_half_pm']:.1f}", d["calc"]["loss_own_half_pm"]],
        ["تسديدات ضدهم بعد الخسارة (للمباراة)", f"{d['loss_own_half_shot_pm']:.2f}", d["calc"]["loss_own_half_shot_pm"]],
        ["تمريرات الحارس الطويلة", f"{d['gk_long_share']:.1f}%", d["calc"]["gk_long_share"]]]))
    for k in ("bu_final_rate", "loss_own_half_shot_pm", "gk_long_share", "loss_own_half_pm"):
        R(k)

    # الضغط
    parts.append("<h2>4. الضغط وأماكن تفعيله</h2>")
    parts.append(f"<div class='def'><b>تعريفات (متنازع عليها):</b> {L(DEFINITIONS['ppda'])} التريجر مستنتج من الحدث اللي قبل الضغطة بحد أقصى 6 ثواني (مش فيديو). {L(DEFINITIONS['press_regain'])}</div>")
    parts.append("".join(_fcard(f, R, d) for f in by_sec.get("press", [])) or "<p>الضغط قريب من متوسط البطولة.</p>")
    parts.append(img(charts.chart_press(sc.details, d), "خريطة الضغط والأحداث اللي بتسبق الضغطة"))
    parts.append(_tbl(["المؤشر", "القيمة", "الأساس"], [
        ["PPDA", f"{d['ppda']:.1f}", d["calc"]["ppda"]],
        ["Pressures للمباراة", f"{d['press_pm']:.0f}", d["calc"]["press_pm"]],
        ["نسبة الاسترجاع خلال 5 ث", f"{d['press_regain']:.1f}%", d["calc"]["press_regain"]],
        ["counter-press من الضغطات", f"{d['counterpress_share']:.1f}%", d["calc"]["counterpress_share"]],
        ["ضغطات في الثلث الأخير", f"{d['press_final_share']:.1f}%", d["calc"]["press_final_share"]]]))
    for k in ("ppda", "press_regain", "press_final_share"):
        R(k)

    # الدخول
    parts.append("<h2>5. دخول الثلث الأخير والمنطقة حسب الجهة</h2>")
    parts.append(f"<div class='def'><b>تعريفات:</b> {L(DEFINITIONS['box_for_maxshare'])} الثلث الأخير = x ≥ 80. الجهات خمسة (عرض كل واحدة 16 ياردة): {L(' | '.join(CH5))}. اليمين/اليسار من وجهة نظر الفريق المهاجم.</div>")
    parts.append("".join(_fcard(f, R, d) for f in by_sec.get("entries", [])) or "<p>توزيع الدخول متوازن وقريب من المتوسط.</p>")
    parts.append(img(charts.chart_entries(d), "دخولهم والدخول عليهم"))
    parts.append(_tbl(["الجهة", "الثلث الأخير لهم", "الثلث الأخير عليهم"],
                      [[CH5[i], f"{d['ft_for'][i]:g}", f"{d['ft_against'][i]:g}"] for i in range(5)])
                 + _tbl(["جهة المنطقة", "لهم", "عليهم"], [[CH3[i], f"{d['box_for'][i]:g}", f"{d['box_against'][i]:g}"] for i in range(3)]))
    for k in ("box_for_maxshare", "box_against_maxshare", "box_conceded_pm"):
        R(k)

    # الكرات الثابتة
    parts.append("<h2>6. الكرات الثابتة: مين بيهاجم أنهي منطقة</h2>")
    parts.append(f"<div class='def'><b>تعريفات:</b> منطقة الركنية بتتحدد من نقطة وصول التمريرة ونسبة لجهة التنفيذ (near/far). 'First contact' = المستلم المسجّل في الداتا. الداتا مفيهاش توزيع المراقبة (marking) ولا أماكن اللاعبين قبل التمريرة، فمش بنحكم على zonal/man. {L(DEFINITIONS['sp_xg_for_share'])}</div>")
    parts.append("".join(_fcard(f, R, d) for f in by_sec.get("set", [])) or "<p>الكرات الثابتة قريبة من المتوسط في الجودة.</p>")
    C = sc.details.get("corners", [])
    parts.append(img(charts.chart_corners(sc.details), "ركنياتهم"))
    if C:
        zc = Counter(c["zone"] for c in C)
        tk = Counter(_short(c["taker"]) for c in C)
        rc = Counter(_short(c["recipient"]) for c in C if c["recipient"])
        parts.append(_tbl(["المؤشر", "القيمة"], [
            ["ركنيات للمباراة", f"{d['corners_pm']:.1f} ({F.get('corners', 0):g} إجمالي)"],
            ["قصيرة (طول التمريرة أقل من 14 ياردة)", f"{F.get('corners_short', 0):g} من {F.get('corners', 0):g}"],
            ["انتهت بتسديدة", f"{F.get('corner_shots', 0):g}"],
            ["xG من الركنيات", f"{F.get('corner_xg', 0):.2f}"],
            ["المنفّذين", "، ".join(f"{k} ({v})" for k, v in tk.most_common(3))],
            ["أكتر مستلمين مسجّلين", "، ".join(f"{k} ({v})" for k, v in rc.most_common(4)) or "لا يوجد"],
            ["أماكن الاستقبال", "، ".join(f"{k} ({v})" for k, v in zc.most_common())]]))
    CO = merge_details(sc.results, "opp").get("corners", [])
    if CO:
        zc2 = Counter(c["zone"] for c in CO)
        parts.append(f"<h3>الركنيات اللي اتعملت ضدهم</h3>" + _tbl(["المؤشر", "القيمة"], [
            ["ركنيات ضدهم", f"{len(CO)}"],
            ["انتهت بتسديدة", f"{sum(c['shot'] for c in CO)}"],
            ["xG ضدهم من الركنيات", f"{sum(c['shot_xg'] for c in CO):.2f}"],
            ["أماكن استقبال الخصوم", "، ".join(f"{k} ({v})" for k, v in zc2.most_common())]]))
    parts.append(_tbl(["المؤشر", "القيمة", "الأساس"], [
        ["حصة الثوابت من xG", f"{d['sp_xg_for_share']:.1f}%", d["calc"]["sp_xg_for_share"]],
        ["xG ثوابت ضدهم (للمباراة)", f"{d['sp_xga_pm']:.2f}", d["calc"]["sp_xga_pm"]],
        ["أخطاء في ثلثهم الدفاعي", f"{d['fouls_own_third_pm']:.1f}", d["calc"]["fouls_own_third_pm"]]]))
    for k in ("sp_xg_for_share", "sp_xga_pm", "fouls_own_third_pm"):
        R(k)

    # التسديد
    parts.append("<h2>7. التسديد والـ xG حسب الموقف</h2>")
    parts.append(f"<div class='def'><b>تعريفات:</b> xG هنا هو statsbomb_xg المسجّل في الداتا (مش موديل من عندنا). الجزاء مستبعد من المؤشرات المجمّعة. الموقف: open = لعب مفتوح، counter = مرتدة، corner، fk = ضربة حرة، throwin، other.</div>")
    parts.append("".join(_fcard(f, R, d) for f in by_sec.get("shots", [])) or "<p>جودة وكمية الفرص قريبة من المتوسط.</p>")
    parts.append(img(charts.chart_shots(sc.details, d), "تسديداتهم وتوزيع xG حسب الموقف"))
    A = d["totals_against"]
    grp = [("open", "لعب مفتوح"), ("counter", "مرتدة"), ("corner", "ركنية"), ("fk", "ضربة حرة"), ("throwin", "رمية"), ("other", "أخرى"), ("pen", "جزاء")]
    parts.append(_tbl(["الموقف", "تسديدات لهم", "xG لهم", "أهداف لهم", "تسديدات عليهم", "xG عليهم", "أهداف عليهم"],
        [[nm, f"{F.get('sh_'+g,0):g}", f"{F.get('xg_'+g,0):.2f}", f"{F.get('goals_'+g,0):g}", f"{A.get('sh_'+g,0):g}", f"{A.get('xg_'+g,0):.2f}", f"{A.get('goals_'+g,0):g}"] for g, nm in grp]
        + [["الإجمالي", f"{F.get('shots',0):g}", f"{F.get('xg',0):.2f}", f"{F.get('goals',0):g}", f"{A.get('shots',0):g}", f"{A.get('xg',0):.2f}", f"{A.get('goals',0):g}"]]))
    for k in ("xg_pm", "xga_pm"):
        R(k)

    # لاعبين
    ph = player_phases(d, min_minutes=60 if n > 1 else 45)
    parts.append("<h2>8. اللاعبين اللي شايلين كل مرحلة</h2>")
    parts.append(f"<div class='def'><b>تعريفات:</b> {L(DEFINITIONS['top_prog_share'])} خروج من الثلث الدفاعي = تمريرة ناجحة بتبدأ x<40 وتنتهي x≥40. xA = مجموع xG للتسديدات اللي اتصنعت بتمريرة مفتاحية من اللاعب. الحد الأدنى للدقايق {'60' if n > 1 else '45'}.</div>")
    parts.append("".join(_fcard(f, R, d) for f in by_sec.get("players", [])))
    parts.append(img(charts.chart_players(ph["all"]), "تقدّم الكرة وصناعة وتسجيل الخطر"))
    def row(r, extra):
        return [_short(r["name"]), f"{r['min']:.0f}"] + extra(r)
    parts.append(_tbl(["المرحلة", "اللاعبين (الدقايق | الرقم)"], [
        ["بناء من الخلف (خروج من الثلث)", "، ".join(f"{_short(r['name'])} ({r['min']:.0f} د | {r.get('bu_exit',0):g})" for r in ph["build"])],
        ["تقدم الكرة (تمريرات + carries)", "، ".join(f"{_short(r['name'])} ({r['min']:.0f} د | {r['prog']:g})" for r in ph["progress"])],
        ["صناعة (xA)", "، ".join(f"{_short(r['name'])} ({r['min']:.0f} د | {r.get('xa',0):.2f})" for r in ph["create"])],
        ["إنهاء (xG)", "، ".join(f"{_short(r['name'])} ({r['min']:.0f} د | {r.get('xg',0):.2f})" for r in ph["finish"])],
        ["ضغط (pressures)", "، ".join(f"{_short(r['name'])} ({r['min']:.0f} د | {r.get('press',0):g})" for r in ph["press"])],
        ["ثوابت (منفّذين)", "، ".join(f"{_short(r['name'])} ({r['min']:.0f} د | {r.get('corner_taken',0)+r.get('fk_taken',0):g})" for r in ph["setpiece"])]]))
    R("top_prog_share")

    parts.append(gaps.gaps_block())

    # الملحق
    try:
        from .ml import section as ml_section
        parts.append(ml_section.render(sc))
    except Exception:  # noqa: BLE001
        pass
    parts.append("<h2 class='pb'>الملحق أ: جدول الأدلة (كل رقم في التقرير مرجعه هنا)</h2>")
    ev_rows = []
    for i, k in enumerate(R.order, 1):
        st = sc.stats.get(k)
        lbl = CATALOG[k]["label"]
        fmt = CATALOG[k]["fmt"]
        lvl, basis = confidence(k, d)
        if st:
            from .findings import rank_of
            r, nt = rank_of(sc.stats, k, sc.team)
            cmp_ = f"{fmt.format(st['mean'])} | {r} من {nt}"
        else:
            cmp_ = "-"
        src, covers = gaps.source_of(k)
        ev_rows.append([f"E{i}", lbl, fmt.format(d[k]), d["calc"].get(k, "-"), cmp_, f"{lvl}: {basis}",
                        Raw(f"{L(src)}<br><span class='ev'>{L(covers)}</span>")])
    parts.append(_tbl(["#", "المؤشر", "القيمة", "الحساب", "متوسط البطولة | الترتيب", "الثقة والأساس",
                       "المصدر واللي مش بيغطيه"], ev_rows))

    parts.append("<h2>الملحق ب: حدود الداتا (اللي ماقدرناش نحسبه)</h2><ul>"
                 "<li><b>مفيش tracking:</b> أحداث بس. ارتفاع الخط الدفاعي، التباعد بين الخطوط، الجري من غير كرة، وتوزيع المراقبة في الكرات الثابتة مش متاحين. استخدمنا ارتفاع الـ pressures كبديل لارتفاع الضغط.</li>"
                 "<li><b>الـ press trigger مستنتج</b> من آخر حدث للخصم قبل الضغطة (حد أقصى 6 ثواني). مش بديل عن مشاهدة الفيديو.</li>"
                 "<li><b>الاستحواذ:</b> بنستخدم حصة التمريرات كبديل، مش زمن الاستحواذ.</li>"
                 "<li><b>الأشواط الإضافية</b> محسوبة في المؤشرات 'للمباراة' (أي مباراة فيها وقت إضافي بتتضخّم شوية).</li>"
                 "<li><b>الداتا اتسجّلت يدويًا</b> بواسطة StatsBomb: ممكن فيها أخطاء تسجيل صغيرة، وإحداثيات الأحداث تقريبية.</li>"
                 "<li><b>عينة صغيرة:</b> لما n أقل من 5 مباريات، الترتيب بين الفرق بيتأثر بمباراة واحدة غريبة.</li>"
                 "<li><b>الدوري المصري غير مغطى</b> في الداتا المفتوحة.</li></ul>")

    logo = ""
    if LOGO.exists():
        logo = f'<img src="data:image/png;base64,{base64.b64encode(LOGO.read_bytes()).decode()}">'
    parts.append(f'<div class="foot">{logo}<b>مصدر البيانات: StatsBomb (open data).</b> '
                 'التحليل والاستنتاجات دي من إنتاج ScoutLab ومش بالضرورة رأي StatsBomb. '
                 'البيانات متاحة للبحث والتعلم بموجب Public Data User Agreement من StatsBomb، '
                 'ولازم أي نشر لتحليل مبني عليها يذكر StatsBomb كمصدر ويحمل شعارها. '
                 f'تاريخ الإنشاء: <bdi dir="ltr">{html.escape(generated or local_stamp())}</bdi> '
                 f'بتوقيت القاهرة (<bdi dir="ltr">{TZ_NAME}</bdi>).</div>')
    body = "\n".join(parts)
    body = _wrap_tables(body)
    doc = f'<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{L(title)}</title><style>{CSS}</style></head><body>{body}</body></html>'
    # بوابة الجودة العربية: في الوضع strict التقرير مابيطلعش لو فيه مخالفة قاعدة،
    # والرسالة بتقول القاعدة والجملة علشان اللي كتب النص يصلحها في ثانية.
    from .nlp import gate
    res = gate.enforce_strings(_RENDERED)
    if res["mode"] != "off":
        doc = doc.replace("</body>", f"<div class='foot'>{L(gate.line(res))}</div></body>")
    return doc, {"evidence_order": R.order, "arabic": {"sentences": res["sentences"],
                                                      "findings": len(res["findings"]),
                                                      "suppressed": res["suppressed"],
                                                      "mode": res["mode"]}}


def to_pdf(html_path: Path, pdf_path: Path) -> None:
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        raise SystemExit("محتاج Chrome أو Chromium متنصّب علشان تصدير PDF")
    subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
