# -*- coding: utf-8 -*-
"""صفحة حكم على كل لاعب في مباراة فيها 360: حجم المشاركة، القيمة المضافة، وفصل التنفيذ عن القرار."""
from __future__ import annotations

import html
import json
from pathlib import Path

from . import data, decision, vaep, xt

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "precomputed" / "vaep_wc22.json"
XT = ROOT / "precomputed" / "xt_1267_107.json"

VERDICT_STYLE = {
    "بيختار صح وبيعمل صح": "#45D6A4",
    "بيحاول صح وبيعمل غلط في التنفيذ": "#E0B25C",
    "بيختار غلط بشكل متكرر": "#E4556B",
    "مختلط": "#9DB3A7",
    "مشاركة قليلة": "#6E8A7C",
}


def _load_models():
    xtm = xt.load(XT) if XT.exists() else None
    decision.XT = xtm
    if MODEL.exists():
        m = json.loads(MODEL.read_text(encoding="utf-8"))
        decision.VAEP = {"w": m["weights"], "n": m["trained_on"]["rows"]}
        return m
    return None


def _value_added(events, team, frames_by_id) -> dict:
    """مجموع VAEP للاختيارات اللي اللاعب عملها (تمريرات)."""
    out: dict[str, float] = {}
    for e in events:
        if e.get("type", {}).get("name") != "Pass" or (e.get("team") or {}).get("name") != team:
            continue
        name = (e.get("player") or {}).get("name") or "غير معروف"
        f = frames_by_id.get(e.get("id"))
        a, b = e.get("location"), (e.get("pass") or {}).get("end_location")
        if not f or not a or not b or decision.VAEP is None or decision.XT is None:
            continue
        out[name] = out.get(name, 0.0) + vaep.option_value(decision.VAEP, decision.XT, a, b, f)
    return out


def build(match_id: int, home: str, away: str, title: str) -> str:
    model = _load_models()
    events = data.events(match_id)
    frames = data.three_sixty(match_id) or []
    by_id = {f.get("event_uuid"): (f.get("freeze_frame") or []) for f in frames if f.get("event_uuid")}
    parts = []
    for team in (home, away):
        split = decision.match_split(events, team, frames)
        added = _value_added(events, team, by_id)
        rows = []
        for name, p in sorted(split["players"].items(), key=lambda kv: -kv[1]["passes"])[:14]:
            v = decision.verdict(p)
            rows.append(
                f"<tr><td data-l='اللاعب'>{html.escape(name)}</td>"
                f"<td class='n' data-l='تمريرات'><bdi dir='ltr'>{p['passes']}</bdi></td>"
                f"<td class='n' data-l='أخطاء تنفيذ'><bdi dir='ltr'>{p['exec_rate']*100:.0f}%</bdi></td>"
                f"<td class='n' data-l='أخطاء قرار'><bdi dir='ltr'>{p['dec_rate']*100:.0f}%</bdi></td>"
                f"<td class='n' data-l='VAEP مضاف'><bdi dir='ltr'>{added.get(name, 0.0):+.3f}</bdi></td>"
                f"<td data-l='الحكم'><span class='tag' style='background:{VERDICT_STYLE.get(v, '#9DB3A7')}'>{v}</span></td></tr>")
        parts.append(f"<h2>{html.escape(team)}</h2><table class='vt'><thead><tr><th>اللاعب</th><th>تمريرات</th>"
                     f"<th>أخطاء تنفيذ</th><th>أخطاء قرار</th><th>VAEP مضاف</th><th>الحكم</th></tr></thead>"
                     f"<tbody>{''.join(rows)}</tbody></table>")
    limits = ("<ul class='bul'>"
              "<li>القرار مقيس من الـ freeze frame: كل زميل كان متاح في لحظة التمريرة، والاختيار بيتقارن بأحسن اختيار متاح.</li>"
              "<li>الاختيار قيمته VAEP: احتمال إتمام التمريرة × قيمة الوصول − احتمال فقدها × قيمة ما يُخسر.</li>"
              "<li>احتمال الإتمام من logistic regression بميزات: المسافة، المسار مقفول، ضغط على المستلم، الزاوية، جوّه المنطقة.</li>"
              "<li>النموذج اتدرّب على 20 مباراة (12 من كأس العالم 2022 و8 من يورو 2020) والتقييم على المباراة دي محجوزة: "
              f"AUC {model['held_out']['auc'] if model else '-'} وBrier {model['held_out']['brier'] if model else '-'}.</li>"
              "<li>قيمة المكان من شبكة xT 16×12 على ملعب 120×80.</li>"
              "<li>مش بيتمثّل: تحرك اللاعبين بره الـ freeze frame، جودة اللمسة الأولى، ومهارة اللاعب. الأرقام دي عن القرار والتنفيذ، مش عن الجودة الكلية.</li>"
              "</ul>")
    page_css = ("<meta name='viewport' content='width=device-width,initial-scale=1'><style>"
                "table{table-layout:auto}"
                "table td:nth-child(1){white-space:nowrap}"
                "table td:last-child,table th:last-child{width:210px;white-space:nowrap}"
                ".tag{white-space:nowrap;display:inline-block;margin:0}"
                "@media (max-width:760px){table td:nth-child(1),table td:last-child{white-space:normal}"
                "table td:last-child,table th:last-child{width:auto}"
                ".tag{white-space:normal}} "
                "</style>")
    return (page_css + f"<h1>{html.escape(title)}</h1>"
            "<div class='def'>حكم على كل لاعب من أربعة: بيختار صح وبيعمل صح، بيحاول صح وبيعمل غلط في التنفيذ، "
            "بيختار غلط بشكل متكرر، أو مشاركة قليلة. فصل التنفيذ عن القرار هو الهدف: الأول بيتدرّب، والتاني معناه "
            "إن الدور أو اللاعب يتغيّر.</div>" + "".join(parts) + "<h2>حدود النموذج</h2>" + limits)
