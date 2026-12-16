"""قياس تباين الألوان (WCAG) وقابلية التمييز لعمى الألوان (محاكاة deuteranopia/protanopia)."""
import math


def _lin(c):
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def lum(hexs):
    h = hexs.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a, b):
    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def _rgb01(h):
    return [c / 255 for c in _rgb(h)]


def _sim(h, kind):
    """محاكاة مبسطة (Viénot 1999) لعمى الأحمر/الأخضر."""
    r, g, b = [c / 255 for c in _rgb(h)]
    if kind == "deuter":
        r2 = 0.625 * r + 0.375 * g + 0.0 * b
        g2 = 0.700 * r + 0.300 * g + 0.0 * b
        b2 = 0.0 * r + 0.300 * g + 0.700 * b
    else:  # protan
        r2 = 0.567 * r + 0.433 * g + 0.0 * b
        g2 = 0.558 * r + 0.442 * g + 0.0 * b
        b2 = 0.0 * r + 0.242 * g + 0.758 * b
    return [max(0, min(1, x)) for x in (r2, g2, b2)]


def _lab(rgb):
    def f(u):
        return u ** (1 / 3) if u > 0.008856 else 7.787 * u + 16 / 116
    def l01(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = [l01(c) for c in rgb]
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = (0.2126 * r + 0.7152 * g + 0.0722 * b)
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def delta_e(a, b):
    la, lb = _lab(_rgb01(a)), _lab(_rgb01(b))
    return round(math.sqrt(sum((x - y) ** 2 for x, y in zip(la, lb))), 1)


def delta_e_cvd(a, b, kind):
    la, lb = _lab(_sim(a, kind)), _lab(_sim(b, kind))
    return round(math.sqrt(sum((x - y) ** 2 for x, y in zip(la, lb))), 1)


BG = "#0A120F"
PANEL = "#0C1713"
PAIRS = [
    ("نص أساسي", "#E6EFE9", BG), ("نص أساسي على البانل", "#E6EFE9", PANEL),
    ("نص خفيف muted", "#9DB3A7", BG), ("نص خافت dim", "#6E8A7C", BG),
    ("إشارة ok", "#45D6A4", BG), ("تحذير warn", "#E4556B", BG),
    ("قميص فرنسا", "#1B2B5A", PANEL), ("قميص كرواتيا", "#C8102E", PANEL),
    ("فرنسا أفتح", "#3C5AA6", PANEL), ("فرنسا مقترح", "#4C6FC7", PANEL),
    ("كرواتيا أفتح", "#E2445C", PANEL), ("كرواتيا مقترح", "#E2445C", PANEL),
]
print("== WCAG contrast (AA: 4.5 نص، 3.0 عناصر كبيرة/رسومات)")
for name, fg, bg in PAIRS:
    print(f"  {name:22s} {fg} على {bg}: {contrast(fg, bg)}")

print("\n== تمييز لوني الفريقين لعمى الألوان (ΔE في Lab؛ فوق 20 واضح)")
for a, b in (("#1B2B5A", "#C8102E"), ("#3C5AA6", "#E2445C"), ("#4C6FC7", "#E2445C")):
    print(f"  {a} vs {b}: عادي {delta_e(a,b)} | deuteranopia {delta_e_cvd(a,b,'deuter')} | protanopia {delta_e_cvd(a,b,'protan')}")

print("\n== ألوان الرسومات الحالية")
for a, b in (("#5B8DEF", "#E4556B"), ("#45D6A4", "#E0B25C")):
    print(f"  {a} vs {b}: عادي {delta_e(a,b)} | deuter {delta_e_cvd(a,b,'deuter')} | protan {delta_e_cvd(a,b,'protan')}")
    print(f"     تباين مع الخلفية: {contrast(a,BG)} / {contrast(b,BG)}")
