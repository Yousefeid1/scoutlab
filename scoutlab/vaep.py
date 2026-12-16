# -*- coding: utf-8 -*-
"""قيمة الاختيار بنمط VAEP: احتمال إتمام التمريرة × قيمة الوصول − احتمال فقدها × قيمة ما يُخسر.

- احتمال الإتمام: logistic regression بميزات من الـ freeze frame (مسافة، المسار مقفول ولا لأ،
  ضغط على المستلم، الزاوية للمرمى، جوّه المنطقة ولا لأ). بيتدرّب على مباريات تدريب فقط،
  والتقييم على مباراة محجوزة (out of sample) — الأرقام اللي بتتطبع هي أرقام المحجوز.
- قيمة الوصول: شبكة xT (scoutlab.xt).
- قيمة الفقد: xT للنقطة المعكوسة (نفس المكان من ناحية الخصم). تقريب معلن.
"""
from __future__ import annotations

import math

from . import xt as xtmod

FEATS = ("dist", "lane", "recv_press", "angle", "in_box")


def _nearest(loc, frame, skip_actor=True):
    best = 1e9
    for p in frame:
        if p.get("teammate") or (skip_actor and p.get("actor")):
            continue
        q = p.get("location") or [0, 0]
        best = min(best, math.hypot(q[0] - loc[0], q[1] - loc[1]))
    return best if best < 1e8 else 40.0


def lane_blocked(a, b, frame, r=2.5):
    if not a or not b:
        return 0.0
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return 0.0
    for p in frame:
        if p.get("teammate") or p.get("actor"):
            continue
        q = p.get("location") or [0, 0]
        t = max(0.0, min(1.0, ((q[0] - ax) * dx + (q[1] - ay) * dy) / L2))
        px, py = ax + t * dx, ay + t * dy
        if math.hypot(q[0] - px, q[1] - py) <= r:
            return 1.0
    return 0.0


def features(a, b, frame) -> list[float]:
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    ang = math.degrees(math.atan2(abs(40.0 - b[1]), max(1e-6, 120.0 - b[0])))
    return [d / 40.0, lane_blocked(a, b, frame), min(1.0, _nearest(b, frame) / 20.0),
            ang / 90.0, 1.0 if (b[0] >= 102 and 18 <= b[1] <= 62) else 0.0]


def _sigmoid(z):
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def fit(rows: list[tuple[list[float], int]], epochs: int = 400, lr: float = 0.5) -> dict:
    w = [0.0] * (len(FEATS) + 1)
    n = len(rows) or 1
    for _ in range(epochs):
        g = [0.0] * len(w)
        for x, y in rows:
            z = w[0] + sum(wi * xi for wi, xi in zip(w[1:], x))
            e = _sigmoid(z) - y
            g[0] += e
            for i, xi in enumerate(x):
                g[i + 1] += e * xi
        for i in range(len(w)):
            w[i] -= lr * g[i] / n
    return {"w": w, "n": len(rows)}


def predict(model: dict, x: list[float]) -> float:
    w = model["w"]
    return _sigmoid(w[0] + sum(wi * xi for wi, xi in zip(w[1:], x)))


def evaluate(model: dict, rows: list[tuple[list[float], int]]) -> dict:
    ps = [(predict(model, x), y) for x, y in rows]
    brier = sum((p - y) ** 2 for p, y in ps) / (len(ps) or 1)
    # AUC بالرتب
    order = sorted(range(len(ps)), key=lambda i: ps[i][0])
    ranks = [0.0] * len(ps)
    for r, i in enumerate(order, 1):
        ranks[i] = r
    pos = [ranks[i] for i, (_, y) in enumerate(ps) if y == 1]
    neg = [ranks[i] for i, (_, y) in enumerate(ps) if y == 0]
    auc = None
    if pos and neg:
        auc = (sum(pos) - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))
    # معايرة بعشيرات
    dec = []
    for k in range(10):
        chunk = [p for p, _ in ps if k / 10 <= p < (k + 1) / 10]
        yy = [y for p, y in ps if k / 10 <= p < (k + 1) / 10]
        if yy:
            dec.append({"bin": f"{k/10:.1f}-{(k+1)/10:.1f}", "n": len(yy),
                        "pred": round(sum(chunk) / len(chunk), 3), "obs": round(sum(yy) / len(yy), 3)})
    return {"n": len(ps), "brier": round(brier, 4), "auc": round(auc, 4) if auc else None,
            "base_rate": round(sum(y for _, y in ps) / (len(ps) or 1), 4), "calibration": dec}


def option_value(model, xt_model, a, b, frame) -> float:
    p = predict(model, features(a, b, frame))
    gain = xtmod.value(xt_model, b)
    loss = xtmod.value(xt_model, [120.0 - b[0], 80.0 - b[1]])
    return p * gain - (1.0 - p) * loss
