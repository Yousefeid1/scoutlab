"""One strings table for the whole app UI.

Arabic is the default. English is a translation of the *same keys*, so a key that
is missing in English falls back to Arabic rather than showing nothing. Every
label, status line, limit and error message the page shows comes from here, and
the page fetches the whole table once from /api/strings. Reports (the scouting
documents) are not translated: they stay Arabic.
"""
from __future__ import annotations

LANGS = ("ar", "en")
DEFAULT_LANG = "ar"

STRINGS: dict[str, dict[str, str]] = {
    "ar": {
        "app.title": "pitchvision — حلّل ماتشك",
        "app.tagline": "تحليل فيديو ماتش من صورة البث نفسها، من غير كارت رسومات",

        # --- the three controls, in the order they appear on the page
        "ctrl.demo": "جرّب عرض تجريبي",
        "ctrl.upload": "ارفع فيديو من جهازك",
        "ctrl.share": "شارك الشاشة وحلّل لايف",
        "ctrl.stop": "إيقاف",

        "limits.head": "الحدود الحقيقية",
        "limits.demo": "العرض التجريبي: 40 ثانية من نهائي 2018 (فرنسا–كرواتيا) محلّلة قبل كده. بيتشغّل على طول من غير أي تحليل، عشان تشوف الشكل النهائي بسرعة.",
        "limits.upload": "الرفع: أقصى مدة 8 دقايق، وأقصى حجم 200 ميجا. الوقت المتوقع = مدة الفيديو × 0.6 على لابتوب عادي. الملف الأطول أو الأكبر بيترفض قبل ما التحليل يبدأ، والسبب بيظهر على الصفحة.",
        "limits.share": "مشاركة الشاشة: بتتحلّل 4 إطارات في الثانية، فالتأخير حوالي ثانيتين. لازم تفتح الصفحة على https أو localhost، وتختار التاب اللي شغّال عليه الفيديو.",
        "limits.gpu": "كل الأرقام اللي على الصفحة متقاسة على CPU، مش على كارت رسومات.",

        "stage.empty": "اختار واحد من التلاتة فوق: عرض تجريبي جاهز، أو فيديو من جهازك، أو مشاركة شاشة.",

        "stats.pass": "تمريرات",
        "stats.shot": "تسديدات",
        "stats.possession_change": "تحوّل حيازة",
        "stats.ball_speed": "سرعة الكرة (م/ث)",
        "stats.players": "لاعبين",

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
        "status.share_error": "تعذر بدء المشاركة: {msg}",

        "timing.live": "تأخير {ms} مللي ثانية · {players} لاعب",
        "timing.upload": "{ms} مللي ثانية/إطار · {rt}× الزمن الحقيقي",
        "timing.demo": "تسجيل محلّل قبل كده · {ms} مللي ثانية/إطار وقت التحليل",

        "reject.duration": "المدة {mins} دقيقة أكبر من الحد {limit} دقايق",
        "reject.size": "الحجم {mb} ميجا أكبر من الحد {limit} ميجا",
        "reject.format": "مش عارف أقرا الملف ده كفيديو",
        "reject.empty": "الملف فاضي",

        "lang.switch": "English",
        "lang.switch.title": "بدّل لغة الواجهة",
    },
    "en": {
        "app.title": "pitchvision — analyse your match",
        "app.tagline": "Match video analysis from the broadcast picture itself, no GPU",

        "ctrl.demo": "Play the demo",
        "ctrl.upload": "Upload a video from your device",
        "ctrl.share": "Share screen and analyse live",
        "ctrl.stop": "Stop",

        "limits.head": "The real limits",
        "limits.demo": "Demo: 40 seconds of the 2018 final (France v Croatia), analysed ahead of time. It plays straight away with no analysis, so you can see the finished output quickly.",
        "limits.upload": "Upload: up to 8 minutes and up to 200 MB. Expected time = video length × 0.6 on an ordinary laptop. A longer or bigger file is rejected before analysis starts, and the reason appears on the page.",
        "limits.share": "Screen share: 4 frames per second are analysed, so the overlay trails by about 2 seconds. The page must be opened over https or on localhost, and you pick the tab that is playing the video.",
        "limits.gpu": "Every number on this page was measured on a CPU, not on a graphics card.",

        "stage.empty": "Pick one of the three above: the ready-made demo, a video from your device, or a screen share.",

        "stats.pass": "Passes",
        "stats.shot": "Shots",
        "stats.possession_change": "Possession changes",
        "stats.ball_speed": "Ball speed (m/s)",
        "stats.players": "Players",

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
        "status.share_error": "Could not start sharing: {msg}",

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

# Upload limits, enforced on the server and printed on the page from the same
# numbers so the text and the behaviour cannot drift apart.
MAX_UPLOAD_MB = 200
MAX_UPLOAD_SECONDS = 8 * 60


def table(lang: str | None = None) -> dict[str, str]:
    """Full string table for one language, with Arabic filling any gap."""
    merged = dict(STRINGS[DEFAULT_LANG])
    merged.update(STRINGS.get(lang or DEFAULT_LANG, {}))
    return merged


def t(key: str, lang: str | None = None, **kw) -> str:
    """Look up one key and fill its placeholders."""
    value = table(lang).get(key, key)
    try:
        return value.format(**kw) if kw else value
    except (KeyError, IndexError):
        return value


def payload() -> dict:
    """Everything the page needs in one response."""
    return {
        "default": DEFAULT_LANG,
        "langs": list(LANGS),
        "strings": {lang: table(lang) for lang in LANGS},
        "limits": {"max_upload_mb": MAX_UPLOAD_MB, "max_upload_seconds": MAX_UPLOAD_SECONDS},
    }
