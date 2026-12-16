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


# ---- الترتيب البصري (bidi) بدون أي مكتبة خارجية -------------------------
# السبب: python-bidi سلوكها بيختلف من صندوق لصندوق (على Render رجّعت النص
# المنسّق زي ما هو، فالعربي طلع مقلوب في كل الرسومات). بنعملها هنا بالقواعد
# الأساسية من UAX#9، وبنفحص المخرجات على كل نصوص التقارير في الاختبارات.

MIRROR = {'(': ')', ')': '(', '[': ']', ']': '[', '{': '}', '}': '{',
          '<': '>', '>': '<', '«': '»', '»': '«'}

_AR_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
              (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
_AR_DIGITS = ((0x0660, 0x0669), (0x06F0, 0x06F9))


_NUM_JOIN = set('%+\u2212-.,:/\u066b\u066c')


def _cls(ch: str, prev: str = '', nxt: str = '') -> str:
    """تصنيف الحرف: عربي / لاتيني / رقم / محايد."""
    o = ord(ch)
    for a, b in _AR_RANGES:
        if a <= o <= b:
            return 'R'
    for a, b in _AR_DIGITS:
        if a <= o <= b:
            return 'AN'
    if ch.isdigit():
        return 'EN'
    # فاصل جوّه رقم (12.5% أو 0-100) بيفضل مع الرقم بدل ما يتعامل كمحايد
    if ch in _NUM_JOIN and (prev.isdigit() or nxt.isdigit()):
        return 'EN'
    if ('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or o > 0x2000 and ch.isalpha():
        return 'L'
    return 'N'


def _levels(s: str) -> tuple[list[int], int]:
    """مستويات التوجيه لكل حرف حسب UAX#9 (نسخة مبسطة تغطي نصوص التقارير)."""
    cls = [_cls(c, s[i - 1] if i else '', s[i + 1] if i + 1 < len(s) else '')
           for i, c in enumerate(s)]
    strong = [c for c in cls if c in ('R', 'L')]
    base = 1 if (strong and strong[0] == 'R') else 0
    lv = [0] * len(s)
    for i, c in enumerate(cls):
        if c == 'R':
            lv[i] = 1
        elif c in ('L', 'EN', 'AN'):
            lv[i] = 2 if base == 1 else 0
        else:
            lv[i] = -1          # محايد: بيتحدد بعد كده
    # N1/N2: المحايد بياخد اتجاه الجيران لو الاتنين بنفس الاتجاه، وإلا اتجاه الفقرة
    i = 0
    n = len(s)
    while i < n:
        if lv[i] != -1:
            i += 1
            continue
        j = i
        while j < n and lv[j] == -1:
            j += 1
        before = lv[i - 1] if i > 0 else base
        after = lv[j] if j < n else base
        val = before if before == after else base
        for k in range(i, j):
            lv[k] = val
        i = j
    return lv, base


def _simple_visual(s: str) -> str:
    """يرتّب النص للرسم: عكس المقاطع من اليمين للشمال، مع عكس الأقواس."""
    if not s:
        return s
    lv, base = _levels(s)
    order = list(range(len(s)))
    highest = max(lv) if lv else 0
    lowest_odd = min((v for v in lv if v % 2 == 1), default=highest + 1)
    for level in range(highest, lowest_odd - 1, -1):
        i = 0
        n = len(order)
        while i < n:
            if lv[order[i]] >= level:
                j = i
                while j < n and lv[order[j]] >= level:
                    j += 1
                order[i:j] = order[i:j][::-1]
                i = j
            else:
                i += 1
    out = []
    for idx in order:
        ch = s[idx]
        out.append(MIRROR.get(ch, ch) if lv[idx] % 2 == 1 else ch)
    return ''.join(out)


def visual(text: str) -> str:
    """الشكل اللي يترسم: تشكيل، وبعده ترتيب بصري. كله جوّه الكود، مفيش مكتبات."""
    return _simple_visual(shape(text))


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
