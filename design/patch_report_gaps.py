import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')

# 1) import
if 'from . import gaps' not in s:
    s = s.replace('from . import charts, data, plan, weakness',
                  'from . import charts, data, gaps, plan, weakness', 1)

# 2) computed limits banner (real content, always shown)
old_banner = """    if n < 5:
        parts.append(f'<div class="banner"><b>تنبيه حجم العينة:</b> التقرير مبني على {matches_ar(n)} بس. الأنماط دي اتجاهات مش حقائق ثابتة، '
                     'وكل رقم تحته مستوى ثقته. المقارنة بباقي الفرق بتتعمل على متوسط مباريات كل فريق لحد تاريخ القطع '
                     f'({L(sc.meta["cutoff"])}) في نفس البطولة ({sc.meta["n_teams"]} فريق).</div>')"""
new_banner = """    closed = sum(1 for g in gaps.GAPS if "مفيش حل" not in g[4])
    parts.append(
        f'<div class="banner"><b>حدود التقرير، قبل أي رقم:</b>'
        f'<ul style="margin:6px 0 0;padding-inline-start:18px">'
        f'<li>مبني على <bdi>{n}</bdi> {matches_ar(n)} للفريق، ومقارنة بمتوسط {sc.meta["n_teams"]} فريق في البطولة لحد تاريخ القطع '
        f'<bdi>{L(sc.meta["cutoff"])}</bdi>. اتجاهات مش حقائق ثابتة.</li>'
        f'<li>{len(gaps.MEASURED)} أرقام مقيسة من أحداث مسجّلة، و{len(gaps.INFERRED)} حاجات مستنتجة (القايمة كاملة في «المقيس مقابل المستنتج»).</li>'
        f'<li>{len(gaps.GAPS)} ثغرة معروفة: {closed} ليها حل من نفس الداتا وهيتقاس قبل وبعد، '
        f'{len(gaps.GAPS) - closed} مالهاش حل غير ببيانات مش موجودة (تتبع/كاميرات). التفاصيل في قسم «الثغرات وحلولها».</li>'
        f'<li>مفيش بيانات لاعبين بدون كرة، ومفيش مواقع لاعبين لحظة الكرات الثابتة، فالحكم على المراقبة استنتاج.</li>'
        f'</ul></div>')

    parts.append(gaps.split_block())"""
assert old_banner in s
s = s.replace(old_banner, new_banner, 1)

# 3) gaps section before the appendix
anchor = "    # الملحق"
assert anchor in s
s = s.replace(anchor, "    parts.append(gaps.gaps_block())\n\n" + anchor, 1)

p.write_text(s, encoding='utf-8')
print('report patched')
