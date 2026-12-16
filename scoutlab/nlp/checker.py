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
    if "model" in _CACHE:
        return _CACHE["model"]
    p = MODELS / "nlp_checker.joblib"
    if not p.exists():
        return None
    _CACHE["model"] = joblib.load(p)
    return _CACHE["model"]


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
