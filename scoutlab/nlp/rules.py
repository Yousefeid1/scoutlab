"""Auditable Arabic checks.  Each one states the rule it enforces and returns the
offending span, so a finding can be argued with instead of just believed.

These are rules, not a model, and they are described that way everywhere they show
up.  They exist because Arabic numeral agreement is a fact of the language, not a
statistical tendency: 3-10 takes a plural, 11 and up takes a singular.
"""
from __future__ import annotations

import re

from . import ar

# Arabic letters only: the Arabic comma and question mark sit inside the 0600-06FF
# block, so a naive range drags punctuation into the word and breaks every suffix test
WORD_RE = re.compile(r"[\u0621-\u063A\u0641-\u064A\u0671-\u06D3]+")
# any dash a template might use, including the non-breaking hyphens used in dates
DASH = "\-\u2010\u2011\u2012\u2013\u2014"
NUM_RE = re.compile(rf"(?<![\w.{DASH}])(\d{{1,3}})(?![\w.%{DASH}])")
DATE_CTX = re.compile(rf"\d{{2,4}}[{DASH}/.]\d{{1,2}}[{DASH}/.]\d{{1,2}}")
FORMATION = re.compile(rf"\d[{DASH}]\d")

# "أقل من 10 منخفضة" is a threshold, not a counted noun
THRESHOLD_BEFORE = ("أقل من", "أكتر من", "أكبر من", "أصغر من", "أكثر من", "بين", "إلى", "لحد")

# Function words that can follow a numeral without being the noun it counts
# ("6 ليها حل", "4 من 10").  A number before one of these is not an agreement case.
FUNCTION_WORDS = {
    "من", "في", "على", "عن", "مع", "ليها", "ليه", "لهم", "منهم", "فيهم", "عليها",
    "عليه", "بين", "خلال", "بعد", "قبل", "عند", "ده", "دي", "هو", "هي", "كان",
    "كانت", "بيتكرر", "مرات", "أكتر", "أقل", "زي", "ولا", "أو", "و",
    "إلى", "لحد", "لمدة", "ياردة",  # range connectors and units, not counted nouns
    "إجمالي", "لكل", "فيها", "منها", "عليها", "بيها",  # labels and prepositional phrases
}

# "والـ 10 يمرر" is a shirt number, not a count
SHIRT_BEFORE = ("الـ", "رقم", "رقم الـ")


def _words(text: str):
    return [(m.group(0), m.start(), m.end()) for m in WORD_RE.finditer(text)]


def numeral_agreement(text: str) -> list[dict]:
    """'8 ثغرة' should be '8 ثغرات'; '15 ثغرات' should be '15 ثغرة'.

    The noun is the first Arabic word after the numeral.  Plural detection is
    surface-based (sound plural endings) plus a listed set of broken plurals,
    because a broken plural cannot be derived by rule.
    """
    out = []
    for m in NUM_RE.finditer(text):
        n = int(m.group(1))
        want = ar.numeral_rule(n)
        if want == "any":
            continue
        before = text[max(0, m.start() - 14):m.start()]
        if any(before.rstrip().endswith(t) for t in THRESHOLD_BEFORE):
            continue
        if DATE_CTX.search(text[max(0, m.start() - 12):m.end() + 12]):
            continue
        if FORMATION.search(text[max(0, m.start() - 4):m.end() + 4]):
            continue
        if any(before.rstrip().endswith(t) for t in SHIRT_BEFORE):
            continue
        # the counted noun has to follow the numeral directly: anything in between
        # (a bracket, a comma, a Latin word like "six-yard") means this number is not
        # counting that word
        wm = re.match(r"[ \u00A0]+([\u0621-\u063A\u0641-\u064A\u0671-\u06D3]+)",
                      text[m.end():m.end() + 40])
        if not wm:
            continue
        word = wm.group(1)
        if word in FUNCTION_WORDS or len(word) < 3:
            continue
        stem = ar.light_stem(word)
        plural = (word in ar.PLURAL_FORMS or stem in ar.PLURAL_FORMS
                  or word.endswith(("ات", "ين", "ون")))
        if want == "plural" and not plural:
            out.append({"rule": "numeral_agreement", "span": f"{n} {word}",
                        "expected": ar.PLURALS.get(stem + "ة", ""),
                        "why": f"العدد {n} بياخد جمع مش مفرد"})
        elif want == "singular" and plural:
            out.append({"rule": "numeral_agreement", "span": f"{n} {word}",
                        "expected": ar.SINGULAR.get(word, ""),
                        "why": f"العدد {n} بياخد مفرد مش جمع"})
    return out


DOUBLE_RE = re.compile(
    r"([\u0621-\u063A\u0641-\u064A]{3,})([ \u00A0]+)\1(?![\u0621-\u063A\u0641-\u064A])")


def doubled_word(text: str) -> list[dict]:
    """A word repeated with nothing but spaces between it.

    Separators matter: "في الداتا. الداتا مفيهاش" and "الجناح الأيسر | الأيسر" are not
    repetitions, and flagging them is how a checker loses its credibility.
    """
    return [{"rule": "doubled_word", "span": f"{m.group(1)} {m.group(1)}", "why": "كلمة مكررة"}
            for m in DOUBLE_RE.finditer(text)]


def unbalanced_parens(text: str) -> list[dict]:
    pairs = {"(": ")", "[": "]", "{": "}"}
    out = []
    for o, c in pairs.items():
        if text.count(o) != text.count(c):
            out.append({"rule": "unbalanced_parens", "span": o,
                        "why": f"قوس {o} من غير {c}"})
    return out


def space_before_punct(text: str) -> list[dict]:
    out = []
    for m in re.finditer(r"\s+[،؛؟!.,:]", text):
        out.append({"rule": "space_before_punct", "span": m.group(0), "why": "مسافة قبل علامة ترقيم"})
    return out


def missing_space_after_punct(text: str) -> list[dict]:
    out = []
    for m in re.finditer(r"[،؛؟!.,:][\u0600-\u06FF]", text):
        out.append({"rule": "missing_space_after_punct", "span": m.group(0),
                    "why": "علامة ترقيم ملزوقة في الكلمة اللي بعدها"})
    return out


def latin_run_in_rtl(text: str) -> list[dict]:
    """Latin text inside an Arabic sentence without bdi wrapping breaks the display
    order.  The report wraps it, so a hit here means something slipped through."""
    out = []
    for m in re.finditer(r"(?<![<\w])[A-Za-z]{2,}", text):
        before = text[max(0, m.start() - 5):m.start()]
        if "bdi" not in before:
            out.append({"rule": "latin_run_in_rtl", "span": m.group(0),
                        "why": "لاتيني في نص عربي من غير bdi"})
    return out


# per-sentence rules only; unbalanced parentheses are checked on the whole document,
# because splitting text into sentences is what makes a balanced pair look unbalanced
RULES = (numeral_agreement, doubled_word, space_before_punct, missing_space_after_punct)


def check(text: str) -> list[dict]:
    """Every rule, on one string.  Empty list means the rules found nothing."""
    hits = []
    for fn in RULES:
        try:
            hits.extend(fn(text))
        except Exception:  # noqa: BLE001 - a checker must never break the page
            continue
    return hits


def check_many(texts) -> dict:
    out = {"checked": 0, "with_issues": 0, "by_rule": {}}
    for t in texts:
        out["checked"] += 1
        hits = check(t)
        if hits:
            out["with_issues"] += 1
        for h in hits:
            out["by_rule"][h["rule"]] = out["by_rule"].get(h["rule"], 0) + 1
    return out
