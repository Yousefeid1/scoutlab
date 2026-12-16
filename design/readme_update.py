import pathlib

p = pathlib.Path('/downloads/scoutlab/README.md')
s = p.read_text(encoding='utf-8')

ADD = '''
## القرار مقابل التنفيذ (على البطولات اللي فيها 360)

بعض البطولات في الداتا المفتوحة فيها **360 freeze frames**: مكان كل لاعب في لحظة الحدث. دي اللي بتخلي
جودة القرار مقيسة مش مستنتجة، والكود بيشتغل عليها بس.

| البطولة | 360 | ملاحظة |
|---|---|---|
| كأس العالم 2022 (43/106) | موجود | اللي اتعمل عليها المثال |
| يورو 2020 (55/43) | موجود | استُخدمت في تدريب النموذج |
| كأس أفريقيا 2023 (1267/107) | **مش موجود** | التقرير عليها بيوصف الأحداث بس، ومفيهوش قسم قرار |

الوحدات الجديدة:

| الملف | بيعمل إيه |
|---|---|
| `scoutlab/xt.py` | شبكة xT 16×12 من الداتا نفسها: احتمال إن نفس الفريق يسدّد خلال 5 أحداث في نفس الحيازة |
| `scoutlab/vaep.py` | نموذج إتمام التمريرة (logistic، 5 ميزات من الـ freeze frame) + قيمة الاختيار بنمط VAEP |
| `scoutlab/decision.py` | فصل قرار عن تنفيذ لكل لاعب + حكم من أربعة |
| `scoutlab/winners.py` | إيه اللي بيفرّق اللي كسب عن اللي خسر في نفس البطولة، بحجم أثر d |
| `scoutlab/verdicts.py` | صفحة حكم لكل لاعب في مباراة فيها 360 |

النموذج محفوظ مع بياناته في `precomputed/vaep_wc22.json`: اتدرّب على 20 مباراة (12 من 2022 و8 من يورو 2020)،
والتقييم على نهائي 2022 محجوز: AUC 0.836 وBrier 0.122.

```bash
python -m scoutlab verdicts --match-id 3869685 --home Argentina --away France   # صفحة الحكم لكل لاعب
```

## خطوات تشغيل لمستخدم جديد

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m scoutlab list                                   # البطولات المتاحة
python -m scoutlab report --competition 1267 --season 107 \\
    --team "Congo DR" --before 2024-01-28 --for-team Egypt --out out/   # PDF + HTML
python -m scoutlab verdicts --match-id 3869685 --home Argentina --away France --out out/
python -m scoutlab serve                                  # الموقع: / و /report و /replay
python -m unittest discover -s tests                      # 6 اختبارات
```

مفيش مفاتيح ولا حسابات. الداتا بتتحمّل من GitHub عند الطلب وتتخزن في `data_cache/`. الملفات المحسوبة
مسبقًا في `precomputed/` بتخلي تقرير كأس أفريقيا يفتح من غير أي تحميل.
'''

if '## القرار مقابل التنفيذ' not in s:
    s = s.rstrip() + '\n' + ADD
p.write_text(s, encoding='utf-8')
print('readme updated', len(s))
