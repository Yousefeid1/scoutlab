"""Inference: the fitted models scoring a real match.

The app calls `score_match(events)` and gets back numbers it can print next to the
deterministic ones.  Everything is loaded lazily and cached: on the free tier the
whole model set is a few hundred kilobytes and scoring one match is milliseconds.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np

from . import dataset, features as F

MODELS = Path(__file__).resolve().parent.parent.parent / "models"
_CACHE: dict = {}
_METRICS: dict | None = None
_LOAD_FAILED = False


def available() -> bool:
    return (MODELS / "metrics.json").exists() and (MODELS / "shot_xg.joblib").exists()


def metrics() -> dict:
    global _METRICS
    if _METRICS is None:
        p = MODELS / "metrics.json"
        _METRICS = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _METRICS


def _model(key: str):
    global _LOAD_FAILED
    if key in _CACHE:
        return _CACHE[key]
    if _LOAD_FAILED:
        return None
    try:
        _CACHE[key] = joblib.load(MODELS / f"{key}.joblib")
        return _CACHE[key]
    except Exception:  # noqa: BLE001 - a missing model must not break the report
        _LOAD_FAILED = True
        return None


def _predict(key: str, rows: list[dict], spec):
    m = _model(key)
    if m is None or not rows:
        return None
    X = np.asarray(F.encode(rows, spec), dtype=np.float32)
    return m.predict_proba(X)


def score_match(events: list[dict]) -> dict | None:
    """Model outputs for one match: shot quality, pass difficulty, danger added, roles.

    Returns None when the model files are absent, so the report degrades to the
    deterministic engine instead of breaking.
    """
    if not available():
        return None
    # period 5 = penalty shootout: it is not part of the match the report describes
    events = [e for e in events if e.get("period", 1) <= 4]
    ctx = dataset._context(events)

    shot_rows, shot_meta = [], []
    pass_rows, pass_meta = [], []
    act_rows, act_meta, act_after = [], [], []
    for e in events:
        t = e["type"]["name"]
        c = ctx.get(e["id"], {})
        if t == "Shot":
            shot_rows.append(F.shot_row(e, c))
            shot_meta.append(e)
        elif t == "Pass":
            pass_rows.append(F.pass_row(e, c))
            pass_meta.append(e)
        if t in ("Pass", "Carry", "Dribble") and e.get("location"):
            row = F.action_row(e, c)
            act_rows.append(row)
            after = dict(row)
            if row.get("end_x") is not None:
                after.update({"x": row["end_x"], "y": row["end_y"], "dx": 0.0, "dy": 0.0,
                              "length": 0.0})
            act_after.append(after)
            act_meta.append(e)

    out: dict = {"teams": {}, "shots": [], "players": [], "match_id": None}

    p_shot = _predict("shot_xg", shot_rows, F.SHOT_SPEC)
    if p_shot is not None:
        for e, p in zip(shot_meta, p_shot[:, 1]):
            out["shots"].append({
                "team": e["team"]["name"], "player": e.get("player", {}).get("name", ""),
                "minute": e["minute"], "x": e["location"][0], "y": e["location"][1],
                "xg_model": float(p), "goal": e["shot"]["outcome"]["name"] == "Goal",
                "xg_statsbomb": e["shot"].get("statsbomb_xg"),
                "shot_type": e["shot"].get("type", {}).get("name", ""),
            })

    p_pass = _predict("pass_completion", pass_rows, F.PASS_SPEC)
    if p_pass is not None:
        for e, p in zip(pass_meta, p_pass[:, 1]):
            team = e["team"]["name"]
            d = out["teams"].setdefault(team, {})
            d.setdefault("pass_expected", 0.0)
            d.setdefault("passes", 0)
            d.setdefault("pass_completed", 0)
            d["pass_expected"] += float(p)
            d["passes"] += 1
            d["pass_completed"] += int("outcome" not in e["pass"])

    p_act = _predict("possession_threat", act_rows, F.ACTION_SPEC)
    p_after = _predict("possession_threat", act_after, F.ACTION_SPEC)
    if p_act is not None and p_after is not None:
        for e, before, after in zip(act_meta, p_act[:, 1], p_after[:, 1]):
            team = e["team"]["name"]
            player = e.get("player", {}).get("name")
            val = float(after) - float(before)
            d = out["teams"].setdefault(team, {})
            d["danger_added"] = d.get("danger_added", 0.0) + val
            pd = d.setdefault("_players", {}).setdefault(player, {"n": 0, "after": 0.0, "added": 0.0})
            pd["n"] += 1
            pd["after"] += float(after)
            pd["added"] += val

    for e in shot_meta:
        team = e["team"]["name"]
        d = out["teams"].setdefault(team, {})
        d["goals"] = d.get("goals", 0) + int(e["shot"]["outcome"]["name"] == "Goal")
        d["shots"] = d.get("shots", 0) + 1
    for s in out["shots"]:
        d = out["teams"].setdefault(s["team"], {})
        d["xg_model"] = d.get("xg_model", 0.0) + s["xg_model"]
        d["xg_statsbomb"] = d.get("xg_statsbomb", 0.0) + float(s.get("xg_statsbomb") or 0.0)

    # roles: the fitted classifier's read on every player's match profile
    minute_end = max((F._t(e) for e in events), default=0.0) / 60.0
    role_model = _model("player_role")
    if role_model is not None:
        for team in {e["team"]["name"] for e in events}:
            team_ev = [e for e in events if e["team"]["name"] == team]
            rows = F.profile_rows(team_ev, minute_end)
            if not rows:
                continue
            X = np.asarray(F.encode(rows, F.PROFILE_SPEC), dtype=np.float32)
            proba = role_model.predict_proba(X)
            classes = F.POSITION_GROUPS
            for r, pr in zip(rows, proba):
                top = int(np.argmax(pr))
                out["players"].append({
                    "team": team, "player": r["player"], "role_true": r["position"],
                    "role_pred": classes[top], "role_confidence": float(pr[top]),
                    "touches": r["touches"],
                })
                d = out["teams"][team]
                d["_players"].setdefault(r["player"], {"n": 0, "after": 0.0, "added": 0.0})

    for team, d in out["teams"].items():
        players = d.pop("_players", {})
        out["players"] = [p for p in out["players"]]
        d["danger_by_player"] = sorted(
            ((nm, v["after"] / v["n"] if v["n"] else 0.0) for nm, v in players.items()),
            key=lambda kv: -kv[1])
        if d.get("passes"):
            d["pass_completion"] = d.get("pass_completed", 0) / d["passes"]
            d["pass_expected_rate"] = d["pass_expected"] / d["passes"]
            d["pass_over_expected"] = d["pass_completion"] - d["pass_expected_rate"]
        if d.get("shots"):
            d["xg_per_shot"] = d["xg_model"] / d["shots"]
        acts = sum(v["n"] for v in players.values())
        if acts:
            d["danger_mean"] = sum(v["after"] for v in players.values()) / acts
    out["metrics"] = metrics()
    return out


def attach(sc, events: list[dict]) -> dict | None:
    """Score the match behind a Scout object and stash it on sc.ml for the report."""
    try:
        res = score_match(events)
    except Exception:  # noqa: BLE001 - the report must render even if the model cannot
        res = None
    if res is not None:
        sc.ml = res
    return res
