"""Arabic text utilities: normalisation, tokenisation, light stemming, and the
small football lexicon the grammar checks rely on.

No external NLP dependency on purpose.  The app has to boot on a free tier with a
few hundred megabytes of RAM; a full morphological analyser would cost more than
the report it is checking.  What is here is small, readable, and testable, and
where a rule is a rule it says so.
"""
from __future__ import annotations

import re

DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
TATWEEL = "\u0640"
PUNCT = "،؛؟!.,:()[]{}«»\"'…-"

ALEF_FORMS = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"}
YA_FORMS = {"ى": "ي", "ئ": "ي", "ؤ": "و"}

PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ف", "ب", "ك", "ل")
SUFFIXES = ("ها", "هم", "هن", "كم", "نا", "ون", "ين", "ات", "ان", "ه", "ي", "ا", "ة")


def strip_diacritics(text: str) -> str:
    return DIACRITICS.sub("", text).replace(TATWEEL, "")


def normalize(text: str) -> str:
    """Normalise for comparison only.  Never use the output as display text: it
    throws away the spelling the reader is supposed to see."""
    t = strip_diacritics(text)
    for a, b in ALEF_FORMS.items():
        t = t.replace(a, b)
    for a, b in YA_FORMS.items():
        t = t.replace(a, b)
    t = t.replace("ة", "ه")
    return re.sub(r"\s+", " ", t).strip()


def is_arabic(word: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", word))


def tokens(text: str) -> list[str]:
    return [w for w in re.split(r"[\s\u060C؛؟!.,:()\[\]{}«»\"'…\-]+", text) if w]


def light_stem(word: str) -> str:
    """Strip the clitics Arabic attaches to the front and back of a word.

    Deliberately crude: it is used for matching a token against the lexicon, not
    for producing text, so over-stemming costs a missed match rather than a wrong
    word on the page.
    """
    w = normalize(word)
    for p in PREFIXES:
        if w.startswith(p) and len(w) - len(p) >= 3:
            w = w[len(p):]
            break
    for s in SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 3:
            w = w[: -len(s)]
            break
    return w


# ---------------------------------------------------------------- lexicon
# Football nouns with the plural form a native reader expects after 3-10.
# Curated by hand; a broken plural cannot be derived by rule, so it is listed.

PLURALS = {
    "ثغرة": "ثغرات", "تمريرة": "تمريرات", "تسديدة": "تسديدات", "كرة": "كرات",
    "فرصة": "فرص", "فرق": "فرق", "فريق": "فرق", "مباراة": "مباريات", "هدف": "أهداف",
    "لاعب": "لاعبين", "خطأ": "أخطاء", "خسارة": "خسائر", "استحواذ": "استحواذات",
    "ركنية": "ركنيات", "ضربة": "ضربات", "هجمة": "هجمات", "مرتدة": "مرتدات",
    "تغطية": "تغطيات", "منطقة": "مناطق", "جهة": "جهات", "قناة": "قنوات",
    "دقيقة": "دقائق", "نقطة": "نقاط", "شوط": "أشواط", "بطولة": "بطولات",
    "مقارنة": "مقارنات", "قراءة": "قراءات", "ثانية": "ثواني", "لمسة": "لمسات",
    "خطوة": "خطوات", "زاوية": "زوايا", "نسبة": "نسب", "قيمة": "قيم",
}

# plurals a native reader accepts after 3-10 that have no singular in the table above
EXTRA_PLURALS = {
    "أرقام", "ثغرات", "فرص", "أهداف", "أخطاء", "مناطق", "جهات", "قنوات", "دقائق",
    "نقاط", "أشواط", "بطولات", "مقارنات", "قراءات", "ثواني", "لمسات", "خطوات",
    "زوايا", "نسب", "قيم", "مباريات", "تمريرات", "تسديدات", "كرات", "لاعبين",
    "فرق", "حالات", "أشكال", "بيانات", "أرقام", "ضربات", "ركنيات", "هجمات",
}

SINGULAR = {v: k for k, v in PLURALS.items()}
PLURAL_FORMS = set(PLURALS.values()) | EXTRA_PLURALS

ARABIC_NUMBERS = {
    "3": "3", "4": "4", "5": "5", "6": "6", "7": "7", "8": "8", "9": "9", "10": "10",
}


# Nouns this generator prints next to a number, with the plural Arabic wants for 3-10.
# Curated on purpose: only pairs where the plural is unambiguous.
COUNT_MAP = {
    "تسديدة": "تسديدات", "فريق": "فرق", "هدف": "أهداف", "ركنية": "ركنيات",
    "ثغرة": "ثغرات", "تمريرة": "تمريرات", "مباراة": "مباريات", "دقيقة": "دقائق",
    "كرة": "كرات", "فرصة": "فرص", "خطأ": "أخطاء", "لمسة": "لمسات",
    "لاعب": "لاعبين", "جهة": "جهات", "منطقة": "مناطق", "قناة": "قنوات",
}
COUNT_REV = {v: k for k, v in COUNT_MAP.items()}

# a number glued to a preceding Arabic letter ("و10") still counts as a number
_COUNT_RE = re.compile(r"(?<![\d.])(\d{1,3})\s+([\u0621-\u063A\u0641-\u064A]+)")


def counted(n: int, singular: str, plural: str) -> str:
    """The noun form to print after n.  3-10 takes a plural, 11+ a singular."""
    return plural if 3 <= n <= 10 else singular


def fix_counts(text: str) -> str:
    """Correct numeral agreement in generated text using the curated map.

    This is the renderer's last step before the quality gate checks the result, so
    a template that interpolates a raw number cannot ship the wrong noun form.
    Nouns outside the map are left untouched and the gate reports them instead.
    """
    def repl(m):
        n = int(m.group(1))
        word = m.group(2)
        if 3 <= n <= 10 and word in COUNT_MAP:
            return f"{m.group(1)} {COUNT_MAP[word]}"
        if n >= 11 and word in COUNT_REV:
            return f"{m.group(1)} {COUNT_REV[word]}"
        return m.group(0)
    return _COUNT_RE.sub(repl, text)


def numeral_rule(n: int) -> str:
    """Which noun form Arabic wants after a numeral.

    3-10 takes a plural; 11 and above takes a singular accusative.  1 and 2 are
    handled by the dual form and are not produced by this report generator.
    """
    if 3 <= n <= 10:
        return "plural"
    if n >= 11:
        return "singular"
    return "any"
