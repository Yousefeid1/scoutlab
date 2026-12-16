"""The Arabic quality gate: a report does not ship with a rule finding in it.

Why a gate and not a script someone remembers to run: the three defects that
reached the coach were in the report for days.  A checker that only runs when
someone types a command did not catch them; a build that refuses to produce the
page would have.

Three modes, set by SCOUTLAB_ARABIC_GATE:

    strict (default)  a finding stops the build and the message names the rule,
                      the offending span and the sentence
    warn              the finding is returned and printed, the page still renders
    off               nothing runs

Escape hatch for a false positive: add "rule|span" on its own line to
docs/arabic_allowlist.txt.  The entry is visible in the repo and in the quality
line on the page, so an allowlist cannot quietly swallow a real defect.

Only the deterministic rules run here.  The learned detector stays advisory: it is
weak on single-word damage, and a gate that cries wolf gets switched off.
"""
from __future__ import annotations

import html as htmllib
import os
import re
from pathlib import Path

from . import rules

ROOT = Path(__file__).resolve().parent.parent.parent
ALLOWLIST = ROOT / "docs" / "arabic_allowlist.txt"
MODES = ("strict", "warn", "off")


class ArabicQualityError(RuntimeError):
    """Raised in strict mode when the generated Arabic breaks a rule."""

    def __init__(self, findings: list[dict], checked: int):
        self.findings = findings
        self.checked = checked
        lines = [f"فحص العربي وقف التقرير: {len(findings)} مخالفة في {checked} مقطع نص."]
        for f in findings[:10]:
            lines.append(f"• [{f['rule']}] «{f['span']}» — {f['why']}")
            if f.get("sentence"):
                lines.append(f"  في: {f['sentence']}")
        if len(findings) > 10:
            lines.append(f"• و{len(findings) - 10} غيرهم.")
        lines.append("لو دي إنذارات غلط: ضيف السطر «rule|span» في docs/arabic_allowlist.txt، "
                     "أو شغّل بـ SCOUTLAB_ARABIC_GATE=warn.")
        super().__init__("\n".join(lines))


def mode() -> str:
    m = (os.environ.get("SCOUTLAB_ARABIC_GATE") or "strict").strip().lower()
    return m if m in MODES else "strict"


def allowlist() -> set[tuple[str, str]]:
    if not ALLOWLIST.exists():
        return set()
    out = set()
    for line in ALLOWLIST.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        rule, span = line.split("|", 1)
        out.add((rule.strip(), span.strip()))
    return out


TAG = re.compile(r"<[^>]+>")
TAG_BLOCK = re.compile(r"</(td|th|tr|li|p|div|h[1-6]|figcaption)>|<br\s*/?>", re.I)


def segments(doc: str) -> list[str]:
    """Text blocks the rules can be applied to.

    Blocks, not sentences: a table cell like "8 ثغرة" is short but it is still
    user-facing Arabic, and a sentence-only check would walk straight past it.
    """
    text = htmllib.unescape(TAG.sub("", TAG_BLOCK.sub("\n", doc)))
    out = []
    for line in text.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if len(line) >= 6 and re.search(r"[\u0600-\u06FF]", line):
            out.append(line)
    return out


def check(doc: str) -> dict:
    """Every rule finding in a rendered page, minus the allowlisted ones."""
    sents = segments(doc)
    allowed = allowlist()
    findings, suppressed = [], []
    for h in rules.unbalanced_parens(doc):
        h = dict(h)
        if (h["rule"], h["span"]) in allowed:
            suppressed.append(h)
        else:
            findings.append(h)
    for s in sents:
        for h in rules.check(s):
            h = dict(h)
            if (h["rule"], h["span"]) in allowed:
                suppressed.append(h)
                continue
            h["sentence"] = s[:160]
            findings.append(h)
    return {"sentences": len(sents), "findings": findings, "suppressed": len(suppressed),
            "mode": mode()}


def check_strings(strings) -> dict:
    """The primary entry point: the raw strings the renderer handed to the page.

    Checking source strings instead of rendered HTML removes a whole class of false
    alarm that comes from tag boundaries and table cells, so the gate can stay
    strict without crying wolf.
    """
    allowed = allowlist()
    findings, suppressed, n = [], 0, 0
    for text in strings:
        text = str(text)
        if len(text.strip()) < 3 or not re.search(r"[\u0600-\u06FF]", text):
            continue
        n += 1
        for h in list(rules.check(text)) + list(rules.unbalanced_parens(text)):
            h = dict(h)
            if (h["rule"], h["span"]) in allowed:
                suppressed += 1
                continue
            h["sentence"] = text[:160]
            findings.append(h)
    return {"sentences": n, "findings": findings, "suppressed": suppressed, "mode": mode()}


def enforce_strings(strings) -> dict:
    m = mode()
    if m == "off":
        return {"sentences": 0, "findings": [], "suppressed": 0, "mode": m}
    res = check_strings(strings)
    if res["findings"] and m == "strict":
        raise ArabicQualityError(res["findings"], res["sentences"])
    return res


def enforce(doc: str) -> dict:
    """Check a rendered page and stop the build in strict mode if anything is wrong."""
    m = mode()
    if m == "off":
        return {"sentences": 0, "findings": [], "suppressed": 0, "mode": m}
    res = check(doc)
    if res["findings"] and m == "strict":
        raise ArabicQualityError(res["findings"], res["sentences"])
    return res


def line(res: dict) -> str:
    """One line for the page, so the gate is visible instead of invisible."""
    if res["mode"] == "off":
        return "فحص العربي: متوقف في النسخة دي (SCOUTLAB_ARABIC_GATE=off)."
    n = len(res["findings"])
    sup = f"، {res['suppressed']} في قايمة السماح" if res.get("suppressed") else ""
    return (f"فحص العربي: {res['sentences']} نص، {n} مخالفة{sup} — "
            f"القواعد: مطابقة العدد، الكلمات المكررة، المسافات، الأقواس.")
