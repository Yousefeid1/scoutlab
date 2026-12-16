"""مصدر الفيديو: بيقرا مخرجات وحدة الرؤية الحاسوبية من مجلد، ويدخلها نفس المحرك عن طريق stream.analyse_stream.

الشكل المتوقع (video_data/<key>/):
  manifest.json  {"match_id": 3922240?, "competition": 1267, "season": 107, "home": "...", "away": "...",
                  "video": "match.mp4", "events": "events.json", "tracking": "tracking.json",
                  "sync": {"anchors": [{"video_s": 0, "game_s": 0}, ...]},   # ربط وقت الفيديو بوقت المباراة
                  "synthetic": false}
  events.json    قايمة أحداث بصيغة StatsBomb + confidence (انظر docs/EVENT_SCHEMA.md)
  tracking.json  {"frames": [{"t": ثواني الفيديو, "players": [{"id", "team": "home|away", "x", "y", "w", "h", "conf", "jersey"}],
                              "ball": {"x", "y", "conf"} | null}]}   الإحداثيات من 0 إلى 1 على إطار الفيديو
المجلد بيتحدد بالمتغير SCOUTLAB_VIDEO_DIR (الافتراضي video_data/ جنب المشروع).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import data, replay, stream

ROOT = Path(__file__).resolve().parent.parent
_CACHE: dict = {}


def video_dir() -> Path:
    return Path(os.environ.get("SCOUTLAB_VIDEO_DIR", ROOT / "video_data"))


def keys() -> list[str]:
    d = video_dir()
    return sorted(p.name for p in d.iterdir() if (p / "manifest.json").exists()) if d.exists() else []


def status(key: str | None) -> dict:
    """جاهز / بنستنى. بيرجّع قايمة فحوصات علشان الصفحة تشرح بالظبط الناقص إيه."""
    d = video_dir() / key if key else None
    checks = []
    man = None
    if d and (d / "manifest.json").exists():
        try:
            man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            return {"status": "waiting", "checks": [{"name": "manifest.json", "ok": False, "note": f"مش JSON صالح: {exc}"}]}
    checks.append({"name": "manifest.json", "ok": bool(man), "note": ""})
    for field, label in (("video", "ملف الفيديو"), ("events", "أحداث الفيديو (events.json)"), ("tracking", "التتبع (tracking.json)")):
        ok = bool(man and man.get(field) and (d / man[field]).exists())
        checks.append({"name": label, "ok": ok, "note": "" if ok else f"{field} مش موجود في manifest أو الملف ناقص"})
    ready = all(c["ok"] for c in checks)
    return {"status": "ready" if ready else "waiting", "checks": checks, "key": key,
            "manifest": man if ready else None,
            "folder": str(video_dir()), "root": str(video_dir())}


def _events(key: str, man: dict) -> list[dict]:
    p = video_dir() / key / man["events"]
    mt = p.stat().st_mtime
    c = _CACHE.get(key)
    if c and c[0] == mt:
        return c[1]
    ev = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(ev, dict):           # شكل وحدة الفيديو: {"events": [...], "invalid": [...]}
        ev = ev.get("events", [])
    ev = sorted((e for e in ev if e.get("period", 1) <= 4), key=lambda e: e.get("index", 0))
    for i, e in enumerate(ev):
        e.setdefault("index", i)
        e.setdefault("id", f"video-{i}")
    _CACHE[key] = (mt, ev)
    return ev


CANON_TYPES = ("Pass", "Shot", "Dribble", "Carry", "Ball Recovery", "Pressure",
               "Interception", "Tackle", "Clearance", "Block", "Duel", "Miscontrol")
M_PER_UNIT = 0.9144          # وحدة إحداثيات StatsBomb = ياردة
# أنواع مش أحداث أداء (تسجيل إداري): مش بتتحسب في جدول المقارنة. الوحدة تقدر تغيّرها من manifest
# عن طريق evaluation.exclude_types.
DEFAULT_EXCLUDE = ("Starting XI", "Half Start", "Half End", "Formation Change", "Tactical Shift",
                   "Player On", "Player Off", "Substitution", "Camera On", "Camera Off",
                   "Ball Receipt*", "Injury Stoppage", "Referee Ball-Drop", "Shield")


def _frames(key: str, man: dict) -> list[dict]:
    p = video_dir() / key / man["tracking"]
    mt = p.stat().st_mtime
    c = _CACHE.get(key + ":frames")
    if c and c[0] == mt:
        return c[1]
    fr = json.loads(p.read_text(encoding="utf-8")).get("frames") or []
    _CACHE[key + ":frames"] = (mt, fr)
    return fr


def _anchor_game(man: dict, video_s: float | None) -> float | None:
    """وقت المباراة المقابل للحظة فيديو (نفس حساب الصفحة في gameT)."""
    a = ((man.get("sync") or {}).get("anchors")) or []
    if not a or video_s is None:
        return None
    a = sorted(a, key=lambda x: x["video_s"])
    if len(a) == 1:
        return a[0]["game_s"] + (video_s - a[0]["video_s"])
    for i in range(len(a) - 1, -1, -1):
        if video_s >= a[i]["video_s"]:
            n = a[i + 1] if i + 1 < len(a) else None
            if not n:
                return a[i]["game_s"] + (video_s - a[i]["video_s"])
            span = (n["video_s"] - a[i]["video_s"]) or 1.0
            return a[i]["game_s"] + (video_s - a[i]["video_s"]) * (n["game_s"] - a[i]["game_s"]) / span
    return a[0]["game_s"] + (video_s - a[0]["video_s"])


def _ids(man: dict) -> tuple[int, int] | None:
    """manifest ممكن يكتب البطولة والموسم أرقام أو أسماء (مثلًا "FIFA World Cup" و"2018")."""
    c, s = man.get("competition"), man.get("season")
    if isinstance(c, int) and isinstance(s, int):
        return c, s
    for x in data.competitions():
        if str(x["competition_name"]).lower() == str(c).lower() and str(x["season_name"]) == str(s):
            return x["competition_id"], x["season_id"]
    return None


def _t(e: dict) -> int | None:
    from .metrics import tsec
    try:
        return tsec(e)
    except Exception:  # noqa: BLE001
        return None


def _team(e: dict) -> str | None:
    return ((e.get("team") or {}).get("name"))


def _type(e: dict) -> str | None:
    return ((e.get("type") or {}).get("name"))


def _loc(e: dict) -> tuple[float, float] | None:
    l = e.get("location")
    if isinstance(l, (list, tuple)) and len(l) >= 2:
        try:
            return float(l[0]), float(l[1])
        except (TypeError, ValueError):
            return None
    return None


def evaluate(video_ev: list[dict], ref_ev: list[dict], g0: float, t: float, tol: float = 3.0,
             positions: bool = False, pos_tol_m: float = 8.0,
             exclude: tuple[str, ...] | list[str] = DEFAULT_EXCLUDE) -> dict:
    """مقارنة أحداث الفيديو بالأحداث المسجّلة بإيد في نفس النافذة الزمنية: عدّ + تطابق بالزمن والفريق والنوع.

    التطابق المكاني بيتفعّل بس لو manifest قال إن المعايرة موثوقة (calibration.trusted)،
    غير كده المواقع منحرفة والمقارنة بالزمن بس. أنواع الأحداث بتتحدد من اللي الوحدة بعتته فعلاً،
    مش من قايمة ثابتة، علشان أي تحسين في الوحدة يظهر في الجدول لوحده."""
    v_all = [e for e in video_ev if (s := _t(e)) is not None and g0 <= s <= t]
    r_all = [e for e in ref_ev if (s := _t(e)) is not None and g0 <= s <= t]
    seen: dict[str, int] = {}
    for e in r_all + v_all:
        nm = _type(e)
        if nm and nm not in exclude:
            seen[nm] = seen.get(nm, 0) + 1
    types = [k for k in CANON_TYPES if k in seen]
    types += sorted((k for k in seen if k not in types), key=lambda k: -seen[k])
    types = types[:12]
    pos_tol_units = pos_tol_m / M_PER_UNIT
    rows, pos_checked = [], 0
    for typ in types:
        v = [e for e in v_all if _type(e) == typ]
        r = [e for e in r_all if _type(e) == typ]
        used, matched = set(), 0
        for e in v:
            le = _loc(e) if positions else None
            best = None
            for j, q in enumerate(r):
                if j in used or _team(q) != _team(e):
                    continue
                dt = abs((_t(q) or 0) - (_t(e) or 0))
                if dt > tol:
                    continue
                if positions:
                    lq = _loc(q)
                    if le and lq:
                        pos_checked += 1
                        if ((le[0] - lq[0]) ** 2 + (le[1] - lq[1]) ** 2) ** 0.5 > pos_tol_units:
                            continue
                if best is None or dt < best[0]:
                    best = (dt, j)
            if best:
                used.add(best[1]); matched += 1
        rows.append({"type": typ, "video": len(v), "reference": len(r), "matched": matched,
                     "precision": (matched / len(v)) if v else None, "recall": (matched / len(r)) if r else None})
    how = f"بالزمن (±{tol:g} ث) والفريق والنوع"
    if positions:
        how += f" والمسافة (±{pos_tol_m:g} م)"
    return {"window": [g0, t], "tolerance_s": tol, "rows": rows, "matching": how,
            "positions": bool(positions), "positions_checked": pos_checked,
            "note": f"تطابق {how} فقط. تقدير أولي على نافذة قصيرة، مش رقم دقة رسمي."}


def _formations(man: dict, home: str, away: str) -> list[dict]:
    """التشكيلات المستنتجة من الوحدة. لو الوحدة ربطت التشكيل بفريق (formations[].team) بيتعرض جنب اسمه."""
    f = ((man.get("vision") or {}).get("formations")) or {}
    items = f.items() if isinstance(f, dict) else list(enumerate(f))
    out = []
    for k, v in items:
        if not isinstance(v, dict) or not v.get("formation"):
            continue
        tm = v.get("team")
        team = None
        if isinstance(tm, str):
            tl = tm.strip().lower()
            if tl in ("home", "h", "0") or tl == home.lower():
                team = home
            elif tl in ("away", "a", "1") or tl == away.lower():
                team = away
        out.append({"key": str(k), "formation": v.get("formation"), "confidence": v.get("confidence"),
                    "team": team, "note": v.get("note")})
    return out


def limits(man: dict, ev: list[dict], evaluation: dict | None, formations: list[dict]) -> list[str]:
    """حدود الصفحة بتتولّد من أرقام الوحدة نفسها، مش مكتوبة بالإيد: لو الوحدة اتحسّنت، الجملة بتتغيّر لوحدها."""
    out = []
    rows = {r["type"]: r for r in ((evaluation or {}).get("rows") or [])}
    for typ, label in (("Pass", "التمريرات"), ("Shot", "التسديدات"), ("Dribble", "المراوغات")):
        r = rows.get(typ)
        if r and r["reference"] >= 3 and r["recall"] is not None and r["recall"] < 0.6:
            out.append(f"عدّ {label}: الفيديو لقى {r['video']} مقابل {r['reference']} مسجّلة بإيد في نفس الفترة "
                       f"(recall {r['recall'] * 100:.0f}%).")
    cal = man.get("calibration") or {}
    off = cal.get("position_offset_units") or cal.get("offset_units")
    if cal.get("trusted"):
        out.append("وحدة الفيديو قالت إن المعايرة موثوقة، فالمقارنة المكانية اتفعّلت. المسافات والسرعات لسه تقديرية.")
    elif isinstance(off, (list, tuple)) and len(off) == 2:
        out.append(f"مواقع الملعب منحرفة بنحو {off[0]} إلى {off[1]} وحدة حسب تقرير الوحدة، "
                   "فالمواقع والمسافات والسرعات من الفيديو مش موثوقة.")
    elif isinstance(off, (int, float)):
        out.append(f"مواقع الملعب منحرفة بنحو {off} وحدة حسب تقرير الوحدة، فالمواقع والمسافات والسرعات مش موثوقة.")
    else:
        out.append("الوحدة مبعبتش تقرير معايرة (calibration) للمواقع، فمفيش مقارنة مكانية ومفيش ثقة في المسافات والسرعات.")
    if not any(e.get("player") or e.get("player_name") or (e.get("pass") or {}).get("recipient") for e in ev):
        out.append("مفيش أسماء لاعبين ولا أرقام قمصان في أحداث الفيديو، فمفيش تقييم فردي للاعبين.")
    if formations and not any(f["team"] for f in formations):
        out.append("التشكيل المستنتج من الفيديو مش مربوط بفريق في الـ manifest، فمعروض كاستنتاج مش كتشكيل معلن.")
    return out


def state(key: str, t: float, since: float = 0.0, min_conf: float = 0.5) -> dict:
    st = status(key)
    if st["status"] != "ready":
        return {"status": "waiting", **st}
    man = st["manifest"]
    ev = [e for e in _events(key, man) if not stream.validate_event(e) or e["type"]["name"] == "Starting XI"]
    home, away = man["home"], man["away"]
    ids = _ids(man) or (0, 0)
    out = replay.build_state(ev, ids[0], ids[1], home, away, t, since,
                             analyse=lambda p, tm, o: stream.analyse_stream(p, tm, o, min_conf))
    out["status"] = "ready"
    out["source"] = "video"
    out["synthetic"] = bool(man.get("synthetic"))
    out["min_confidence"] = min_conf
    out["vision"] = man.get("vision")
    out["known_limits"] = man.get("known_limits") or []
    out["calibration"] = man.get("calibration") or {}
    out["formations"] = _formations(man, home, away)
    mid = man.get("match_id")
    ids = _ids(man)
    if mid and ids and not man.get("synthetic"):
        try:   # نفس اللحظة من الأحداث المسجّلة بإيد بشر (StatsBomb) للمقارنة
            ref = replay.state_at(int(mid), ids[0], ids[1], home, away, t)
            out["reference"] = {tm: {k: ref["teams"][tm][k] for k in ("shots", "xg", "passes", "press", "corners", "fouls")}
                                for tm in (home, away)}
            frames = _frames(key, man)
            g0 = _anchor_game(man, frames[0].get("video_s") if frames else None)
            g0 = max(0.0, float(g0)) if g0 is not None else 0.0
            kept = [e for e in ev if float(e.get("confidence", 1.0)) >= min_conf]
            cfg = man.get("evaluation") or {}
            out["evaluation"] = evaluate(kept, replay._events(int(mid)), g0, t,
                                         tol=float(cfg.get("tolerance_s", 3.0)),
                                         positions=bool((man.get("calibration") or {}).get("trusted")),
                                         pos_tol_m=float((man.get("calibration") or {}).get("position_tolerance_m", 8.0)),
                                         exclude=tuple(cfg.get("exclude_types") or DEFAULT_EXCLUDE))
        except Exception as exc:  # noqa: BLE001
            out["reference_error"] = str(exc)
    out["limits"] = limits(man, ev, out.get("evaluation"), out["formations"])
    return out
