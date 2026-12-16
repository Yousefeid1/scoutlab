"""The learned half of the Arabic checking.

A character n-gram classifier trained on this project's own sentences and on
corruptions of them.  It is honest about what that means: it has seen the kind of
Arabic this generator writes, so it is good at catching damage to that Arabic and
it is not a general Arabic grammar corrector.  The numbers in models/nlp_metrics.json
are measured on sentences held out of training, per corruption type.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, make_pipeline

MODELS = Path(__file__).resolve().parent.parent.parent / "models"
_CACHE: dict = {}
_METRICS: dict | None = None
_WARNED = False
ARTIFACT = "nlp_checker.joblib"


def path() -> Path:
    """Where the fitted detector has to be for the learned half to run at all."""
    return MODELS / ARTIFACT


def available() -> bool:
    return path().exists()


def build() -> object:
    feats = FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=1, sublinear_tf=True)),
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
    ])
    return make_pipeline(
        feats,
        LogisticRegression(max_iter=3000, C=6.0, class_weight="balanced"),
    )


def load():
    """The fitted detector, or None when it is not on disk.

    Missing is loud on purpose.  A silent None would leave the app showing the
    measured precision/recall of a model that never runs, which is the one kind of
    dishonesty this project cannot ship.
    """
    global _WARNED
    if "model" in _CACHE:
        return _CACHE["model"]
    p = path()
    if not p.exists():
        if not _WARNED:
            _WARNED = True
            print(f"[nlp] WARNING: {p} is missing - the learned Arabic checker is NOT running. "
                  f"Rebuild it with: python -m scoutlab.nlp.train_checker", flush=True)
        return None
    try:
        _CACHE["model"] = joblib.load(p)
    except Exception as exc:  # noqa: BLE001
        if not _WARNED:
            _WARNED = True
            print(f"[nlp] WARNING: {p} could not be loaded ({exc}) - the learned checker is NOT running.",
                  flush=True)
        return None
    return _CACHE["model"]


def status() -> dict:
    """What the app is allowed to claim about the learned half.

    Metrics are only reported when the artifact that produces them is present;
    otherwise the block is marked unavailable with the reason and the fix.
    """
    ok = load() is not None
    m = metrics() if ok else {}
    return {
        "available": ok,
        "artifact": ARTIFACT,
        "artifact_present": path().exists(),
        "reason": None if ok else (
            f"{ARTIFACT} is not in this checkout, so the learned Arabic checker is not "
            f"running. Rebuild it with: python -m scoutlab.nlp.train_checker"),
        "threshold": m.get("threshold"),
        "metrics": m,
    }


def metrics() -> dict:
    global _METRICS
    if _METRICS is None:
        p = MODELS / "nlp_metrics.json"
        _METRICS = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _METRICS


def score(texts) -> np.ndarray | None:
    """Probability that each sentence is defective."""
    m = load()
    if m is None or len(texts) == 0:
        return None
    return m.predict_proba(list(texts))[:, 1]


def threshold() -> float:
    return float(metrics().get("threshold", 0.5))


def flag(texts, threshold: float | None = None) -> list[int]:
    p = score(texts)
    if p is None:
        return []
    t = threshold if threshold is not None else globals()["threshold"]()
    return [int(i) for i in np.flatnonzero(p >= t)]
