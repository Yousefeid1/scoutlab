# واجهة الفيديو: إزاي أحداث مستخرجة من فيديو تدخل نفس المحرك

نقطة الدخول الوحيدة: `scoutlab.stream.analyse_stream(events, team, opp, min_confidence=0.0)`

```
فيديو ─▶ (وكيل الرؤية الحاسوبية) ─▶ أحداث بصيغة StatsBomb + confidence ─▶ analyse_stream ─▶ نفس النتيجة اللي بتطلع من الداتا المسجّلة
                                                                                │
                                                       metrics.derive / findings / report / replay (من غير أي تعديل)
```

## العقد

كل حدث `dict` بنفس شكل أحداث StatsBomb (انظر `Open Data Events v4.0.0.pdf` في مستودعهم) وفيه كحد أدنى:

| الحقل | ملاحظات |
|---|---|
| `type.name` | `Pass`, `Carry`, `Shot`, `Pressure`, `Duel`, `Interception`, `Foul Committed`, `Dispossessed`, `Miscontrol`, `Dribble`, `Ball Recovery`... |
| `team.name`, `period`, `minute`, `second` | الوقت تراكمي (الشوط التاني يبدأ من 45) |
| `possession`, `possession_team.name`, `play_pattern.name` | رقم الاستحواذ والفريق اللي معاه الكرة |
| `location` | `[x, y]` على ملعب 120×80 بإحداثيات الفريق اللي عمل الحدث (بيهاجم ناحية x=120، y صغير = يسار المهاجم). كل الأنواع اللي فوق ما عدا Starting XI |
| `pass` | `end_location`, `length`, `angle`, `outcome` (غايب = ناجحة)، و`type`/`technique`/`cross` لو معروفين |
| `shot` | `statsbomb_xg` (لو مفيش xG من الفيديو احسبه بموديل خارجي واكتب مصدره)، `outcome`, `type`, `end_location` |
| `carry` | `end_location` |
| `player.name`, `position.name` | اختياري. لو مش معروفين ماتكتبش أسماء مخمّنة: دقايق/أرقام اللاعبين هتفضل فاضية |

وحقلين زيادة بتاعين الفيديو:

- `confidence`: رقم من 0 إلى 1 لكل حدث (الافتراضي 1.0 للداتا المسجّلة يدويًا).
- `source`: `"video"` أو `"statsbomb"`.

## اللي بيحصل

1. `validate_event` بترفض الحدث الناقص (بيتسجّل في `result["stream"]["invalid"]` وما بيدخلش التحليل).
2. أي حدث `confidence < min_confidence` بيتشال ويتحسب في `dropped_low_confidence`.
3. الباقي يدخل `analyse_match` (نفس الكود المستخدم للداتا المسجّلة) ويتضاف `result["stream"]` فيه متوسط الثقة لكل نوع حدث.

## قياس الدقة (مفيش رقم قبل المقارنة)

نفس المباراة موجودة عند StatsBomb بأحداث مسجّلة بإيد بشر. الطريقة الوحيدة لإثبات دقة خط الفيديو:

1. شغّل الفيديو لمباراة فيها أحداث StatsBomb، وطلّع أحداث بنفس الصيغة.
2. طابق كل حدث متوقّع بحدث حقيقي من نفس النوع والفريق في نافذة زمنية (مثلًا ±2 ثانية) ومسافة مكانية (مثلًا 5 ياردة للتمريرات).
3. احسب **precision** و**recall** لكل نوع حدث على حدة، وبعدين قارن المؤشرات النهائية (PPDA، xG، دخول المنطقة...) بين الاتنين.
4. ماتكتبش أي رقم دقة في الواجهة قبل ما تتم المقارنة دي.

ملاحظات للفريق اللي هيبني الرؤية (مش جزء من الكود ده): تقدير homography من خطوط الملعب بدل كاميرا ثابتة، رفض اللقطات غير التكتيكية (إعادات وCloseups) قبل الاستخراج، هوية اللاعب بلون القميص + OCR لرقم الفانلة، تتبع زمني للكرة، وثقة لكل حدث. المحرك جاهز يستقبل `confidence`، لكن مفيش حاجة من دول متنفّذة هنا.

## مجلد مصدر الفيديو لصفحة المباراة

الصفحة `/replay` بتدوّر على `video_data/<key>/` (أو المسار في `SCOUTLAB_VIDEO_DIR`):

```
video_data/<key>/
  manifest.json   {"match_id", "competition", "season", "home", "away", "video": "match.mp4",
                   "events": "events.json", "tracking": "tracking.json",
                   "sync": {"anchors": [{"video_s": 0, "game_s": 0}]}, "synthetic": false}
  events.json     أحداث بصيغة StatsBomb + confidence (العقد اللي فوق). Starting XI/Tactical Shift لو موجودة بتظهر كتشكيل، ولو مش موجودة التشكيل بيتكتب مجهول
  tracking.json   {"frames": [{"t": ثواني الفيديو, "players": [{"id","team":"home|away","x","y","w","h","conf","jersey"}],
                               "ball": {"x","y","conf","pitch": {"x","y"}}}]}
```

- إحداثيات اللاعبين والكرة من 0 إلى 1 على إطار الفيديو. `ball.pitch` بإحداثيات الملعب (ياردة، 120×80) اختياري: من غيره سرعة الكرة بتظهر "غير متاحة".
- `sync.anchors`: نقط ربط (وقت الفيديو ↔ وقت المباراة بالثواني) بتتدرّج بينها خطيًا، علشان الإعادات ووقف اللعب.
- لو `match_id` لمباراة من الداتا المفتوحة وانت مش `synthetic`، الصفحة بتعرض جنب الأرقام نفس الأرقام من أحداث StatsBomb المسجّلة (مقارنة عدّ، مش رقم دقة).
- بدون المجلد ده الصفحة بتعرض "في انتظار مصدر الفيديو" وفحص لكل ملف ناقص.
