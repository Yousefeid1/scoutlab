# -*- coding: utf-8 -*-
"""xT: قيمة المتوقع من المكان — مبنية من الداتا نفسها، مش من موديل بره.

الطريقة (معلنة بالكامل):
- شبكة 16 عمود × 12 صف على ملعب 120×80 (خلية 7.5 × 6.7 وحدة).
- لكل حدث في المباراة، بنبص على نفس الحيازة: هل نفس الفريق سدّد خلال 10 ثواني أو 5 أحداث بعده؟
  لو أيوه، الخلية بتاخد 1، غير كده 0.
- قيمة الخلية = متوسط النتيجة، مع تنعيم بسيط (prior = متوسط الملعب) علشان الخلايا اللي فيها
  أحداث قليلة ما تطلعش قيمة متطرفة.

اللي الموديل مش بيمثّله: مكان باقي اللاعبين (إلا في 360)، ومهارة اللاعب، والضغط. القيمة دي
خاصية المكان والحيازة، مش خاصية اللاعب.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import data

NX, NY = 16, 12
LOOKAHEAD_S = 10
LOOKAHEAD_N = 5
PRIOR_WEIGHT = 40.0


def _cell(loc) -> tuple[int, int] | None:
    if not loc:
        return None
    x, y = float(loc[0]), float(loc[1])
    if not (0 <= x <= 120 and 0 <= y <= 80):
        return None
    return min(NX - 1, int(x / 120 * NX)), min(NY - 1, int(y / 80 * NY))


def build(competition: int, season: int, max_matches: int | None = None) -> dict:
    ms = data.matches(competition, season)
    if max_matches:
        ms = ms[:max_matches]
    hits: dict[tuple[int, int], float] = {}
    n: dict[tuple[int, int], int] = {}
    for m in ms:
        ev = data.events(m["match_id"])
        for i, e in enumerate(ev):
            c = _cell(e.get("location"))
            if c is None:
                continue
            team = (e.get("team") or {}).get("name")
            poss = e.get("possession")
            shot = 0
            for j in range(i + 1, min(len(ev), i + 1 + LOOKAHEAD_N)):
                q = ev[j]
                if q.get("possession") != poss:
                    break
                if (q.get("type") or {}).get("name") == "Shot" and (q.get("team") or {}).get("name") == team:
                    shot = 1
                    break
            n[c] = n.get(c, 0) + 1
            hits[c] = hits.get(c, 0.0) + shot
    total_n = sum(n.values()) or 1
    base = sum(hits.values()) / total_n
    grid = {}
    for cx in range(NX):
        for cy in range(NY):
            k = (cx, cy)
            grid[f"{cx},{cy}"] = round((hits.get(k, 0.0) + PRIOR_WEIGHT * base) / (n.get(k, 0) + PRIOR_WEIGHT), 5)
    return {"competition": competition, "season": season, "matches": len(ms), "events": total_n,
            "grid": grid, "nx": NX, "ny": NY, "lookahead_events": LOOKAHEAD_N, "base_rate": round(base, 5),
            "method": "P(shot by same team within 5 events in the same possession), 16x12 grid, prior 40"}


def save(model: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def value(model: dict, loc) -> float:
    c = _cell(loc)
    if c is None:
        return 0.0
    return model["grid"].get(f"{c[0]},{c[1]}", model["base_rate"])
