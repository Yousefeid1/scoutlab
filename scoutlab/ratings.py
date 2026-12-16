"""تقييم اللاعب أثناء المباراة. صيغة ScoutLab المبسطة، مش تقييم رسمي ومش معايَرة بعد.

rating = 6.0 + shrink * Σ(وزن × عدّاد)، بين 3 و10. shrink = min(1, دقايق/30) علشان اللي لعب دقايق قليلة ماياخدش تقييم متطرف.
الأوزان قابلة للتعديل وللمعايرة مقابل تقييمات منشورة أو آراء مدربين (لسه ماتعملش).
"""
from __future__ import annotations

WEIGHTS = {
    "passes_ok": 0.02, "passes_failed": -0.04, "prog_pass": 0.10, "prog_carry": 0.10, "carries_ft": 0.08,
    "key_passes": 0.40, "xa": 3.0, "xg": 3.0, "goals": 1.5, "dribbles_ok": 0.15, "dribbles_failed": -0.05,
    "tackles_won": 0.15, "interceptions": 0.15, "recoveries": 0.08, "press_regain": 0.05, "loss_own_half": -0.05,
}
BASE = 6.0


def rating(p: dict) -> float:
    c = dict(p)
    c["passes_failed"] = p.get("passes", 0) - p.get("passes_ok", 0)
    c["dribbles_failed"] = p.get("dribbles", 0) - p.get("dribbles_ok", 0)
    pts = sum(w * c.get(k, 0) for k, w in WEIGHTS.items())
    shrink = min(1.0, p.get("min", 0) / 30.0)
    return round(max(3.0, min(10.0, BASE + shrink * pts)), 1)


def table(players: dict, min_minutes: float = 1.0) -> list[dict]:
    rows = []
    for name, p in players.items():
        if p.get("min", 0) < min_minutes:
            continue
        rows.append({"name": name, "min": round(p["min"]), "passes": int(p.get("passes", 0)),
                     "passes_ok": int(p.get("passes_ok", 0)), "shots": int(p.get("shots", 0)),
                     "dribbles": int(p.get("dribbles", 0)), "dribbles_ok": int(p.get("dribbles_ok", 0)),
                     "rating": rating(p)})
    return sorted(rows, key=lambda r: -r["rating"])
