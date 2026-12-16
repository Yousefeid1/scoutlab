"""جدول النصوص الوحيد لواجهة وحدة الرؤية. العربي هو الافتراضي والإنجليزي ترجمة لنفس المفاتيح.

كل نص بتشوفه الصفحة (الأزرار، الحدود، رسائل الحالة، أسباب التعطيل) بييجي من هنا،
والصفحة بتجيب الجدول كله مرة واحدة من /api/vision/strings. تقارير السكاوتنج نفسها
مش بتترجم: هي عربي زي ما هي.
"""
from __future__ import annotations

LANGS = ("ar", "en")
DEFAULT_LANG = "ar"

# الحدود الفعلية — الصفحة والسيرفر بيقروا نفس الأرقام دي، فالكلام والسلوك ما يقدروش يختلفوا
MAX_UPLOAD_MB = 200
MAX_UPLOAD_SECONDS = 5 * 60   # بالقياس: 2.3 ثانية معالجة لكل ثانية فيديو على السيرفر المجاني بإطار واحد في الثانية
LOCAL_COMMAND = "pip install -r requirements-vision.txt && python -m pitchvision.live_server"

STRINGS: dict[str, dict[str, str]] = {
    "ar": {
        "nav.vision": "الفيديو",
        "vision.title": "تحليل الفيديو",
        "vision.lead": "قراءة المباراة من صورة البث نفسها: اللاعبين والكرة وأرقامهم على الفيديو، مش ملعب مرسوم.",
        "vision.tagline": "الوحدة دي جوه ScoutLab، مش تطبيق تاني.",

        "ctrl.demo": "جرّب العرض التجريبي",
        "ctrl.upload": "ارفع فيديو من جهازك",
        "ctrl.share": "شارك الشاشة وحلّل لايف",
        "ctrl.stop": "إيقاف",

        "limits.head": "الحدود الحقيقية",
        "limits.head_upload": "الرفع",
        "limits.head_share": "مشاركة الشاشة",        "limits.demo": "العرض التجريبي: أول 16 ثانية من مباراة نيوزيلندا ضد كندا (كأس العالم للسيدات تحت 17 سنة 2018)، المقطع مرخّص CC BY-SA 4.0 ومصدره مذكور في assets/ATTRIBUTION.md، ومحلَّل بمحرك الرؤية نفسه. اللي بيتشاف: صندوق على كل لاعب والكرة وتقسيم الفريقين. اللي مش موجود: إحداثيات الملعب على التصوير ده، وبالتالي مفيش سرعة كرة ولا تمريرات ولا تسديدات — والرقم اللي على الصفحة بيقول كده.",
        "limits.upload": "الرفع: أقصى مدة 5 دقايق، وأقصى حجم 200 ميجا، ومقطع واحد في المرة. التحليل بيمشي على إطار واحد في الثانية، والسيرفر المجاني بيعمل حوالي 2.5 ثانية معالجة لكل ثانية فيديو، يعني 5 دقايق فيديو بتاخد حوالي 12 دقيقة. نفس الأمر على جهازك أسرع بحوالي 6 مرات. الملف الأطول أو الأكبر بيترفض قبل ما التحليل يبدأ، والسبب بيظهر على الصفحة.",
        "limits.share": "مشاركة الشاشة: على السيرفر المجاني الإطار الواحد بياخد حوالي 1.7 ثانية، يعني إطار كل ثانيتين تقريبًا، والتأخير بين ثانيتين و3.5 ثانية — الرقم ده مقاس مش تقدير. المحرك نفسه مضبوط على 4 إطارات في الثانية، بس الجهاز المجاني مش بيلحقها. سيب تاب الصفحة ظاهر جنب الماتش: لو خبيته المتصفح بيبطّأ الإرسال جدًا. لازم تفتح الصفحة على https أو localhost وتختار التاب اللي شغّال عليه الفيديو.",
        "limits.host": "ده سيرفر مجاني بـ512 ميجا رام وبجزء من معالج واحد. المحرك بيشتغل عليه بـONNX مش بـtorch عشان يدخل في المساحة: الذروة المقاسة محليًا 355 ميجا مع التطبيق شغال، وعلى السيرفر المهمة خلصت من غير أي خطأ. عشان كده أداة مقاطع قصيرة، مش ماتش كامل 90 دقيقة، ومقطع واحد في المرة.",
        "limits.gpu": "كل الأرقام متقاسة على CPU، مش على كارت رسومات.",
        "limits.cold": "السيرفر المجاني بينام لما ميبقاش فيه زوار. أول رفع بعد فترة سكون بياخد حوالي دقيقة زيادة قبل ما التحليل يبدأ، وبعد كده التحليل بنفس السرعة المكتوبة فوق.",
        "limits.retention": "الفيديو اللي بترفعه مش بيتحفظ: بيتحلل، وبيتمسح هو والملف المعلَّم بعد 30 دقيقة، وأي رفع جديد بيمسح اللي قبله. مفيش صفحة بتعرض فيديوهات حد تاني.",

        "stage.empty": "اختار واحد من التلاتة فوق. أول حاجة تشتغل على جهازك هي العرض التجريبي لو حطيت المقطع في مجلد video_data.",
        "stage.still": "لقطة من التحليل على نفس المقطع: صندوق على كل لاعب، الكرة معلّمة، والفريقين متقسمين بالألوان.",

        "stats.pass": "تمريرات",
        "stats.shot": "تسديدات",
        "stats.possession_change": "تحوّل حيازة",
        "stats.ball_speed": "سرعة الكرة (م/ث)",
        "stats.players": "لاعبين",
        "stats.what": "اللي المقطع ده بيقيسه",
        "stats.frames": "إطارات اتحللت",
        "stats.players_per_frame": "لاعبين في الإطار (الوسيط)",
        "stats.teams": "فرق متفرّقة",
        "stats.ball_frames": "إطارات فيها كرة",
        "stats.ms_frame": "مللي ثانية/إطار",
        "stats.possession": "الاستحواذ (تقدير من مساحة الصورة): {a} {pa}% · {b} {pb}% — و{u} إطار أقرب لاعب فيه للكرة كان من غير فريق محدد. الرقم ده مش استحواذ StatsBomb، وبيتأثر بعدد اللاعبين اللي بيتصنّفوا لكل فريق.",
        "stats.possession_unavailable": "الاستحواذ: غير متاح — تصنيف الفريقين غير متوازن. الفريق الأول {a} لاعب/إطار، والتاني {b}، و{u} لاعب/إطار مالهمش لون قميص يتقرأ. النسبة مش بتنشر لأنها هتبقى صورة لتصنيف الفريقين مش للاستحواذ.",
        "stats.image_space_note": "اللي فوق كله مقاس من الصورة نفسها: مفيش إحداثيات ملعب، فمفيش تمريرات ولا تسديدات ولا مسافات بالمتر.",
        "limits.fps": "إيه معنى إطار واحد في الثانية: اللاعبين والفريقين والكرة ونسبة الاستحواذ التقديرية بتتحسب كويس، لكن التمريرات والتسديدات محتاجة عينات أكتر بكتير فمش بتطلع في الوضع ده. الاختيار مقصود: 5 دقايق فيديو تتحلل بدل دقيقتين.",
        "limits.replay": "الإطارات اللي بتبقى إعادة أو تحويل لسلو موشن مش بتتحلّل، فالمقطع اللي فيه إعادات بيبقى فيه فجوات في النتايج.",
        "stats.events_unavailable": "التمريرات والتسديدات وسرعة الكرة مش محسوبة على المقطع ده: إحداثيات الملعب مش متاحة فيه ({n} من {m} إطار). الرقم مش صفر، هو غير متاح.",

        "calib.ok": "إحداثيات الملعب: متاحة — السرعة والمسافات محسوبة على الملعب الحقيقي.",
        "calib.no": "إحداثيات الملعب: مش متاحة في اللقطة دي — مفيش سرعة ولا مسافات موثوقة.",
        "calib.demo": "إحداثيات الملعب: كانت متاحة في {n} إطار من {m} إطار في التسجيل ده.",

        "events.title": "الأحداث",
        "events.empty": "لسه مفيش أحداث.",
        "ev.pass": "تمريرة",
        "ev.shot": "تسديدة",
        "ev.possession_change": "تحوّل حيازة",
        "ev.dribble": "مراوغة",
        "ev.carry": "تقدّم بالكرة",
        "ev.meta": "ثانية {t} · ثقة {conf}%",

        "status.idle": "جاهز",
        "status.demo": "بيتشغّل العرض التجريبي",
        "status.connecting": "بيتوصل...",
        "status.live": "متصل — بتحلّل",
        "status.stopped": "متوقف",
        "status.uploading": "بيرفع الملف...",
        "status.analysing": "بحلّل... {elapsed} ثانية",
        "status.done": "خلص التحليل",
        "status.rejected": "الملف مش مقبول: {reason}",
        "status.error": "خطأ: {msg}",
        "status.lost": "التحليل اتقطع: السيرفر نام أو أعاد التشغيل فالمهمة اللي كانت شغالة اختفت. ارفع المقطع تاني والسيرفر صاحي.",
        "busy.job": "السيرفر بيحلّل مقطع دلوقتي. استنى لحد ما يخلص (الصفحة بتقولك لما يخلص) وبعد كده ارفع التاني: الجهاز المجاني ميقدرش يشغّل اتنين في نفس الوقت.",
        "busy.share": "في مشاركة شاشة شغالة دلوقتي. وقّفها الأول وبعد كده ارفع المقطع.",
        "busy.share2": "في مشاركة شاشة شغالة في تاب تاني. اقفلها الأول وبعد كده ابدأ مشاركة جديدة.",        "status.share_error": "تعذر بدء المشاركة: {msg}",
        "status.share_unsupported": "مشاركة الشاشة محتاجة متصفح بيسجّل الشاشة (Chrome أو Edge على الكمبيوتر) وصفحة على https أو localhost. المتصفح اللي انت فاتح عليه مش بيدعمها، عشان كده مفيش حاجة بتحصل.",

        "why.demo_licence": "الفيديو مش في الريبو العام: حقوق البث مش بتسمح بإعادة نشره. حط الملف في video_data/<الاسم>/ وشغّل الأمر المحلي.",
        "why.local": "محتاج opencv و torch — مش متاحين على السيرفر المجاني. بيشتغلوا على جهازك بالأمر اللي تحت.",
        "why.no_key": "مفيش مجلد video_data جاهز على السيرفر ده.",
        "cmd.local": "الأمر المحلي",

        "timing.live": "تأخير {ms} مللي ثانية · {players} لاعب",
        "timing.upload": "{ms} مللي ثانية/إطار · {rt}× الزمن الحقيقي",
        "timing.demo": "تسجيل محلَّل قبل كده · {ms} مللي ثانية/إطار وقت التحليل",

        "reject.duration": "المدة {mins} دقيقة أكبر من الحد {limit} دقايق",
        "reject.size": "الحجم {mb} ميجا أكبر من الحد {limit} ميجا",
        "reject.format": "مش عارف أقرا الملف ده كفيديو",
        "reject.empty": "الملف فاضي",

        "lang.switch": "English",
        "lang.switch.title": "بدّل لغة الواجهة",
    },
    "en": {
        "nav.vision": "Video",
        "vision.title": "Video analysis",
        "vision.lead": "Reading the match from the broadcast picture itself: players, ball and numbers drawn on the footage, not a drawn pitch.",
        "vision.tagline": "This module lives inside ScoutLab, not as a second app.",

        "ctrl.demo": "Play the demo",
        "ctrl.upload": "Upload a video from your device",
        "ctrl.share": "Share screen and analyse live",
        "ctrl.stop": "Stop",

        "limits.head": "The real limits",
        "limits.head_upload": "Upload",
        "limits.head_share": "Screen share",        "limits.demo": "Demo: the first 16 seconds of New Zealand v Canada (2018 U-17 Women's World Cup), licensed CC BY-SA 4.0 with its source in assets/ATTRIBUTION.md, analysed by the engine itself. What you see: a box on every player, the ball, and the two teams split by colour. What is missing: pitch coordinates on this footage, so no ball speed, no passes, no shots, and the number on the page says so.",
        "limits.upload": "Upload: up to 5 minutes, up to 200 MB, one clip at a time. Analysis samples one frame per second, and the free server does about 2.5 seconds of work per second of video, so 5 minutes of footage takes about 12 minutes. The same command on your own machine is about 6 times faster. A longer or bigger file is rejected before analysis starts, and the reason appears on the page.",
        "limits.share": "Screen share: on the free server one frame takes about 1.7 seconds, so roughly one frame every two seconds, and the overlay trails by two to three and a half seconds. That number is measured, not estimated. The engine is set to four frames per second, but the free box cannot keep up. Keep the page tab visible beside the match: if you hide it the browser slows the sending right down. The page must be opened over https or on localhost, and you pick the tab playing the video.",
        "limits.host": "This is a free server with 512 MB of RAM and a fraction of one CPU. The engine runs on ONNX rather than torch so it fits: measured peak 355 MB locally with the app running, and on the server the job finished with no error. That makes it a short-clip tool, not a 90-minute match, and one clip at a time.",
        "limits.gpu": "Every number was measured on a CPU, not on a graphics card.",
        "limits.cold": "The free server sleeps when nobody visits. The first upload after a quiet spell takes about a minute longer before analysis starts; after that it runs at the speed stated above.",
        "limits.retention": "The video you upload is not kept: it is analysed, then it and the annotated output are deleted after 30 minutes, and any new upload clears the previous one. There is no page that lists anyone else's videos.",

        "stage.empty": "Pick one of the three above. The first thing that works on your machine is the demo, once the clip is in the video_data folder.",
        "stage.still": "A frame from the analysis of that clip: a box on every player, the ball marked, and the two teams split by colour.",

        "stats.pass": "Passes",
        "stats.shot": "Shots",
        "stats.possession_change": "Possession changes",
        "stats.ball_speed": "Ball speed (m/s)",
        "stats.players": "Players",
        "stats.what": "What this clip measures",
        "stats.frames": "Frames analysed",
        "stats.players_per_frame": "Players per frame (median)",
        "stats.teams": "Teams separated",
        "stats.ball_frames": "Frames with the ball",
        "stats.ms_frame": "Milliseconds per frame",
        "stats.possession": "Possession (image-space estimate): {a} {pa}% · {b} {pb}% — and {u} frames where the player nearest the ball had no team. This is not StatsBomb possession, and it is affected by how many players of each team get a label.",
        "stats.possession_unavailable": "Possession: unavailable - the two teams are not labelled evenly. Team one has {a} players per frame, team two {b}, and {u} players per frame had no readable shirt colour. The share is withheld because it would describe the team classifier, not possession.",
        "stats.image_space_note": "Everything above is measured in image space: no pitch coordinates, so no passes, shots or distances in metres.",
        "limits.fps": "What one frame per second means: players, the two teams, the ball and the estimated possession are computed properly, but passes and shots need far denser sampling and are not produced in this mode. That is a deliberate choice: five minutes of footage analysed instead of two.",
        "limits.replay": "Frames that are a replay or a cut to slow motion are dropped, so a clip with replays in it has gaps in the results.",
        "stats.events_unavailable": "Passes, shots and ball speed are not computed on this clip: pitch coordinates are unavailable in it ({n} of {m} frames). The number is not zero, it is unavailable.",

        "calib.ok": "Pitch coordinates: available — speed and distances are computed on the real pitch.",
        "calib.no": "Pitch coordinates: not available in this shot — no trustworthy speed or distances.",
        "calib.demo": "Pitch coordinates: available in {n} of {m} frames in this recording.",

        "events.title": "Events",
        "events.empty": "No events yet.",
        "ev.pass": "Pass",
        "ev.shot": "Shot",
        "ev.possession_change": "Possession change",
        "ev.dribble": "Dribble",
        "ev.carry": "Carry",
        "ev.meta": "second {t} · confidence {conf}%",

        "status.idle": "Ready",
        "status.demo": "Playing the demo",
        "status.connecting": "Connecting...",
        "status.live": "Connected — analysing",
        "status.stopped": "Stopped",
        "status.uploading": "Uploading...",
        "status.analysing": "Analysing... {elapsed} s",
        "status.done": "Analysis finished",
        "status.rejected": "File not accepted: {reason}",
        "status.error": "Error: {msg}",
        "status.lost": "The analysis was cut off: the server slept or restarted, so the running job is gone. Upload the clip again while the server is awake.",
        "busy.job": "The server is analysing a clip right now. Wait until it finishes (the page tells you when), then upload the next one: the free box cannot run two at once.",
        "busy.share": "A screen share is running right now. Stop it first, then upload the clip.",
        "busy.share2": "A screen share is already running in another tab. Close that one before starting a new share.",        "status.share_error": "Could not start sharing: {msg}",
        "status.share_unsupported": "Screen share needs a browser that captures the screen (Chrome or Edge on a desktop) on a page served over https or localhost. The browser you are using does not support it, so nothing happens.",

        "why.demo_licence": "The video is not in the public repo: broadcast rights do not allow redistribution. Put the file in video_data/<name>/ and run the local command.",
        "why.local": "Needs opencv and torch, which the free server does not have. They run on your machine with the command below.",
        "why.no_key": "No ready video_data folder on this server.",
        "cmd.local": "Local command",

        "timing.live": "latency {ms} ms · {players} players",
        "timing.upload": "{ms} ms/frame · {rt}× real time",
        "timing.demo": "pre-analysed recording · {ms} ms/frame at analysis time",

        "reject.duration": "length {mins} min is over the {limit} min limit",
        "reject.size": "size {mb} MB is over the {limit} MB limit",
        "reject.format": "this file cannot be read as video",
        "reject.empty": "the file is empty",

        "lang.switch": "العربية",
        "lang.switch.title": "Switch the interface language",
    },
}


def table(lang: str | None = None) -> dict[str, str]:
    merged = dict(STRINGS[DEFAULT_LANG])
    merged.update(STRINGS.get(lang or DEFAULT_LANG, {}))
    return merged


def t(key: str, lang: str | None = None, **kw) -> str:
    value = table(lang).get(key, key)
    try:
        return value.format(**kw) if kw else value
    except (KeyError, IndexError):
        return value


def payload() -> dict:
    return {
        "default": DEFAULT_LANG,
        "langs": list(LANGS),
        "strings": {lang: table(lang) for lang in LANGS},
        "limits": {"max_upload_mb": MAX_UPLOAD_MB, "max_upload_seconds": MAX_UPLOAD_SECONDS},
        "local_command": LOCAL_COMMAND,
    }
