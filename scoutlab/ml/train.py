"""Training pipeline for the four scoutlab models.

Run it end to end:

    python -m scoutlab.ml.train              # build + train + evaluate (downloads StatsBomb)
    python -m scoutlab.ml.train --quick 40   # smoke test on 40 matches per split

It writes:
    models/*.joblib        the fitted estimators
    models/metrics.json    every number the app shows, measured on held-out matches
    models/calibration_*.png

Memory: the pass and action tables are millions of rows, so each split is
consolidated to disk once and read back as a memory map.  The box this was built
on has one gigabyte of RAM; anything that loads everything at once gets killed.
"""
from __future__ import annotations

import argparse
import gc
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import joblib
import numpy as np

from . import dataset
from . import evaluate as ev
from . import features as F
from . import models as M
from . import splits as S

ROOT = Path(__file__).resolve().parent.parent.parent
MODELS = ROOT / "models"
SEED = 0
PASS_CAP = 500_000
ACTION_CAP = 500_000


def _log(msg: str) -> None:
    print(f"[train] {msg}", flush=True)


def _strat_cap(X, y, n: int, seed: int = SEED):
    """Cap rows but keep the positive rate, so a subsample does not quietly change
    the base rate the baselines are measured against."""
    if len(y) <= n:
        return np.asarray(X), np.asarray(y)
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    pos = np.flatnonzero(y > 0.5)
    neg = np.flatnonzero(y <= 0.5)
    k_pos = max(1, int(round(n * len(pos) / len(y))))
    k_neg = max(1, n - k_pos)
    take = np.concatenate([rng.choice(pos, min(k_pos, len(pos)), replace=False),
                           rng.choice(neg, min(k_neg, len(neg)), replace=False)])
    rng.shuffle(take)
    return np.asarray(X[take]), y[take]


def _importance(model, X, y, spec, n: int = 2500, repeats: int = 3) -> list[dict]:
    from sklearn.inspection import permutation_importance
    y = np.asarray(y)
    if len(y) > n:
        rng = np.random.default_rng(SEED)
        idx = rng.choice(len(y), n, replace=False)
        X, y = np.asarray(X[idx]), y[idx]
    r = permutation_importance(model, X, y, n_repeats=repeats, random_state=SEED,
                               scoring="roc_auc" if len(np.unique(y)) == 2 else "accuracy")
    names = F.feature_names(spec)
    order = np.argsort(-r.importances_mean)
    return [{"feature": names[i], "drop_in_score": round(float(r.importances_mean[i]), 5)}
            for i in order[:12]]


# ------------------------------------------------------------------ data


def ensure_datasets(cache: Path, split_dir: Path, quick: int | None) -> dict:
    info = {}
    for name, spec in S.SPLITS.items():
        matches = dataset.split_matches(spec)
        if quick:
            matches = matches[:quick]
        if not (split_dir / name / "meta.json").exists() or quick:
            _log(f"building {name}: {len(matches)} matches")
            dataset.build(matches, cache)
            m = dataset.consolidate(cache, [x["match_id"] for x in matches], split_dir / name, name)
        else:
            m = json.loads((split_dir / name / "meta.json").read_text())
        info[name] = {"matches": m["matches"], "rows": m["rows"],
                      "competitions": dataset.describe(spec)}
    return info


# ------------------------------------------------------------------ models


def fit_shot(tr):
    _log("fitting shot model")
    model = M.hgb(F.SHOT_SPEC).fit(np.asarray(tr["shot_X"]), np.asarray(tr["shot_y"]))
    base = M.logit(["dist", "angle"]).fit(
        np.asarray(M.subset(tr["shot_X"], F.SHOT_SPEC, ["dist", "angle"])), np.asarray(tr["shot_y"]))
    return {"model": model, "base": base}


def eval_shot(m, d, name):
    y = np.asarray(d["shot_y"])
    p = m["model"].predict_proba(np.asarray(d["shot_X"]))[:, 1]
    out = ev.binary_report(y, p)
    out["auc_ci95"] = ev.bootstrap_auc(y, p)
    out["baseline_constant"] = ev.constant_baseline(y)
    pb = m["base"].predict_proba(np.asarray(M.subset(d["shot_X"], F.SHOT_SPEC, ["dist", "angle"])))[:, 1]
    out["baseline_distance_angle"] = ev.binary_report(y, pb)
    sb = np.array([row[4] for row in d["shot_meta"]], dtype=float)
    mask = ~np.isnan(sb)
    if mask.sum() > 100 and 0 < y[mask].sum() < mask.sum():
        out["statsbomb_xg_reference"] = {
            "auc": ev._safe(ev.roc_auc_score, y[mask], sb[mask]),
            "log_loss": ev._safe(ev.log_loss, y[mask], np.clip(sb[mask], 1e-6, 1 - 1e-6), labels=[0, 1]),
            "n": int(mask.sum()),
            "note": "StatsBomb's own xG on the same rows, as an external reference only. "
                    "It was never a feature and never a label of this model.",
        }
    out["reliability"] = ev.reliability_curve(y, p)
    return out


def fit_pass(tr):
    _log("fitting pass model")
    X, y = _strat_cap(tr["pass_X"], tr["pass_y"], PASS_CAP)
    model = M.hgb(F.PASS_SPEC).fit(X, y)
    cols = ["length", "start_dist_goal"]
    base = M.logit(cols).fit(np.asarray(M.subset(tr["pass_X"], F.PASS_SPEC, cols)), np.asarray(tr["pass_y"]))
    return {"model": model, "base": base, "cols": cols, "n_train": int(len(y))}


def eval_pass(m, d, name):
    y = np.asarray(d["pass_y"])
    p = m["model"].predict_proba(np.asarray(d["pass_X"]))[:, 1]
    out = ev.binary_report(y, p)
    out["auc_ci95"] = ev.bootstrap_auc(y, p)
    out["baseline_constant"] = ev.constant_baseline(y)
    pb = m["base"].predict_proba(np.asarray(M.subset(d["pass_X"], F.PASS_SPEC, m["cols"])))[:, 1]
    out["baseline_length_distance"] = ev.binary_report(y, pb)
    out["accuracy_at_0.5"] = float(((p >= 0.5) == (y > 0.5)).mean())
    out["reliability"] = ev.reliability_curve(y, p)
    return out


def fit_threat(tr):
    _log("fitting possession-threat model")
    X, y = _strat_cap(tr["action_X"], tr["action_y"], ACTION_CAP)
    model = M.hgb(F.ACTION_SPEC).fit(X, y)
    return {"model": model, "n_train": int(len(y))}


def eval_threat(m, d, name):
    y = np.asarray(d["action_y"])
    p = m["model"].predict_proba(np.asarray(d["action_X"]))[:, 1]
    out = ev.binary_report(y, p)
    out["auc_ci95"] = ev.bootstrap_auc(y, p)
    out["baseline_constant"] = ev.constant_baseline(y)
    out["precision_at_100"] = ev.ranking_report(y, p, 100)
    out["reliability"] = ev.reliability_curve(y, p)
    return out


def fit_role(tr):
    _log("fitting role classifier")
    model = M.hgb(F.PROFILE_SPEC, multiclass=True).fit(
        np.asarray(tr["profile_X"]), np.asarray(tr["profile_y"]))
    players = {row[3] for row in tr["profile_meta"]}
    return {"model": model, "train_players": players}


def eval_role(m, d, name):
    y = np.asarray(d["profile_y"])
    pred = m["model"].predict(np.asarray(d["profile_X"]))
    labels = list(range(len(F.POSITION_GROUPS)))
    out = ev.multiclass_report(y, pred, labels=labels)
    out["baseline_majority"] = ev.constant_baseline(y, kind="multi")
    unseen = np.array([row[3] not in m["train_players"] for row in d["profile_meta"]])
    if unseen.sum() > 30:
        sub = ev.multiclass_report(y[unseen], pred[unseen], labels=labels)
        sub["n"] = int(unseen.sum())
        out["unseen_players_only"] = sub
    return out


# ------------------------------------------------------------------ charts


def calibration_png(path: Path, curves: dict, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(4.2, 4.2), dpi=140)
    ax.plot([0, 1], [0, 1], "--", color="#999", lw=1, label="perfect")
    for label, c in curves.items():
        ax.plot(c["predicted"], c["observed"], marker="o", ms=3, lw=1.6, label=label)
    ax.set_xlabel("predicted probability")
    ax.set_ylabel("observed frequency")
    ax.set_title(title, fontsize=9)
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ------------------------------------------------------------------ main


def _fit(tr, fitted, report):
    table_of = {"shot_xg": "shot", "pass_completion": "pass",
                "possession_threat": "action", "player_role": "profile"}
    for key, fitter in (("shot_xg", fit_shot), ("pass_completion", fit_pass),
                        ("possession_threat", fit_threat), ("player_role", fit_role)):
        m = fitter(tr)
        joblib.dump(m, MODELS / f"{key}_bundle.joblib", compress=3)
        joblib.dump(m["model"], MODELS / f"{key}.joblib", compress=3)
        fitted[key] = m
        m["n_train"] = int(len(tr[f"{table_of[key]}_y"]))
        report[key] = {"n_train": m["n_train"]}
        _log(f"{key} fitted")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="train the scoutlab models")
    ap.add_argument("--quick", type=int, default=None, help="limit matches per split (smoke test)")
    ap.add_argument("--cache", default=str(ROOT / "models" / "dataset"))
    ap.add_argument("--splits", default=str(ROOT / "models" / "splits"))
    ap.add_argument("--fit-only", action="store_true", help="fit and save, skip evaluation")
    ap.add_argument("--reuse", action="store_true", help="load fitted bundles instead of refitting")
    args = ap.parse_args(argv)

    cache, split_dir = Path(args.cache), Path(args.splits)
    t0 = time.time()
    info = ensure_datasets(cache, split_dir, args.quick)
    _log(f"datasets ready in {time.time() - t0:.0f}s")

    MODELS.mkdir(parents=True, exist_ok=True)
    fitted, report = {}, {}
    if args.reuse:
        for key in ("shot_xg", "pass_completion", "possession_threat", "player_role"):
            fitted[key] = joblib.load(MODELS / f"{key}_bundle.joblib")
            report[key] = {"n_train": int(fitted[key].get("n_train", 0))}
        _log("loaded fitted bundles from disk")
    else:
        tr = dataset.load(split_dir / "train")
        _log(f"train: {tr['n_matches']} matches, shots={len(tr['shot_y'])}, passes={len(tr['pass_y'])}, "
             f"actions={len(tr['action_y'])}, profiles={len(tr['profile_y'])}")
        _fit(tr, fitted, report)
    if args.fit_only and not args.reuse:
        _log("fit-only: stopping after saving")
        return 0

    table_of = {"shot_xg": "shot", "pass_completion": "pass",
                "possession_threat": "action", "player_role": "profile"}
    evaluators = {"shot_xg": eval_shot, "pass_completion": eval_pass,
                  "possession_threat": eval_threat, "player_role": eval_role}
    specs = {"shot_xg": F.SHOT_SPEC, "pass_completion": F.PASS_SPEC,
             "possession_threat": F.ACTION_SPEC, "player_role": F.PROFILE_SPEC}
    tables = table_of

    for split in ("valid", "test_temporal", "test_ood"):
        d = dataset.load(split_dir / split)
        _log(f"evaluating on {split} ({d['n_matches']} matches)")
        for key, fn in evaluators.items():
            report[key][split] = fn(fitted[key], d, split)
            _log(f"  {key} {split}: auc={report[key][split].get('auc')} "
                 f"acc={report[key][split].get('accuracy')} f1={report[key][split].get('macro_f1')}")
        if split == "test_temporal":
            for key, spec in specs.items():
                t = tables[key]
                report[key]["importance"] = _importance(fitted[key]["model"], d[f"{t}_X"],
                                                        d[f"{t}_y"], spec)
                report[key]["features"] = F.feature_names(spec)
        del d
        gc.collect()

    for key, spec in specs.items():
        report[key]["features"] = F.feature_names(spec)

    # عدد صفوف التدريب: بيتحسب من جداول التقسيم نفسها، مش من قيمة محفوظة في bundle،
    # علشان الصفحة ماتعرضش صفر لموديل اتدرب فعلاً.
    rows = (info.get("train") or {}).get("rows") or {}
    table_of_row = {"shot_xg": "shot", "pass_completion": "pass",
                    "possession_threat": "action", "player_role": "profile"}
    caps = {"pass_completion": PASS_CAP, "possession_threat": ACTION_CAP}
    for key, table in table_of_row.items():
        available = int(rows.get(table, 0))
        used = min(available, caps[key]) if key in caps else available
        report[key]["n_train"] = used
        report[key]["n_train_available"] = available
        report[key]["n_train_capped"] = bool(key in caps and available > used)
    report["shot_xg"]["model"] = "HistGradientBoosting"
    report["shot_xg"]["target"] = "goal / no goal for a shot"
    report["pass_completion"]["model"] = "HistGradientBoosting"
    report["pass_completion"]["target"] = "pass completed (no outcome recorded)"
    report["possession_threat"]["model"] = "HistGradientBoosting"
    report["possession_threat"]["target"] = "the possession produces a shot within 10 seconds of this action"
    report["player_role"]["model"] = "HistGradientBoosting (multiclass)"
    report["player_role"]["target"] = "position group from a player's per-90 event profile"
    report["player_role"]["classes"] = F.POSITION_GROUPS

    calibration_png(MODELS / "calibration_shot_xg.png",
                    {"temporal test": report["shot_xg"]["test_temporal"]["reliability"],
                     "tournaments": report["shot_xg"]["test_ood"]["reliability"]},
                    "shot model calibration (held-out)")
    calibration_png(MODELS / "calibration_pass_completion.png",
                    {"temporal test": report["pass_completion"]["test_temporal"]["reliability"],
                     "tournaments": report["pass_completion"]["test_ood"]["reliability"]},
                    "pass model calibration (held-out)")

    try:
        commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                         text=True).strip()
    except Exception:  # noqa: BLE001
        commit = None

    meta = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": commit,
        "seed": SEED,
        "python": platform.python_version(),
        "sklearn": __import__("sklearn").__version__,
        "data_source": "StatsBomb open data (free, CC-BY-NC-SA)",
        "split_rule": "by match and by season; no match appears in two splits",
        "splits": info,
        "caps": {"pass_rows": PASS_CAP, "action_rows": ACTION_CAP},
    }
    payload = {"meta": meta, "models": report,
               "tables": {k: v.get("rows") for k, v in info.items()}}
    (MODELS / "metrics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    _log(f"wrote {MODELS / 'metrics.json'} in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
