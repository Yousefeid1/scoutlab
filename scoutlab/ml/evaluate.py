"""Scoring helpers used by the training pipeline and by the model card.

Every number the app displays comes from here, computed once on held-out matches
and written to models/metrics.json.  Nothing is recomputed per request.
"""
from __future__ import annotations

import numpy as np

from sklearn.metrics import (accuracy_score, brier_score_loss, f1_score, log_loss,
                             roc_auc_score)


def _safe(fn, *a, **kw):
    try:
        return float(fn(*a, **kw))
    except Exception:  # noqa: BLE001 - a degenerate slice must not crash the build
        return None


def binary_report(y, p, name: str = "") -> dict:
    y = np.asarray(y, dtype=float)
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    out = {
        "n": int(len(y)),
        "positives": int(y.sum()),
        "positive_rate": float(y.mean()) if len(y) else None,
        "auc": _safe(roc_auc_score, y, p) if 0 < y.sum() < len(y) else None,
        "log_loss": _safe(log_loss, y, p, labels=[0, 1]),
        "brier": _safe(brier_score_loss, y, p),
        "mean_prediction": float(p.mean()),
    }
    out["ece"] = expected_calibration_error(y, p)
    return out


def expected_calibration_error(y, p, bins: int = 10) -> float | None:
    """Gap between predicted probability and observed frequency, weighted by bin size."""
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    if len(y) == 0:
        return None
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = 0.0
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= edges[i + 1])
        if m.sum() == 0:
            continue
        total += m.sum() * abs(y[m].mean() - p[m].mean())
    return float(total / len(y))


def reliability_curve(y, p, bins: int = 10) -> dict:
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    xs, ys, ns = [], [], []
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= edges[i + 1])
        if m.sum() == 0:
            continue
        xs.append(float(p[m].mean()))
        ys.append(float(y[m].mean()))
        ns.append(int(m.sum()))
    return {"predicted": xs, "observed": ys, "n": ns}


def bootstrap_auc(y, p, n_boot: int = 200, seed: int = 7) -> tuple:
    """95% interval for AUC, resampling matches' worth of rows would be ideal but
    row-level bootstrapping is stated as such in the card: it understates the
    uncertainty that comes from having only one competition in the test set."""
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        yy = y[idx]
        if 0 < yy.sum() < len(yy):
            vals.append(roc_auc_score(yy, p[idx]))
    if not vals:
        return (None, None)
    return (float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5)))


def constant_baseline(y, kind: str = "binary") -> dict:
    """The model has to beat 'always predict the base rate' - the honest floor."""
    y = np.asarray(y, dtype=float)
    if kind == "binary":
        p = np.full(len(y), y.mean())
        return {"model": "constant base rate", "positive_rate": float(y.mean()),
                "auc": 0.5 if 0 < y.sum() < len(y) else None,
                "log_loss": _safe(log_loss, y, p, labels=[0, 1]),
                "brier": _safe(brier_score_loss, y, p),
                "accuracy": float(max(y.mean(), 1 - y.mean()))}
    # multiclass constant
    counts = np.bincount(y.astype(int))
    top = counts.argmax()
    return {"model": "majority class", "class": int(top),
            "accuracy": float(counts.max() / counts.sum()),
            "macro_f1": _safe(f1_score, y, np.full(len(y), top), average="macro")}


def multiclass_report(y, p_pred, labels=None) -> dict:
    y = np.asarray(y)
    pred = np.asarray(p_pred)
    return {
        "n": int(len(y)),
        "accuracy": _safe(accuracy_score, y, pred),
        "macro_f1": _safe(f1_score, y, pred, average="macro"),
        "weighted_f1": _safe(f1_score, y, pred, average="weighted"),
        "per_class_f1": [float(v) for v in f1_score(y, pred, average=None, labels=labels)],
    }


def ranking_report(y, score, k: int = 100) -> dict:
    """Precision@k for 'who were the most dangerous actions' style lists."""
    y = np.asarray(y, dtype=float)
    s = np.asarray(score, dtype=float)
    idx = np.argsort(-s)[:k]
    return {"k": k, "precision_at_k": float(y[idx].mean()), "base_rate": float(y.mean())}
