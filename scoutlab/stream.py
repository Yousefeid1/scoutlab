"""الواجهة (seam) اللي بتسمح لأحداث مستخرجة من الفيديو تدخل نفس محرك التحليل.

العقد: دالة analyse_stream بتاخد أي iterable من أحداث بصيغة StatsBomb (انظر docs/EVENT_SCHEMA.md)
وكل حدث ممكن يحمل:
    confidence : رقم من 0 لـ 1 (افتراضي 1.0 للداتا المسجّلة يدويًا)
    source     : "statsbomb" أو "video" (للتتبّع فقط)
والنتيجة نفس نتيجة analyse_match + ملخص ثقة. مفيش أي كود هنا بيعرف حاجة عن الفيديو نفسه.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from .metrics import analyse_match

REQUIRED = ("type", "team", "period", "minute", "second", "possession", "possession_team", "play_pattern")
LOCATED = {"Pass", "Carry", "Shot", "Pressure", "Duel", "Interception", "Foul Committed", "Dispossessed",
           "Miscontrol", "Dribble", "Ball Recovery"}


def validate_event(e: dict) -> list[str]:
    errs = [f"ناقص الحقل {k}" for k in REQUIRED if k not in e]
    t = e.get("type", {}).get("name")
    if t in LOCATED and "location" not in e:
        errs.append("ناقص location")
    if t == "Pass" and "pass" not in e:
        errs.append("ناقص pass")
    if t == "Shot" and "shot" not in e:
        errs.append("ناقص shot (مطلوب statsbomb_xg)")
    return errs


def analyse_stream(events: Iterable[dict], team: str, opp: str, min_confidence: float = 0.0) -> dict:
    """يحلل تيار أحداث (من الفيديو أو غيره).

    - الأحداث اللي ثقتها أقل من min_confidence بتتشال ويتحسب كام اتشال.
    - الأحداث غير الصالحة بتتسجل في report['invalid'] ومابتدخلش التحليل.
    - مفيش حاجة بتتخمّن: لو لاعبين/تشكيلة مش موجودة، دقايق اللاعبين تفضل صفر.
    """
    kept, invalid = [], []
    dropped = 0
    conf = defaultdict(list)
    for i, e in enumerate(events):
        c = float(e.get("confidence", 1.0))
        errs = validate_event(e)
        if errs:
            invalid.append((i, errs))
            continue
        conf[e["type"]["name"]].append(c)
        if c < min_confidence:
            dropped += 1
            continue
        e = dict(e)
        e.setdefault("index", i)
        e.setdefault("id", f"stream-{i}")
        kept.append(e)
    res = analyse_match(kept, team, opp=opp)
    res["stream"] = {
        "events_in": len(kept) + dropped + len(invalid), "kept": len(kept), "dropped_low_confidence": dropped,
        "invalid": invalid[:50], "n_invalid": len(invalid), "min_confidence": min_confidence,
        "mean_confidence_by_type": {k: sum(v) / len(v) for k, v in conf.items()},
    }
    return res
