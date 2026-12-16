import pathlib

p = pathlib.Path('scoutlab/charts.py')
s = p.read_text(encoding='utf-8')

old = '''    fig, ax = plt.subplots(figsize=(7.2, 0.36 * len(rows) + 0.9))
    for i, (lab, pc, val, k) in enumerate(rows):
        ax.barh(i, pc, color=NAVY if pc >= 50 else GREY, height=0.62)
        ax.text(pc + 1.5 if pc < 80 else pc - 1.5, i, f"{val:.2f}", va="center",
                ha="left" if pc < 80 else "right", fontsize=8, color="black" if pc < 80 else "white")
    ax.axvline(50, color=RED, ls="--", lw=0.8)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([ar(r[0]) for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel(ar("ترتيب القيمة بين فرق البطولة (100 = الأعلى قيمة، 50 = المتوسط)"))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return _png(fig)'''

new = '''    fig, ax = plt.subplots(figsize=(7.2, 0.46 * len(rows) + 1.5))
    for i, (lab, pc, val, k) in enumerate(rows):
        ax.barh(i, pc, color=NAVY if pc >= 50 else GREY, height=0.58)
        # جوه العمود: المئين (اللي طول العمود بيمثّله). بره العمود: القيمة الخام بوحدتها.
        ax.text(pc - 2.0, i, f"{pc:.0f}", va="center", ha="right", fontsize=8.5,
                color="white", fontweight="bold")
        ax.text(max(pc + 2.0, 4.0), i, f"{val:.2f}", va="center", ha="left",
                fontsize=8.5, color="black")
    ax.axvline(50, color=RED, ls="--", lw=0.8)
    ax.text(50, -0.9, ar("متوسط البطولة"), color=RED, fontsize=7.5, ha="center", va="bottom")
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([ar(r[0]) for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel(ar("المئين داخل البطولة (0-100): طول العمود = مكان الفريق، مش قيمة المؤشر"))
    fig.text(0.01, 0.005,
             ar("الرقم الأبيض جوه العمود = المئين (0-100). الرقم الأسود جنب العمود = القيمة الخام للمؤشر بوحدته. "
                "المقياس الأفقي واحد للكل (مئين)، والقيم الخام مختلفة الوحدات فمقارنتها ببعضها مالهاش معنى."),
             fontsize=7.2, color="#3A4A42", va="bottom", ha="left", wrap=True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return _png(fig)'''

assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('charts patched')

# كابشن الرسمة في التقرير يوضّح المقياس
p = pathlib.Path('scoutlab/report.py')
s = p.read_text(encoding='utf-8')
old = '''    parts.append(img(charts.chart_percentiles(d, sc.stats, pk, labels), "مكان الفريق بين فرق البطولة في المؤشرات الأساسية"))'''
new = '''    parts.append(img(charts.chart_percentiles(d, sc.stats, pk, labels),
                     "مكان الفريق بين فرق البطولة: طول العمود مئين الترتيب (0-100)، والرقم الأبيض جوه العمود هو المئين، "
                     "والأسود جنبه القيمة الخام. المقياس الأفقي واحد للكل، والقيم الخام بوحدات مختلفة."))'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('report caption patched')
