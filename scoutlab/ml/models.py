"""The estimators.  Small on purpose: the app has to load and run them on a free
tier with one worker and no GPU, so the heavy option (a deep net) would buy a
point of AUC and cost a deployment that no longer boots.
"""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import features as F


def hgb(spec, multiclass: bool = False, seed: int = 0) -> HistGradientBoostingClassifier:
    """Gradient boosting that handles NaN and categorical codes natively, which is
    what lets one model cover matches with freeze frames and matches without."""
    return HistGradientBoostingClassifier(
        max_iter=400,
        learning_rate=0.06,
        max_leaf_nodes=31,
        min_samples_leaf=40,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.12,
        n_iter_no_change=25,
        random_state=seed,
        categorical_features=F.cat_indices(spec),
    )


def logit(cols: list[str]) -> object:
    """Small linear model used as a feature-poor baseline (distance only, etc.)."""
    return make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        LogisticRegression(max_iter=2000, C=1.0),
    )


def subset(X, spec, cols: list[str]) -> np.ndarray:
    names = F.feature_names(spec)
    idx = [names.index(c) for c in cols]
    return X[:, idx]
