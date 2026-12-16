"""The report section that shows what the learned models say about this match.

Kept separate from report.py so the deterministic report and the model output stay
visibly different things: every number here comes from a fitted model, and the
card at the bottom says how well that model actually did on matches it never saw.
"""
from __future__ import annotations

from ..report import L

TITLES = {
    "shot_xg": "جودة التسديد (xG من موديل متعلم)",
    "pass_completion": "صعوبة التمرير (احتمال إكمال التمريرة)",
    "possession_threat": "خطر الاستحواذ (احتمال تسديدة خلال 10 ثواني)",
    "player_role": "تصنيف الدور من بروفايل الأحداث",
}


def _pct(x, d: int = 1) -> str:
    return f"{100 * x:.{d}f}%"


def _card(metrics: dict) -> str:
    rows = []
    for key, title in TITLES.items():
        m = metrics.get("models", {}).get(key)
        if not m:
            continue
        te = m.get("test_temporal", {})
        oo = m.get("test_ood", {})
        if key == "player_role":
            a = te.get("macro_f1")
            b = oo.get("macro_f1")
            base = (te.get("baseline_majority") or {}).get("macro_f1")
            unit = "macro-F1"
        else:
            a, b = te.get("auc"), oo.get("auc")
            base = 0.5
            unit = "AUC"
        rows.append(
            f"<tr><td>{L(title)}</td>"
            f"<td class='numc'><bdi dir='ltr'>{a:.3f}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{b:.3f}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{base if base is not None else 0:.3f}</bdi></td>"
            f"<td>{L(unit)}</td></tr>")
    if not rows:
        return ""
    return ("<h3>كارت الموديل: أرقامه على مباريات ماشفهاش</h3>"
            "<div class='tblwrap'><table><thead><tr><th>الموديل</th><th>موسم لاحق</th>"
            "<th>بطولات تانية</th><th>الأساس</th><th>المقياس</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></div>"
            "<div class='def'>موسم لاحق = الدوريات نفسها في مواسم 2018-2023. بطولات تانية = "
            "كأس العالم 2022 ويورو 2024 وأمم أفريقيا 2023 وكأس العالم للسيدات 2023. "
            "الأساس = اللي أي موديل لازم يغلبه: نسبة ثابتة، أو الفئة الأكبر في حالة تصنيف الدور. "
            "الـ AUC بيتقاس من 0.5 (تخمين عشوائي) لـ 1.0 (ترتيب مثالي).</div>")


def render(sc) -> str:
    ml = getattr(sc, "ml", None)
    if not ml:
        return ""
    teams = [t for t in (sc.team, ) if t in ml["teams"]]
    opp = next((t for t in ml["teams"] if t != sc.team), None)
    order = teams + ([opp] if opp else [])
    if not order:
        return ""
    rows = []
    for t in order:
        d = ml["teams"][t]
        rows.append(
            f"<tr><td>{L(t)}</td>"
            f"<td class='numc'><bdi dir='ltr'>{d.get('goals', 0)}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{d.get('xg_model', 0.0):.2f}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{d.get('xg_statsbomb', 0.0):.2f}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{_pct(d.get('pass_completion', 0))}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{_pct(d.get('pass_expected_rate', 0))}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{100 * d.get('pass_over_expected', 0):+.1f}</bdi></td>"
            f"<td class='numc'><bdi dir='ltr'>{_pct(d.get('danger_mean', 0.0))}</bdi></td></tr>")

    top_shots = sorted(ml["shots"], key=lambda s: -s["xg_model"])[:5]
    shot_rows = "".join(
        f"<tr><td>{L(s['player'])}</td><td>{L(s['team'])}</td>"
        f"<td class='numc'><bdi dir='ltr'>{s['minute']}'</bdi></td>"
        f"<td class='numc'><bdi dir='ltr'>{s['xg_model']:.3f}</bdi></td>"
        f"<td class='numc'><bdi dir='ltr'>{(s.get('xg_statsbomb') or 0):.3f}</bdi></td>"
        f"<td>{L('هدف' if s['goal'] else 'مش هدف')}</td></tr>" for s in top_shots)

    danger = ml["teams"].get(sc.team, {}).get("danger_by_player", [])[:5]
    danger_rows = "".join(
        f"<tr><td>{L(nm or '—')}</td><td class='numc'><bdi dir='ltr'>{_pct(v)}</bdi></td></tr>"
        for nm, v in danger)

    roles = [p for p in ml["players"] if p["team"] == sc.team]
    role_rows = "".join(
        f"<tr><td>{L(p['player'])}</td><td>{L(p['role_true'])}</td>"
        f"<td>{L(p['role_pred'])}</td>"
        f"<td class='numc'><bdi dir='ltr'>{_pct(p['role_confidence'], 0)}</bdi></td></tr>"
        for p in sorted(roles, key=lambda p: -p["role_confidence"])[:8])

    out = [
        "<h2>9. الموديل المتعلم: قراءة تانية لنفس المباراة</h2>",
        "<div class='def'><b>الفرق عن باقي التقرير:</b> كل الأرقام فوق محسوبة من قواعد وعدّادات "
        "مكتوبة بإيدنا. الأرقام هنا جاية من موديلات اتدربت على أحداث StatsBomb ولقت أرقامها "
        "على مباريات ماشفهاش في التدريب. الـ xG بتاعنا مش statsbomb_xg ومش مدخل للموديل، "
        "وهو ده اللي يخليه رقم يستحق إنك تقوله في مقابلة.</div>",
        "<div class='tblwrap'><table><thead><tr><th>الفريق</th><th>أهداف</th><th>xG الموديل</th>"
        "<th>xG StatsBomb</th><th>إكمال التمرير</th><th>المتوقع من الموديل</th><th>الفرق</th>"
        "<th>متوسط الخطر بعد اللمسة</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>",
        "<div class='def'><b>خطر مضاف</b> = مجموع الفرق بين احتمال التسديدة بعد كل لمسة واحتمالها "
        "قبلها (زي فكرة VAEP بس مبسطة). القيمة بالموجب معناها اللمسة قرّبت الفريق من التسديد.</div>",
        "<h3>أعلى 5 تسديدات بجودة الموديل</h3>",
        "<div class='tblwrap'><table><thead><tr><th>اللاعب</th><th>الفريق</th><th>دقيقة</th>"
        "<th>xG الموديل</th><th>xG StatsBomb</th><th>النتيجة</th></tr></thead><tbody>"
        + shot_rows + "</tbody></table></div>",
        "<h3>أخطر 5 لاعبين: متوسط احتمال التسديدة بعد لمساتهم</h3>",
        "<div class='tblwrap'><table><thead><tr><th>اللاعب</th><th>متوسط الخطر</th></tr></thead>"
        "<tbody>" + danger_rows + "</tbody></table></div>",
        "<h3>الدور من بروفايل الأحداث</h3>",
        "<div class='tblwrap'><table><thead><tr><th>اللاعب</th><th>دوره في التشكيل</th>"
        "<th>توقع الموديل</th><th>ثقة</th></tr></thead><tbody>" + role_rows + "</tbody></table></div>",
    ]
    card = _card(ml.get("metrics") or {})
    if card:
        out.append(card)
    return "".join(out)
