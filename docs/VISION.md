# وحدة الرؤية (Video analysis module)

الصفحة: `/vision` جوه تطبيق ScoutLab نفسه. مفيش تطبيق تاني ومفيش اسم تاني.

## اللي بيشتغل فعلاً

| الحاجة | الحالة | الدليل |
|---|---|---|
| صفحة `/vision` بتلات أزرار | شغالة | `scoutlab/vision/web.py`، لقطة في الرسالة |
| جدول نصوص واحد عربي/إنجليزي + سويتش | شغال، الاختيار بيتحفظ في المتصفح | `scoutlab/vision/i18n.py`، `/api/vision/strings` |
| أرقام العرض التجريبي (7 تمريرات، 0 تسديدات، 2 تحوّل حيازة، سرعة الكرة 4.5 م/ث، إحداثيات ملعب في 150 من 168 إطار) | معروضة على الصفحة | `scoutlab/vision/assets/demo_summary.json` |
| لقطة معلَّمة من التحليل (صندوق + رقم + كرة + خريطة ملعب) | معروضة كصورة توضيحية | `scoutlab/vision/assets/overlay_still.jpg` |
| رفع فيديو + مشاركة شاشة | مبنيين، ومقفولين على السيرفر المجاني بسبب صريح مكتوب على الصفحة | `scoutlab/vision/live.py` |

## ليه الرفع والمشاركة مقفولين على الاستضافة

الوحدة محتاجة `opencv` و `torch` (عن طريق `ultralytics`)، وده أكبر من 512 ميجا رام
اللي سيرفر Render المجاني بيديها. الزرار مش مخفي: بيتقرأ حالته من
`/api/vision/status`، وبيتعطّل، والسبب مكتوب تحته، والأمر اللي يشغّله على جهازك
مكتوب على الصفحة.

## التشغيل الكامل على جهازك

```bash
pip install -r requirements.txt -r requirements-vision.txt
pip install -e ../football-vision        # محرك الرؤية (حزمة pitchvision)
python -m flask --app scoutlab.web:app run --port 8000   # أو gunicorn -w 1 -t 300 scoutlab.web:app
```

بعد كده افتح `/vision`:

- **العرض التجريبي**: حط المقطع المحلَّل في `video_data/<اسم>/` بالشكل اللي
  `scoutlab/video_source.py` بيقراه (`manifest.json`, `match.mp4`, `events.json`,
  `tracking.json`) وبيتشغّل. المقطع اللي استخدمته (نهائي 2018) **مش في الريبو العام**
  لأن حقوق البث مش بتسمح بإعادة نشره، وده السبب المكتوب على الصفحة.
- **الرفع**: أقصى 5 دقايق و200 ميجا، بتحليل إطار واحد في الثانية (اللاعبين والفريقين والكرة والاستحواذ التقديري؛ التمريرات والتسديدات مش بتطلع في الوضع ده)، والرفض بيقول السبب (`reject.duration` /
  `reject.size` / `reject.format`).
- **مشاركة الشاشة**: 4 إطارات في الثانية عن طريق `POST /api/vision/frame`، وكل
  إطار بيرجع معلَّم مع أرقامه.

## التطبيق المستقل (FastAPI)

مشروع `football-vision` فيه تطبيق FastAPI مستقل (`pitchvision/live_server.py`)
بنفس التلات أزرار. سايبه زي ما هو: السيرفر المجاني بتاع Render مش بيقدر يشغّل
المحرك، لكن سيرفر CPU أكبر بيقدر، والطريق مفتوح من غير إعادة بناء.

## الصدق في الأرقام

`docs/ACCURACY.md` فيه الأرقام المقاسة، بما فيها السيئة. الرقم اللي على الصفحة
(7 تمريرات في 40 ثانية) هو عدد الأحداث اللي المحرك طلّعها على المقطع، **مش** دقة:
على الشوط الكامل دقة التمريرات كانت 0.05 والاسترجاع 0.00 مقابل أحداث StatsBomb.

## الملفات اللي الوحدة بتمسّها

```
scoutlab/vision/__init__.py      تسجيل الـ blueprint
scoutlab/vision/web.py           /vision و/api/vision/*
scoutlab/vision/i18n.py          جدول النصوص (ar/en) والحدود
scoutlab/vision/live.py          التشغيل الثقيل (اختياري)
scoutlab/vision/assets/          اللقطة + أرقام العرض التجريبي
scoutlab/web/templates/vision.html
scoutlab/web/__init__.py         سطر تسجيل واحد
scoutlab/web/templates/base.html رابط واحد في القائمة
requirements-vision.txt          الحزم الاختيارية
```

مش بتمسّ أي حاجة في `metrics.py`, `analysis.py`, `report.py`, `ml/`, `nlp/`,
`tests/`, `.github/`.
