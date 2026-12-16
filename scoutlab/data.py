"""طبقة الداتا: تحميل من StatsBomb open data على GitHub مع كاش محلي. بدون مفاتيح ولا حسابات."""
from __future__ import annotations

import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
# ملفات محسوبة مسبقًا ومرفقة مع المشروع (8 ميجا): بطولة أفريقيا 2023 كاملة + كأس العالم 2018 (قوايم المباريات)
# + أحداث مباراة 8658. بتتنسخ للكاش أول مرة، علشان الموقع يفتح من غير أي تحميل وقت التشغيل.
PRECOMPUTED = Path(__file__).resolve().parent.parent / "precomputed"
_SEEDED: set[str] = set()


def cache_dir() -> Path:
    d = Path(os.environ.get("SCOUTLAB_CACHE", Path.cwd() / "data_cache"))
    d.mkdir(parents=True, exist_ok=True)
    _seed(d)
    return d


def _seed(d: Path) -> None:
    """نسخة أول مرة بس، ومابيمسحش ولا بيعدّل أي ملف موجود."""
    key = str(d.resolve())
    if key in _SEEDED:
        return
    _SEEDED.add(key)
    if not PRECOMPUTED.is_dir():
        return
    import shutil
    for src in PRECOMPUTED.rglob("*"):
        if not src.is_file():
            continue
        dst = d / src.relative_to(PRECOMPUTED)
        if dst.exists():
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        except OSError:
            pass


def _fetch(rel: str) -> Path:
    """يحمّل الملف الخام للكاش (من غير parse، علشان الذاكرة)."""
    path = cache_dir() / rel
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(f"{BASE}/{rel}", headers={"User-Agent": "scoutlab/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
            assert raw.lstrip()[:1] in (b'[', b'{'), 'مش JSON'
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(raw)
            tmp.replace(path)
            return path
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"تعذر تحميل {rel}: {last}")


def _get(rel: str):
    return json.loads(_fetch(rel).read_text(encoding="utf-8"))


def competitions() -> list[dict]:
    return _get("competitions.json")


def matches(competition_id: int, season_id: int) -> list[dict]:
    ms = _get(f"matches/{competition_id}/{season_id}.json")
    return sorted(ms, key=lambda m: (m["match_date"], m["match_id"]))


def events(match_id: int) -> list[dict]:
    return _get(f"events/{match_id}.json")


def three_sixty(match_id: int):
    """فريمات 360 (مكان كل اللاعبين في لحظة الحدث). مش موجودة لكل البطولات: بترجع None لو مش متاحة."""
    rel = f"three-sixty/{match_id}.json"
    try:
        return _get(rel)
    except Exception:  # noqa: BLE001
        return None


def prefetch(match_ids, workers: int = 4) -> None:
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda m: _fetch(f"events/{m}.json"), match_ids))


def home_away(m: dict) -> tuple[str, str]:
    return m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]


def find_team(ms: list[dict], name: str) -> str:
    names = sorted({t for m in ms for t in home_away(m)})
    for n in names:
        if n.lower() == name.lower():
            return n
    cands = [n for n in names if name.lower() in n.lower()]
    if len(cands) == 1:
        return cands[0]
    raise SystemExit(f"الفريق '{name}' مش موجود. الفرق المتاحة: {', '.join(names)}")
