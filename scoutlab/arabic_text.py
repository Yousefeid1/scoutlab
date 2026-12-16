"""تشكيل النص العربي (contextual shaping) من غير أي مكتبة خارجية.

المشكلة اللي الموديول ده بيحلها: matplotlib بيرسم الكودبوينتس زي ما هي، فالحروف العربية
لازم تتحوّل لأشكالها المتصلة (Presentation Forms-B) قبل الرسم، وبعدها الترتيب البصري
بيتعمل بالـbidi. لو التشكيل اتحات لأي سبب (مكتبة ناقصة، نسخة مختلفة، أو استثناء مبلوع)
الحروف بتطلع مفككة ومقلوبة — وده بالظبط اللي المستخدم شافه على الموقع.

الجدول تحت مولَّد من Unicode Presentation Forms-B ومتحقَّق منه في tests/test_arabic_text.py
ضد مخرجات arabic_reshaper على كل النصوص اللي بتظهر في التقارير.
"""
from __future__ import annotations

# (المعزول، النهائي، الابتدائي، الأوسط) — None معناه إن الحرف مش بياخد الشكل ده
FORMS: dict[str, tuple[str, str | None, str | None, str | None]] = {
    'ء': ('ﺀ', None, None, None),
    'آ': ('ﺁ', 'ﺂ', None, None),
    'أ': ('ﺃ', 'ﺄ', None, None),
    'ؤ': ('ﺅ', 'ﺆ', None, None),
    'إ': ('ﺇ', 'ﺈ', None, None),
    'ئ': ('ﺉ', 'ﺊ', 'ﺋ', 'ﺌ'),
    'ا': ('ﺍ', 'ﺎ', None, None),
    'ب': ('ﺏ', 'ﺐ', 'ﺑ', 'ﺒ'),
    'ة': ('ﺓ', 'ﺔ', None, None),
    'ت': ('ﺕ', 'ﺖ', 'ﺗ', 'ﺘ'),
    'ث': ('ﺙ', 'ﺚ', 'ﺛ', 'ﺜ'),
    'ج': ('ﺝ', 'ﺞ', 'ﺟ', 'ﺠ'),
    'ح': ('ﺡ', 'ﺢ', 'ﺣ', 'ﺤ'),
    'خ': ('ﺥ', 'ﺦ', 'ﺧ', 'ﺨ'),
    'د': ('ﺩ', 'ﺪ', None, None),
    'ذ': ('ﺫ', 'ﺬ', None, None),
    'ر': ('ﺭ', 'ﺮ', None, None),
    'ز': ('ﺯ', 'ﺰ', None, None),
    'س': ('ﺱ', 'ﺲ', 'ﺳ', 'ﺴ'),
    'ش': ('ﺵ', 'ﺶ', 'ﺷ', 'ﺸ'),
    'ص': ('ﺹ', 'ﺺ', 'ﺻ', 'ﺼ'),
    'ض': ('ﺽ', 'ﺾ', 'ﺿ', 'ﻀ'),
    'ط': ('ﻁ', 'ﻂ', 'ﻃ', 'ﻄ'),
    'ظ': ('ﻅ', 'ﻆ', 'ﻇ', 'ﻈ'),
    'ع': ('ﻉ', 'ﻊ', 'ﻋ', 'ﻌ'),
    'غ': ('ﻍ', 'ﻎ', 'ﻏ', 'ﻐ'),
    'ف': ('ﻑ', 'ﻒ', 'ﻓ', 'ﻔ'),
    'ق': ('ﻕ', 'ﻖ', 'ﻗ', 'ﻘ'),
    'ك': ('ﻙ', 'ﻚ', 'ﻛ', 'ﻜ'),
    'ل': ('ﻝ', 'ﻞ', 'ﻟ', 'ﻠ'),
    'م': ('ﻡ', 'ﻢ', 'ﻣ', 'ﻤ'),
    'ن': ('ﻥ', 'ﻦ', 'ﻧ', 'ﻨ'),
    'ه': ('ﻩ', 'ﻪ', 'ﻫ', 'ﻬ'),
    'و': ('ﻭ', 'ﻮ', None, None),
    'ى': ('ﻯ', 'ﻰ', None, None),
    'ي': ('ﻱ', 'ﻲ', 'ﻳ', 'ﻴ'),
    # التطويل: حرف بيوصل من الجهتين وبيترسم زي ما هو (بيستخدم في «الـ»)
    '\u0640': ('\u0640', '\u0640', '\u0640', '\u0640'),
}

# حروف فارسية/أردية بتظهر في بعض الأسماء
FORMS.update({
    'پ': ('ﭖ', 'ﭗ', 'ﭘ', 'ﭙ'),
    'چ': ('ﭺ', 'ﭻ', 'ﭼ', 'ﭽ'),
    'ژ': ('ﮊ', 'ﮋ', None, None),
    'گ': ('ﮒ', 'ﮓ', 'ﮔ', 'ﮕ'),
    'ک': ('ﮎ', 'ﮏ', 'ﮐ', 'ﮑ'),
    'ی': ('ﯼ', 'ﯽ', 'ﯾ', 'ﯿ'),
})

# علامات إعراب وتشكيل: بتتشال قبل التشكيل ومابتكسرش وصل الحروف
TRANSPARENT = set(chr(c) for c in range(0x064B, 0x0660)) | {chr(0x0670)} | set(
    chr(c) for c in range(0x06D6, 0x06ED)) | {'\u200c', '\u200d'}


def _joins_forward(ch: str) -> bool:
    """هل الحرف بيوصل بالحرف اللي بعده؟"""
    f = FORMS.get(ch)
    return bool(f and f[2])


def _joins_backward(ch: str) -> bool:
    """هل الحرف بيوصل بالحرف اللي قبله؟"""
    f = FORMS.get(ch)
    return bool(f and f[1])


# لام + ألف بتتكتب في العربية شكل واحد مدموج (لا / لأ / لإ / لآ) مش حرفين.
# من غير الدمج ده «خلال» و«للأمام» بيطلعوا لام وبعدها ألف منفصلين، وده غلط مطبعي
# أي قارئ عربي بياخد باله منه. (المعزول، النهائي)
LAM_ALEF = {
    'ا': ('\ufefb', '\ufefc'),
    'أ': ('\ufef7', '\ufef8'),
    'إ': ('\ufef9', '\ufefa'),
    'آ': ('\ufef5', '\ufef6'),
}


def shape(text: str) -> str:
    """يحوّل الحروف العربية لأشكالها المتصلة. النص غير العربي بيفضل زي ما هو."""
    _STATS["shape"] += 1
    src = [c for c in str(text) if c not in TRANSPARENT]
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        forms = FORMS.get(ch)
        if forms is None:
            out.append(ch)
            i += 1
            continue
        prev_ch = src[i - 1] if i else ''
        next_ch = src[i + 1] if i + 1 < n else ''
        joined_before = _joins_forward(prev_ch) and _joins_backward(ch)
        joined_after = _joins_forward(ch) and _joins_backward(next_ch)
        # لام + ألف: شكل مدموج واحد، واللام بتوصل باللي قبلها فبتاخد الشكل النهائي
        if ch == 'ل' and next_ch in LAM_ALEF:
            iso_lig, fin_lig = LAM_ALEF[next_ch]
            out.append(fin_lig if joined_before else iso_lig)
            i += 2
            continue
        iso, fin, ini, med = forms
        if joined_before and joined_after and med:
            out.append(med)
        elif joined_before and fin:
            out.append(fin)
        elif joined_after and ini:
            out.append(ini)
        else:
            out.append(iso)
        i += 1
    return ''.join(out)


# ---- الترتيب البصري (bidi) -------------------------------------------------
# الكود انتقل لـvisual_order.py، والرسم بينادي عليه من هناك مباشرة. السبب: النسخة
# اللي كانت هنا (python-bidi) كانت بترجّع النص زي ما هو على صندوق Render، والعربي
# طلع مقلوب في كل الرسومات. الموديول ده بيفضل واجهة متوافقة للاختبارات والكود القديم.

from . import visual_order  # noqa: E402

MIRROR = visual_order.MIRROR
_STATS = {"shape": 0, "visual": 0}


def stats() -> dict:
    """عدّادات: هل الترتيب اتنده فعلًا ولا لأ. بتتعرض في /health/charts."""
    return {"shape_calls": _STATS["shape"], "visual_calls": _STATS["visual"],
            "reorder_calls": visual_order.STATS["reorder"],
            "to_visual_calls": visual_order.STATS["to_visual"]}


def visual(text: str) -> str:
    """الشكل اللي يترسم: تشكيل، وبعده ترتيب بصري. كله جوّه الكود، مفيش مكتبات."""
    _STATS["visual"] += 1
    return visual_order.to_visual(shape(str(text)))


def _cls(ch: str, prev: str = '', nxt: str = '') -> str:
    return visual_order.classify(ch, prev, nxt)


def _levels(s: str):
    return visual_order.levels(s)


def _simple_visual(s: str) -> str:
    return visual_order.reorder(s)


def selfcheck() -> tuple[bool, str]:
    """يتأكد إن التشكيل شغال فعلًا (الحروف بقت في نطاق Presentation Forms-B)."""
    sample = "الضغط العالي"
    shaped = shape(sample)
    has_forms = any(0xFE70 <= ord(c) <= 0xFEFF for c in shaped)
    if not has_forms:
        return False, f"التشكيل رجّع حروف خام: {shaped!r}"
    if len(shaped) != len(sample):
        return False, f"عدد الحروف اتغيّر: {len(sample)} → {len(shaped)}"
    return True, f"ok: {shaped}"
