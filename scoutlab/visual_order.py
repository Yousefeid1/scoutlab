"""الترتيب البصري (bidi) للنص العربي قبل رسمه: بايثون خالص، من غير أي مكتبة.

القواعد الأساسية من UAX#9 اللي نصوص التقارير محتاجاها: تصنيف الحروف، اتجاه الفقرة
من أول حرف قوي، حل المحايد (N1/N2)، ترتيب المقاطع، وعكس الأقواس.

الموديول ده منفصل عن arabic_text.py بقصد: الرسم بينادي عليه مباشرة، فلو نسخة قديمة
من arabic_text.py فضلت على السيرفر، الترتيب مايقفش. وفي الآخر فحص ذاتي وقت الاستيراد:
لو الترتيب رجّع النص زي ما هو، الموديول بيرمي استثناء بدل ما يرسم عربي مقلوب في صمت.
"""
from __future__ import annotations

MIRROR = {'(': ')', ')': '(', '[': ']', ']': '[', '{': '}', '}': '{',
          '<': '>', '>': '<', '«': '»', '»': '«'}

_AR_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
              (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
_AR_DIGITS = ((0x0660, 0x0669), (0x06F0, 0x06F9))
_NUM_JOIN = set('%+\u2212-.,:/\u066b\u066c')

STATS = {"reorder": 0, "to_visual": 0}


def is_arabic(ch: str) -> bool:
    o = ord(ch)
    return any(a <= o <= b for a, b in _AR_RANGES)


def has_arabic(s: str) -> bool:
    return any(is_arabic(c) for c in s)


def classify(ch: str, prev: str = '', nxt: str = '') -> str:
    """تصنيف الحرف: عربي (R) / رقم عربي (AN) / رقم لاتيني (EN) / لاتيني (L) / محايد (N)."""
    o = ord(ch)
    for a, b in _AR_RANGES:
        if a <= o <= b:
            return 'R'
    for a, b in _AR_DIGITS:
        if a <= o <= b:
            return 'AN'
    if ch.isdigit():
        return 'EN'
    if ch in _NUM_JOIN and (prev.isdigit() or nxt.isdigit()):
        return 'EN'
    if ('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or (o > 0x2000 and ch.isalpha()):
        return 'L'
    return 'N'


def levels(s: str) -> tuple[list[int], int]:
    """مستويات التوجيه لكل حرف حسب UAX#9 (نسخة مبسطة تغطي نصوص التقارير)."""
    cls = [classify(c, s[i - 1] if i else '', s[i + 1] if i + 1 < len(s) else '')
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
    i, n = 0, len(s)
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


def reorder(s: str) -> str:
    """يرتّب النص للرسم: عكس المقاطع من اليمين للشمال، مع عكس الأقواس."""
    if not s:
        return s
    lv, base = levels(s)
    order = list(range(len(s)))
    highest = max(lv) if lv else 0
    lowest_odd = min((v for v in lv if v % 2 == 1), default=highest + 1)
    for level in range(highest, lowest_odd - 1, -1):
        i, n = 0, len(order)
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


def to_visual(shaped: str) -> str:
    """المسار اللي بيرسم: الترتيب على النص المنسّق. مفيش أي شرط بيرجّع النص زي ما هو."""
    STATS["to_visual"] += 1
    STATS["reorder"] += 1
    return reorder(str(shaped))


def _selfcheck() -> None:
    """لو الترتيب no-op على الجهاز ده، نرمي استثناء وقت الاستيراد بدل رسم مقلوب."""
    probe = "\u0627\u0627\u0627\u0628"          # ااااب
    out = reorder(probe)
    if out == probe or out[0] != "\u0628":
        raise RuntimeError(
            "visual_order self-check failed: reorder(%r) -> %r (expected the beh first). "
            "Arabic would render reversed; refusing to draw." % (probe, out))
    pair = "\u0627\u0628"                       # اب
    if reorder(pair) != "\u0628\u0627":          # با
        raise RuntimeError("visual_order self-check failed: reorder(%r) -> %r"
                           % (pair, reorder(pair)))


_selfcheck()
