"""Auditable Arabic checks.  Each one states the rule it enforces and returns the
offending span, so a finding can be argued with instead of just believed.

These are rules, not a model, and they are described that way everywhere they show
up.  They exist because Arabic numeral agreement is a fact of the language, not a
statistical tendency: 3-10 takes a plural, 11 and up takes a singular.
"""
from __future__ import annotations

import re

from . import ar

WORD_RE = re.compile(r"[\u0600-\u06FF]+")
NUM_RE = re.compile(r"(?<![\w.\-])(\d{1,3})(?![\w.%\-])")

# Function words that can follow a numeral without being the noun it counts
# ("6 ليها حل", "4 من 10").  A number before one of these is not an agreement case.
FUNCTION_WORDS = {
    "من", "في", "على", "عن", "مع", "ليها", "ليه", "لهم", "منهم", "فيهم", "عليها",
    "عليه", "بين", "خلال", "بعد", "قبل", "عند", "ده", "دي", "هو", "هي", "كان",
    "كانت", "بيتكرر", "مرات", "أكتر", "أقل", "زي", "ولا", "أو", "و",
}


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
        wm = WORD_RE.search(text, m.end(), m.end() + 40)
        if not wm:
            continue
        word = wm.group(0)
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


def doubled_word(text: str) -> list[dict]:
    words = _words(text)
    out = []
    for (a, _s, _e), (b, _s2, _e2) in zip(words, words[1:]):
        if ar.normalize(a) == ar.normalize(b) and len(a) > 2:
            out.append({"rule": "doubled_word", "span": f"{a} {b}", "why": "كلمة مكررة"})
    return out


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


RULES = (numeral_agreement, doubled_word, unbalanced_parens, space_before_punct,
         missing_space_after_punct)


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
