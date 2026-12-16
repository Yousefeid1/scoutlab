"""رسومات matplotlib بنص عربي (reshaper + bidi). كل رسمة بتحمل معلومة مش زينة."""
from __future__ import annotations

import io
import logging
from pathlib import Path

import matplotlib

PANEL, LINE, TX, DIM = "#0C1713", "#1B2C25", "#E6EFE9", "#9DB3A7"
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle

from . import arabic_text
from .metrics import CH3, CH5

log = logging.getLogger(__name__)

# ملفات الخط بتاعة الرسومات. المسار بيتحسب من مكان الباكدج، وبنفحصه فعلًا
# بدل ما نسيب matplotlib يختار خط تاني في صمت (ده اللي بيطلع عربي مفكك ومقلوب).
_HERE = Path(__file__).resolve().parent
FONT_CANDIDATES = [
    _HERE.parent / "assets" / "fonts",          # جذر المستودع (الوضع العادي)
    _HERE / "assets" / "fonts",                 # لو الخط اتنسخ جوه الباكدج
    Path.cwd() / "assets" / "fonts",
    Path.cwd().parent / "assets" / "fonts",
]
FONT_NAMES = ("NotoSansArabic-Regular.ttf", "NotoSansArabic-Bold.ttf")


def _find_font_dir() -> tuple[Path | None, list[str]]:
    tried = []
    for d in FONT_CANDIDATES:
        tried.append(str(d))
        if all((d / f).exists() for f in FONT_NAMES):
            return d, tried
    return None, tried


def _covers_arabic_forms(font_path: str) -> bool:
    """هل الخط فيه أشكال العرض العربية (Presentation Forms-B)؟ من غيرها الحروف بتطلع مفككة."""
    try:
        from matplotlib.ft2font import FT2Font
        face = FT2Font(font_path)
        cmap = face.get_charmap()
        return all(cp in cmap for cp in (0xFEA1, 0xFEDF, 0xFEE2, 0xFEFB - 6))
    except Exception:  # noqa: BLE001
        return False


def _setup_font() -> dict:
    d, tried = _find_font_dir()
    status = {"font_dir": str(d) if d else None, "tried": tried, "family": None,
              "resolved_file": None, "ok": False, "reason": None}
    if d is None:
        status["reason"] = "ملفات Noto Sans Arabic مش موجودة في أي مسار متوقع"
    else:
        for f in FONT_NAMES:
            font_manager.fontManager.addfont(str(d / f))
        family = FontProperties(fname=str(d / FONT_NAMES[0])).get_name()
        resolved = font_manager.findfont(FontProperties(family=family), fallback_to_default=False)
        status.update(family=family, resolved_file=str(resolved))
        if Path(resolved).resolve() != (d / FONT_NAMES[0]).resolve():
            status["name_resolution_note"] = f"حلّ الاسم لملف تاني: {resolved}"
        if not _covers_arabic_forms(str(d / FONT_NAMES[0])):
            status["reason"] = "الخط مفيهوش أشكال العرض العربية"
        else:
            status["ok"] = True
    shaping_ok, shaping_note = arabic_text.selfcheck()
    status["shaping_ok"] = shaping_ok
    status["shaping_note"] = shaping_note
    if not shaping_ok:
        raise RuntimeError("تشكيل الحروف العربية مش شغال: " + shaping_note)
    if not status["ok"]:
        log.error("خط الرسومات مش مضبوط: %s (المسارات اللي اتجربت: %s)", status["reason"], ", ".join(tried))
    if status.get("family"):
        plt.rcParams["font.family"] = [status["family"], "DejaVu Sans"]
    return status


FONT_STATUS = _setup_font()
# بنربط الخط بالملف نفسه (مش باسم العائلة) ونحطه على كل نص قبل الحفظ،
# علشان مفيش احتمال إن matplotlib يختار خط تاني في صمت.
FONT_PROP = None
if FONT_STATUS.get("font_dir"):
    FONT_PROP = FontProperties(fname=str(Path(FONT_STATUS["font_dir"]) / FONT_NAMES[0]))
    FONT_STATUS["bound_by_file"] = str(FONT_PROP.get_file())
plt.rcParams.update({"axes.unicode_minus": False,
    "figure.facecolor": PANEL, "axes.facecolor": PANEL, "savefig.facecolor": PANEL,
    "text.color": TX, "axes.labelcolor": TX, "xtick.color": DIM, "ytick.color": DIM,
    "axes.edgecolor": LINE, "grid.color": LINE,
                     "font.size": 9})
NAVY, RED, GREY, GREEN, GOLD = "#5B8DEF", "#E4556B", "#6E8A7C", "#45D6A4", "#E0B25C"

# بصمة بتتغير مع أي تعديل في كود الرسومات أو الخطوط؛ بتدخل في مفتاح كاش التقارير
# علشان تقرير قديم متولّد برسومات مكسورة مايتخدّمش بعد الإصلاح.
BUILD_TAG = "%s-%s" % (
    abs(hash(Path(__file__).read_text(encoding="utf-8"))),
    abs(hash((Path(__file__).with_name("arabic_text.py").read_text(encoding="utf-8"),
              FONT_STATUS.get("resolved_file")))))


def _library_check() -> dict:
    """المكتبات الخارجية بقت مش مستخدمة في الرسم. بنسجّل وجودها للمعلومة بس."""
    out: dict = {"arabic_reshaper": None, "python_bidi": None, "used_for_rendering": False}
    for key, mod in (("arabic_reshaper", "arabic_reshaper"), ("python_bidi", "bidi")):
        try:
            m = __import__(mod)
            out[key] = getattr(m, "__version__", "installed")
        except Exception as e:  # noqa: BLE001
            out[key] = f"missing: {type(e).__name__}"
    return out


def _render_text(text: str, fontsize: int = 22, figsize=(4.0, 1.0)) -> "np.ndarray":
    """يرسم نص على خلفية بيضا ويرجّع مصفوفة البكسل (بدون PIL)."""
    fig = plt.figure(figsize=figsize, dpi=100)
    fig.patch.set_facecolor("#FFFFFF")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor("#FFFFFF")
    ax.axis("off")
    ax.text(0.5, 0.5, text, ha="center", va="center", fontsize=fontsize,
            color="#000000", fontproperties=FONT_PROP)
    fig.canvas.draw()
    arr = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()
    plt.close(fig)
    return arr


def _ink(arr: "np.ndarray") -> "np.ndarray":
    return arr.mean(axis=2) < 128


def _ink_box(mask: "np.ndarray"):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    return xs.min(), xs.max(), ys.min(), ys.max()


def _col_height(mask: "np.ndarray", col: int, pad: int = 2) -> int:
    seg = mask[:, max(0, col - pad): col + pad + 1]
    ys = np.where(seg.any(axis=1))[0]
    return int(ys.max() - ys.min() + 1) if len(ys) else 0


def pixel_check() -> dict:
    """يفحص الصورة المرسومة نفسها، مش النص الداخل.

    كل الفحوص دي بتفشل لو التشكيل أو الترتيب البصري مش شغالين على الجهاز ده:
    - order: ألف طويل قبل باء قصيرة -> المفروض الباء تطلع على الشمال (حبر أقل طولًا)
    - join: حرفين متصلين لازم يكونوا أضيق من ضعف الحرف الواحد (لو الخط بيرسم معزول بس)
    - differ: النص المرتّب لازم يختلف عن النص المنسّق غير المرتّب (لو الاتنين زي بعض، مفيش ترتيب)
    """
    res: dict = {"ok": False, "order": None, "join": None, "differ": None}
    try:
        # 1) الترتيب: «اااااااب» المفروض تترسم والباء على الشمال (أقصر من الألف)
        m = _ink(_render_text(ar("اااااااب")))
        box = _ink_box(m)
        if box is None:
            res["reason"] = "مفيش حبر في الرسمة"
            return res
        x0, x1 = box[0], box[1]
        left_h = _col_height(m, x0 + 1)
        right_h = _col_height(m, x1 - 1)
        res["order"] = {"left_height": int(left_h), "right_height": int(right_h),
                        "ok": bool(0 < left_h < right_h * 0.8)}
        # 2) الوصل: حرفين متصلين أضيق من ضعف الواحد
        one = _ink_box(_ink(_render_text(ar("ب"))))
        two = _ink_box(_ink(_render_text(ar("بب"))))
        if one and two:
            w1, w2 = one[1] - one[0] + 1, two[1] - two[0] + 1
            res["join"] = {"one_px": int(w1), "two_px": int(w2),
                           "ratio": round(float(w2) / float(w1), 2),
                           "ok": bool(float(w2) / float(w1) < 1.85)}
        # 3) الترتيب البصري لازم يغيّر النص فعلًا
        s = "خسارة 41"
        a = _ink(_render_text(ar(s)))
        b = _ink(_render_text(arabic_text.shape(s)))
        h = min(a.shape[0], b.shape[0]); w = min(a.shape[1], b.shape[1])
        diff = float(np.abs(a[:h, :w].astype(float) - b[:h, :w].astype(float)).mean())
        res["differ"] = {"mean_abs_diff": round(diff, 4), "ok": bool(diff > 0.002)}
    except Exception as e:  # noqa: BLE001
        res["reason"] = f"{type(e).__name__}: {e}"
        return res
    res["ok"] = all(bool((res.get(k) or {}).get("ok")) for k in ("order", "join", "differ"))
    return res


def diagnostics() -> dict:
    """حالة الخط والتشكيل، بتتعرض في /health/charts علشان أي عطل يبان من غير لوجات."""
    pix = pixel_check()
    return {"build_tag": BUILD_TAG, **FONT_STATUS, "library": _library_check(),
            "pixels": pix, "pixel_ok": pix["ok"], "ok_all": bool(FONT_STATUS.get("ok")) and pix["ok"]}


def gaussian_filter(H, sigma=1.0):
    r = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    H = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, H)
    return np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 1, H)


def ar(s: str) -> str:
    """نص جاهز للرسم: تشكيل داخلي (بدون مكتبات) + ترتيب بصري."""
    return arabic_text.visual(str(s))


def probe_png() -> bytes:
    """رسمة تحقيق صغيرة: لو العربي فيها متصل وسليم، فخط الرسومات والتشكيل شغالين على الجهاز ده."""
    fig, ax = plt.subplots(figsize=(6.4, 1.9))
    ax.text(0.5, 0.74, ar("اختبار الخط: خسارة من غير تسديدة (129)"), ha="center", va="center", fontsize=13)
    ax.text(0.5, 0.40, ar("إيه اللي سبق الضغطة؟ (trigger)"), ha="center", va="center", fontsize=11)
    ax.text(0.5, 0.10, ar("الضغط العالي — الـ half-spaces — 12.5%"), ha="center", va="center", fontsize=10)
    ax.axis("off")
    return _png(fig)


def pitch(ax, half=False, line="#2E4A40"):
    x0 = 60 if half else 0
    ax.set_xlim(x0, 120)
    ax.set_ylim(80, 0)     # y=0 فوق = يسار المهاجم
    ax.set_aspect("equal")
    ax.axis("off")
    kw = dict(fill=False, ec=line, lw=1)
    ax.add_patch(Rectangle((0, 0), 120, 80, **kw))
    ax.plot([60, 60], [0, 80], color=line, lw=1)
    for sx in (0, 102):
        ax.add_patch(Rectangle((sx, 18), 18, 44, **kw))
    for sx in (0, 114):
        ax.add_patch(Rectangle((sx, 30), 6, 20, **kw))
    ax.add_patch(plt.Circle((60, 40), 10, **kw))
    return ax


def _bind_font(fig) -> None:
    """يحط خط الرسومات بالملف على كل نص في الرسمة (عنوان، محور، تيك، legend، تعليق)."""
    if FONT_PROP is None:
        return
    def fix(t):
        fp = FONT_PROP.copy()
        fp.set_size(t.get_fontsize())
        t.set_fontproperties(fp)
    for ax in fig.axes:
        for t in list(ax.texts) + [ax.title, ax.xaxis.label, ax.yaxis.label]:
            fix(t)
        for t in ax.get_xticklabels() + ax.get_yticklabels():
            fix(t)
        leg = ax.get_legend()
        if leg is not None:
            for t in leg.get_texts():
                fix(t)
    for t in fig.texts:
        fix(t)


def _png(fig) -> bytes:
    # خطوط المرجع (متوسط البطولة وغيره) تحت النص، وكل رقم فوق خلفية سادة تقطع الخط
    # علشان الأرقام متبقاش مقطوعة بخط متقطّع في صفحة كل هدفها إن الأرقام تتقرا.
    for ax in fig.axes:
        for ln in ax.lines:
            if ln.get_linestyle() in ('--', ':', '-.'):
                ln.set_zorder(1)
        for t in ax.texts:
            if t.get_bbox_patch() is None:
                t.set_bbox(dict(facecolor=PANEL, edgecolor='none', pad=1.2, alpha=1.0))
            t.set_zorder(6)
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=190, bbox_inches="tight", facecolor=PANEL)
    plt.close(fig)
    return b.getvalue()


def arrow_attack(ax, y=-4):
    ax.annotate("", xy=(112, y), xytext=(70, y), arrowprops=dict(arrowstyle="->", color=GREY))
    ax.text(91, y - 2.2, ar("اتجاه الهجوم"), ha="center", va="bottom", color=GREY, fontsize=8)


def chart_percentiles(derived, stats, keys, labels) -> bytes:
    from .findings import rank_of
    rows = []
    for k in keys:
        if k in stats:
            r, nt = rank_of(stats, k, derived["_team"])
            rows.append((labels[k], (nt - r) / (nt - 1) * 100, derived[k], k))
    fig, ax = plt.subplots(figsize=(7.2, 0.46 * len(rows) + 2.0))
    for i, (lab, pc, val, k) in enumerate(rows):
        ax.barh(i, pc, color=NAVY if pc >= 50 else GREY, height=0.58)
        # المئين دايمًا بره نهاية العمود بنفس المكان، والقيمة الخام بعده: القارئ بيقرأ الاتنين بنفس الترتيب في كل سطر.
        ax.text(pc + 1.5, i, f"{pc:.0f}", va="center", ha="left", fontsize=8.5,
                color="#9DB3A7", fontweight="bold", clip_on=False, zorder=6,
                bbox=dict(facecolor=PANEL, edgecolor="none", pad=1.0))
        ax.text(pc + 8.5, i, f"{val:.2f}", va="center", ha="left", fontsize=8.5, color="#E6EFE9",
                clip_on=False, zorder=6, bbox=dict(facecolor=PANEL, edgecolor="none", pad=1.0))
    ax.axvline(50, color=RED, ls="--", lw=0.8, zorder=0.5)
    ax.text(50, -0.9, ar("متوسط البطولة"), color=RED, fontsize=7.5, ha="center", va="bottom")
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([ar(r[0]) for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel(ar("المئين داخل البطولة (0-100): طول العمود = مكان الفريق، مش قيمة المؤشر"))
    fig.text(0.99, 0.012,
             ar("طول العمود = المئين (0-100). الرقم الرمادي = المئين، والأسود بعده = القيمة الخام بوحدتها."),
             fontsize=7.2, color="#3A4A42", va="bottom", ha="right")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return _png(fig)


def chart_losses(details) -> bytes:
    L = [l for l in details.get("losses", []) if l["own_half"]]
    fig, ax = plt.subplots(figsize=(7.2, 4.9))
    pitch(ax)
    safe = [l for l in L if not l["danger"]]
    bad = [l for l in L if l["danger"]]
    ax.scatter([l["x"] for l in safe], [l["y"] for l in safe], s=16, c=GREY, alpha=.6, label=ar(f"خسارة من غير تسديدة ضدهم ({len(safe)})"))
    ax.scatter([l["x"] for l in bad], [l["y"] for l in bad], s=46, c=RED, ec="white", lw=.6,
               label=ar(f"تسديدة ضدهم خلال 15 ث ({len(bad)})"))
    ax.axvline(60, color=GOLD, ls=":", lw=1)
    for x0, t in ((20, "الثلث الدفاعي"), (50, "نصف الملعب الدفاعي")):
        pass
    cnt = [sum(1 for l in L if 0 <= l["y"] < 27), sum(1 for l in L if 27 <= l["y"] <= 53), sum(1 for l in L if l["y"] > 53)]
    for yy, c in zip((13, 40, 67), cnt):
        ax.text(2, yy, ar(f"{c} خسارة"), fontsize=8, color=NAVY, va="center", bbox=dict(fc="white", ec="none", alpha=.85, pad=1.5), zorder=5)
    arrow_attack(ax, -2)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=2, frameon=False, fontsize=8)
    return _png(fig)


def chart_press(details, derived) -> bytes:
    pts = np.array(details.get("press_locs", [(0, 0)]))
    fig = plt.figure(figsize=(7.2, 3.6))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.7, 1])
    ax = fig.add_subplot(gs[0])
    pitch(ax)
    H, xe, ye = np.histogram2d(pts[:, 0], pts[:, 1], bins=[24, 16], range=[[0, 120], [0, 80]])
    H = gaussian_filter(H, 1.0)
    ax.imshow(H.T, extent=[0, 120, 80, 0], cmap="Reds", alpha=.75, aspect="equal", zorder=0)
    ax.axvline(derived["press_height"], color=NAVY, ls="--", lw=1.2)
    ax.text(derived["press_height"] + 1, 4, ar(f"متوسط ارتفاع الضغط x={derived['press_height']:.0f}"), color=NAVY, fontsize=8)
    ax.set_title(ar(f"أماكن الـ pressures ({len(pts)})"), fontsize=9)
    ax2 = fig.add_subplot(gs[1])
    names = {"gk": "حارس/ضربة مرمى", "throw": "رمية تماس", "back": "تمريرة للخلف", "lateral": "تمريرة عرضية",
             "forward": "تمريرة للأمام", "carry": "كرة محمولة (carry)", "other": "غير محدد"}
    tr = derived["triggers"]
    ks = sorted(tr, key=lambda k: -tr[k])
    ax2.barh(range(len(ks)), [tr[k] for k in ks], color=NAVY)
    for i, k in enumerate(ks):
        ax2.text(tr[k] + 1, i, f"{tr[k]:.0f}%", va="center", fontsize=8)
    ax2.set_yticks(range(len(ks)))
    ax2.set_yticklabels([ar(names[k]) for k in ks], fontsize=8)
    ax2.invert_yaxis()
    ax2.set_title(ar("إيه اللي سبق الضغطة؟ (trigger)"), fontsize=9)
    ax2.set_xlim(0, max(tr.values()) * 1.25 + 1)
    for s in ("top", "right"):
        ax2.spines[s].set_visible(False)
    fig.tight_layout()
    return _png(fig)


def _entry_panel(ax, ft, bx, title, color):
    pitch(ax, half=True)
    tot = max(sum(ft), 1)
    for i, c in enumerate(ft):
        ax.add_patch(Rectangle((80, i * 16), 40, 16, fc=color, alpha=0.08 + 0.7 * c / max(max(ft), 1), ec="none", zorder=0))
        ax.text(86, i * 16 + 8, f"{c:g}\n{c / tot * 100:.0f}%", ha="center", va="center", fontsize=8, zorder=3)
    for i, c in enumerate(bx):
        ys = [(18, 30), (30, 50), (50, 62)][i]
        ax.text(110, (ys[0] + ys[1]) / 2, f"{c:g}", ha="center", va="center", fontsize=10, color=RED, fontweight="bold", zorder=3)
    ax.set_title(ar(title), fontsize=9)


def chart_entries(d) -> bytes:
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.3))
    _entry_panel(axs[0], d["ft_for"], d["box_for"], "دخولهم: الثلث الأخير (أسود) والمنطقة (أحمر)", NAVY)
    _entry_panel(axs[1], d["ft_against"], d["box_against"], "دخول الخصوم عليهم (من وجهة نظر المهاجم)", RED)
    fig.text(0.5, -0.02, ar("الأعلى في الرسمة = يسار المهاجم. الأرقام = تمريرات ناجحة + carries بتنتهي في الثلث الأخير؛ والأحمر داخل المنطقة."),
             ha="center", fontsize=7.5, color=GREY)
    fig.tight_layout()
    return _png(fig)


def chart_corners(details, title_n="") -> bytes:
    C = details.get("corners", [])
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    pitch(ax, half=True)
    for c in C:
        ex, ey = c["end"]
        col = RED if c["shot"] else NAVY
        mk = "o" if c["side"] == "L" else "s"
        ax.scatter(ex, ey, s=70 if c["shot"] else 38, c=col, marker=mk, alpha=.85, ec="white", lw=.6)
    ax.scatter([], [], c=RED, label=ar("انتهت بتسديدة"))
    ax.scatter([], [], c=NAVY, label=ar("بدون تسديدة"))
    ax.scatter([], [], c="k", marker="o", label=ar("من اليسار (دايرة)"))
    ax.scatter([], [], c="k", marker="s", label=ar("من اليمين (مربع)"))
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=4, frameon=False, fontsize=8)
    ax.set_title(ar(f"نقط استقبال الركنيات ({len(C)})"), fontsize=9)
    return _png(fig)


def chart_shots(details, derived) -> bytes:
    fig = plt.figure(figsize=(7.2, 3.6))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.6, 1])
    ax = fig.add_subplot(gs[0])
    pitch(ax, half=True)
    for s in details.get("shots", []):
        ax.scatter(s["x"], s["y"], s=40 + s["xg"] * 900, marker="*" if s["goal"] else "o",
                   c=GOLD if s["goal"] else NAVY, alpha=.75, ec="white", lw=.6)
    ax.set_title(ar("خريطة تسديداتهم (حجم الدايرة = xG، النجمة = هدف)"), fontsize=9)
    ax2 = fig.add_subplot(gs[1])
    groups = [("open", "لعب مفتوح"), ("counter", "مرتدة"), ("corner", "ركنية"), ("fk", "ضربة حرة"), ("throwin", "رمية"), ("other", "أخرى")]
    n = derived["n"]
    F, A = derived["totals_for"], derived["totals_against"]
    yy = np.arange(len(groups))
    ax2.barh(yy - 0.2, [F.get(f"xg_{g}", 0) / n for g, _ in groups], 0.4, color=NAVY, label=ar("لهم"))
    ax2.barh(yy + 0.2, [A.get(f"xg_{g}", 0) / n for g, _ in groups], 0.4, color=RED, label=ar("عليهم"))
    ax2.set_yticks(yy)
    ax2.set_yticklabels([ar(l) for _, l in groups], fontsize=8)
    ax2.invert_yaxis()
    ax2.legend(frameon=False, fontsize=8)
    ax2.set_title(ar("xG للمباراة حسب الموقف"), fontsize=9)
    for s in ("top", "right"):
        ax2.spines[s].set_visible(False)
    fig.tight_layout()
    return _png(fig)


def chart_players(rows) -> bytes:
    top = sorted(rows, key=lambda r: -(r.get("prog", 0)))[:8]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.2))
    ax = axs[0]
    names = [r["name"].split()[0] + " " + r["name"].split()[-1] if len(r["name"].split()) > 1 else r["name"] for r in top]
    ax.barh(range(len(top)), [r.get("prog_pass", 0) for r in top], color=NAVY, label=ar("تمريرات تقدمية"))
    ax.barh(range(len(top)), [r.get("prog_carry", 0) for r in top], left=[r.get("prog_pass", 0) for r in top], color=GOLD, label=ar("carries تقدمية"))
    ax.set_yticks(range(len(top)))
    ax.set_yticklabels(names, fontsize=8)
    ax.invert_yaxis()
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.11), ncol=2, frameon=False, fontsize=7.5)
    ax.set_title(ar("مين بيقدّم الكرة؟"), fontsize=9)
    top2 = sorted(rows, key=lambda r: -(r.get("xa", 0) + r.get("xg", 0)))[:8]
    ax = axs[1]
    n2 = [r["name"].split()[0] + " " + r["name"].split()[-1] if len(r["name"].split()) > 1 else r["name"] for r in top2]
    ax.barh(range(len(top2)), [r.get("xg", 0) for r in top2], color=RED, label=ar("xG (تسديد)"))
    ax.barh(range(len(top2)), [r.get("xa", 0) for r in top2], left=[r.get("xg", 0) for r in top2], color=GREEN, label=ar("xA (صناعة)"))
    ax.set_yticks(range(len(top2)))
    ax.set_yticklabels(n2, fontsize=8)
    ax.invert_yaxis()
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.11), ncol=2, frameon=False, fontsize=7.5)
    ax.set_title(ar("مين بيصنع ويسجل الخطر؟"), fontsize=9)
    for a in axs:
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
    fig.tight_layout()
    return _png(fig)
