"""Dataset builder: StatsBomb events -> cached per-match feature files.

The build is resumable: one .npz per match, written once and reused.  A full
rebuild from an empty cache is the documented reproduction command, so the
numbers in the model card can be checked by anyone with the repo and a network
connection.
"""
from __future__ import annotations

import bisect
import json
from pathlib import Path

import numpy as np

from .. import data
from . import features as F

SHOT_HORIZON = 10.0      # seconds: "did this possession produce a shot soon after?"


def _events(match_id: int) -> list[dict]:
    return data.events(match_id)


def _context(events: list[dict]) -> dict[str, dict]:
    """Per-event context: possession clock, pass count, and the pass that keyed a shot."""
    by_id = {e["id"]: e for e in events}
    ctx: dict[str, dict] = {}
    cur_key = None
    poss_start = 0.0
    passes = 0
    last_poss = None
    for e in events:
        t = F._t(e)
        poss = (e.get("possession"), e.get("possession_team", {}).get("name"))
        if poss != last_poss:
            last_poss = poss
            poss_start = t
            passes = 0
            cur_key = None
        c = {"poss_time": t - poss_start, "poss_passes": passes}
        if e["type"]["name"] == "Pass":
            cur_key = e
            passes += 1
        elif e["type"]["name"] == "Shot" and e["shot"].get("key_pass_id"):
            c["key_pass"] = by_id.get(e["shot"]["key_pass_id"]) or cur_key
        elif e["type"]["name"] == "Shot":
            c["key_pass"] = cur_key
        ctx[e["id"]] = c
    return ctx


def _shot_times(events: list[dict]) -> dict:
    out: dict = {}
    for e in events:
        if e["type"]["name"] == "Shot":
            key = (e.get("possession"), e["team"]["name"])
            out.setdefault(key, []).append(F._t(e))
    for v in out.values():
        v.sort()
    return out


def extract_match(match: dict) -> dict:
    """All four training tables for one match, plus the metadata each row needs."""
    events = _events(match["match_id"])
    events = [e for e in events if e["period"] <= 5]
    ctx = _context(events)
    shots_by_poss = _shot_times(events)
    minute_end = max((F._t(e) for e in events), default=0.0) / 60.0
    home, away = data.home_away(match)

    shot_rows, shot_y, shot_meta = [], [], []
    pass_rows, pass_y, pass_meta = [], [], []
    act_rows, act_y, act_meta = [], [], []

    for e in events:
        t = e["type"]["name"]
        c = ctx.get(e["id"], {})
        if t == "Shot":
            s = e["shot"]
            shot_rows.append(F.shot_row(e, c))
            shot_y.append(1.0 if s["outcome"]["name"] == "Goal" else 0.0)
            shot_meta.append((match["match_id"], e["team"]["name"], e.get("player", {}).get("name", ""),
                              float(e["minute"]), float(s.get("statsbomb_xg", float("nan"))),
                              float(e["location"][0]), float(e["location"][1]),
                              s.get("type", {}).get("name", "")))
        elif t == "Pass":
            p = e["pass"]
            pass_rows.append(F.pass_row(e, c))
            pass_y.append(0.0 if "outcome" in p else 1.0)
            pass_meta.append((match["match_id"], e["team"]["name"], e.get("player", {}).get("name", ""),
                              float(e["minute"])))
        if t in ("Pass", "Carry", "Dribble") and e.get("location"):
            times = shots_by_poss.get((e.get("possession"), e["team"]["name"]), [])
            i = bisect.bisect_left(times, F._t(e))
            hit = 1.0 if (i < len(times) and times[i] - F._t(e) <= SHOT_HORIZON) else 0.0
            act_rows.append(F.action_row(e, c))
            act_y.append(hit)
            act_meta.append((match["match_id"], e["team"]["name"], e.get("player", {}).get("name", ""),
                             float(e["minute"]), float(e["location"][0]), float(e["location"][1])))

    prof_rows = []
    for team in (home, away):
        team_ev = [e for e in events if e["team"]["name"] == team]
        for r in F.profile_rows(team_ev, minute_end):
            r["match_id"] = match["match_id"]
            r["team"] = team
            prof_rows.append(r)

    return {"shot": (shot_rows, shot_y, shot_meta),
            "pass": (pass_rows, pass_y, pass_meta),
            "action": (act_rows, act_y, act_meta),
            "profile": prof_rows}


def _pack(path: Path, ex: dict) -> None:
    spec = {"shot": F.SHOT_SPEC, "pass": F.PASS_SPEC, "action": F.ACTION_SPEC}
    out = {}
    for name in ("shot", "pass", "action"):
        rows, y, meta = ex[name]
        out[f"{name}_X"] = np.asarray(F.encode(rows, spec[name]), dtype=np.float32)
        out[f"{name}_y"] = np.asarray(y, dtype=np.float32)
        out[f"{name}_meta"] = np.asarray(meta, dtype=object)
    prof = ex["profile"]
    out["profile_X"] = np.asarray(F.encode(prof, F.PROFILE_SPEC), dtype=np.float32)
    out["profile_y"] = np.asarray([F.POSITION_GROUPS.index(r["position"]) for r in prof], dtype=np.int16)
    out["profile_meta"] = np.asarray([(r["match_id"], r["team"], r["player"], r["player_id"], r["touches"])
                                      for r in prof], dtype=object)
    np.savez_compressed(path, **out)


def build(matches: list[dict], out_dir: Path, verbose: bool = True) -> dict:
    """Build every match that is not cached yet.  Returns a small summary."""
    out_dir.mkdir(parents=True, exist_ok=True)
    made = skipped = 0
    pending = [m for m in matches if not (out_dir / f"{m['match_id']}.npz").exists()]
    for i in range(0, len(pending), 40):
        data.prefetch([m["match_id"] for m in pending[i:i + 40]], workers=12)
    for i, m in enumerate(matches, 1):
        p = out_dir / f"{m['match_id']}.npz"
        if p.exists():
            skipped += 1
            continue
        try:
            _pack(p, extract_match(m))
            made += 1
        except Exception as exc:  # noqa: BLE001 - one bad match must not kill a 1700-match build
            print(f"  skip {m['match_id']}: {exc}")
        if verbose and i % 50 == 0:
            print(f"  {i}/{len(matches)} built={made} cached={skipped}", flush=True)
    return {"built": made, "cached": skipped}


TABLES = {"shot": F.SHOT_SPEC, "pass": F.PASS_SPEC, "action": F.ACTION_SPEC,
          "profile": F.PROFILE_SPEC}
KEYS = tuple(TABLES)


def consolidate(cache: Path, match_ids, out_dir: Path, name: str = "") -> dict:
    """Merge the per-match files into one memory-mapped table per model.

    Written to disk as .npy and read back with mmap, because the whole point is to
    train a 1.5M-row pass model on a box with one gigabyte of RAM: the arrays must
    never all be resident at once.
    """
    ids = [mid for mid in match_ids if (cache / f"{mid}.npz").exists()]
    out_dir.mkdir(parents=True, exist_ok=True)
    dims = {k: len(spec) for k, spec in TABLES.items()}
    counts = {k: 0 for k in KEYS}
    for mid in ids:
        with np.load(cache / f"{mid}.npz", allow_pickle=True) as z:
            for k in KEYS:
                counts[k] += len(z[f"{k}_y"])
    for k in KEYS:
        n = counts[k]
        X = np.lib.format.open_memmap(out_dir / f"{k}_X.npy", mode="w+", dtype=np.float32,
                                      shape=(n, dims[k]))
        y = np.lib.format.open_memmap(out_dir / f"{k}_y.npy", mode="w+", dtype=np.float32,
                                      shape=(n,))
        meta = np.empty(n, dtype=object)
        pos = 0
        for mid in ids:
            with np.load(cache / f"{mid}.npz", allow_pickle=True) as z:
                m = len(z[f"{k}_y"])
                if m == 0:
                    continue
                X[pos:pos + m] = z[f"{k}_X"]
                y[pos:pos + m] = z[f"{k}_y"]
                for i, row in enumerate(z[f"{k}_meta"]):
                    meta[pos + i] = tuple(row)
                pos += m
        X.flush(); y.flush()
        del X, y
        np.save(out_dir / f"{k}_meta.npy", meta, allow_pickle=True)
    meta_out = {"name": name, "matches": len(ids),
                "rows": {k: int(counts[k]) for k in KEYS},
                "ids": ids}
    (out_dir / "meta.json").write_text(json.dumps(meta_out), encoding="utf-8")
    return meta_out


def load(out_dir: Path) -> dict:
    """Read a consolidated split back as memory maps (no big RAM footprint)."""
    out = {}
    for k in KEYS:
        out[f"{k}_X"] = np.load(out_dir / f"{k}_X.npy", mmap_mode="r")
        out[f"{k}_y"] = np.load(out_dir / f"{k}_y.npy", mmap_mode="r")
        out[f"{k}_meta"] = np.load(out_dir / f"{k}_meta.npy", allow_pickle=True)
    info = json.loads((out_dir / "meta.json").read_text())
    out["n_matches"] = info["matches"]
    return out


def split_matches(spec) -> list[dict]:
    """spec = [(competition_id, season_id), ...] -> match dicts."""
    ms: list[dict] = []
    for cid, sid in spec:
        ms.extend(data.matches(cid, sid))
    return ms


def describe(spec) -> list[dict]:
    out = []
    for cid, sid in spec:
        info = next((c for c in data.competitions()
                     if c["competition_id"] == cid and c["season_id"] == sid), None)
        ms = data.matches(cid, sid)
        out.append({"competition": info["competition_name"] if info else str(cid),
                    "season": info["season_name"] if info else str(sid),
                    "matches": len(ms), "competition_id": cid, "season_id": sid})
    return out
