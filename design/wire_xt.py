import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/decision.py')
s = p.read_text(encoding='utf-8')

# value function now comes from an xT grid when one is supplied
s = s.replace('''def _v(loc) -> float:
    """قيمة تقريبية للمكان: قرب من المرمى + توسط. مش xT رسمي، بديل بسيط ومعلن."""
    if not loc:
        return 0.0
    x, y = float(loc[0]), float(loc[1])
    d = math.hypot(GOAL[0] - x, GOAL[1] - y)
    centrality = 1.0 - min(1.0, abs(y - 40.0) / 40.0)
    return max(0.0, (1.0 - d / 120.0) ** 2) * (0.55 + 0.45 * centrality)''',
'''XT = None       # نموذج xT (scoutlab.xt) لو متاح؛ من غيره بنرجع لبديل مسافة معلن


def _v(loc) -> float:
    """قيمة المكان: من شبكة xT لو موجودة، وإلا بديل مسافة بسيط (ومعلن إنه بديل)."""
    if not loc:
        return 0.0
    if XT is not None:
        from . import xt as _xt
        return _xt.value(XT, loc)
    x, y = float(loc[0]), float(loc[1])
    d = math.hypot(GOAL[0] - x, GOAL[1] - y)
    centrality = 1.0 - min(1.0, abs(y - 40.0) / 40.0)
    return max(0.0, (1.0 - d / 120.0) ** 2) * (0.55 + 0.45 * centrality)''')

# playability: receiver must not be marked closely, lane must be clear
s = s.replace('''def _best_option(ev, frame) -> tuple[float, str | None]:''',
'''RECEIVER_R = 3.0          # لو أقرب خصم للزميل أقرب من كده، الاختيار مش متاح فعليًا


def _playable(ev, p, frame) -> bool:
    """هل التمريرة للزميل ده كانت متاحة فعلًا؟ (مش مقفول من خصم ملاصق، والمسار مفتوح)"""
    q = p.get("location")
    if not q:
        return False
    if _pressure(q, frame) > 0 and _nearest(q, frame) <= RECEIVER_R:
        return False
    return not _lane_blocked(ev.get("location"), q, frame)


def _nearest(loc, frame) -> float:
    best = 1e9
    for p in frame:
        if p.get("teammate") or p.get("actor"):
            continue
        q = p.get("location") or [0, 0]
        best = min(best, math.hypot(q[0] - loc[0], q[1] - loc[1]))
    return best


def _best_option(ev, frame) -> tuple[float, str | None]:''')

s = s.replace('''    for p in frame:
        if not p.get("teammate") or p.get("actor") or p.get("keeper"):
            continue
        q = p.get("location")
        if not q:
            continue
        v = _v(q) - 0.10 * _pressure(q, frame) - (0.12 if _lane_blocked(loc, q, frame) else 0.0)
        if v > best:
            best, who = v, p.get("player") or None
    return max(0.0, best), who''',
'''    for p in frame:
        if not p.get("teammate") or p.get("actor") or p.get("keeper"):
            continue
        q = p.get("location")
        if not q:
            continue
        if not _playable(ev, p, frame):
            continue
        v = _v(q)
        if v > best:
            best, who = v, p.get("player") or None
    return max(0.0, best), who''')

s = s.replace('''            best, _who = _best_option(e, frame)
            chosen = _v(end) - 0.10 * _pressure(end, frame)
            gap = max(0.0, best - chosen)''',
'''            best, _who = _best_option(e, frame)
            chosen = _v(end)
            gap = max(0.0, best - chosen)''')
p.write_text(s, encoding='utf-8')
print('decision now uses xT + playability')
