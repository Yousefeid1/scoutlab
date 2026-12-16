"""رسومات matplotlib بنص عربي (reshaper + bidi). كل رسمة بتحمل معلومة مش زينة."""
from __future__ import annotations

import hashlib
import io
import logging
import platform
import sys
from pathlib import Path

import matplotlib

PANEL, LINE, TX, DIM = "#0C1713", "#1B2C25", "#E6EFE9", "#9DB3A7"
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle

from . import arabic_text, visual_order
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
def _file_sha(p: Path, n: int = 12) -> str:
    """بصمة محتوى الملف. hashlib مش hash() لأن hash() بيتغيّر مع كل عملية بايثون."""
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:n]
    except OSError:
        return "missing"


BUILD_TAG = "%s-%s-%s" % (
    _file_sha(Path(__file__)),
    _file_sha(Path(__file__).with_name("arabic_text.py")),
    _file_sha(Path(__file__).with_name("visual_order.py")))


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


FP_TEXT = "خسارة 41"


def _reference_info() -> dict:
    """حالة المسار المستقل (Pillow + Raqm/HarfBuzz) اللي بنقارن بيه."""
    out = {"available": False, "pillow": None, "raqm": False, "harfbuzz": None, "fribidi": None}
    try:
        import PIL
        from PIL import features
        out["pillow"] = getattr(PIL, "__version__", "?")
        out["raqm"] = bool(features.check("raqm"))
        try:
            out["harfbuzz"] = features.version("harfbuzz")
        except Exception:  # noqa: BLE001
            out["harfbuzz"] = None
        try:
            out["fribidi"] = features.version("fribidi")
        except Exception:  # noqa: BLE001
            out["fribidi"] = None
        # من غير Raqm، Pillow بيرسم LTR بس، فالمرجع بيبقى غلط — بنعتبره مش متاح.
        out["available"] = bool(out["raqm"])
    except Exception as e:  # noqa: BLE001
        out["error"] = "%s: %s" % (type(e).__name__, e)
    return out


def _pillow_mask(text: str, size: int = 64, rtl: bool = True):
    """يرسم النص بمسار مستقل تمامًا: Pillow، والتشكيل والترتيب بتاعه هو (Raqm)."""
    from PIL import Image, ImageDraw, ImageFont
    path = FONT_STATUS.get("resolved_file")
    if not path:
        return None
    font = ImageFont.truetype(str(path), size)
    w = int(size * max(6, len(text) * 2))
    img = Image.new("L", (w, size * 3), 255)
    d = ImageDraw.Draw(img)
    kw = {"font": font, "fill": 0}
    if rtl:
        kw["direction"] = "rtl"
    d.text((size, size), text, **kw)
    return np.asarray(img) < 128


def _profile(mask, bins: int = 256):
    """بروفايل الحبر: مجموع الحبر في كل عمود، بعد قص الصندوق وتطبيعه."""
    box = _ink_box(mask)
    if box is None:
        return None, None
    x0, x1, y0, y1 = box
    sub = mask[y0:y1 + 1, x0:x1 + 1]
    cols = sub.sum(axis=0).astype(float)
    edges = np.linspace(0, len(cols), bins + 1).astype(int)
    prof = np.array([cols[edges[i]:max(edges[i] + 1, edges[i + 1])].mean()
                     for i in range(bins)], dtype=float)
    n = float(np.linalg.norm(prof))
    if n == 0:
        return None, None
    aspect = float(x1 - x0 + 1) / float(y1 - y0 + 1)
    return prof / n, aspect


def fingerprint(text: str = FP_TEXT) -> dict:
    """بصمة الشكل: نفس السطر من مسارين مستقلين، ومقارنة بروفايل الحبر.

    matplotlib بيرسم الكودبوينتس زي ما هي (مفيش bidi جوّاه)، فلو نصّنا المرتّب وصل
    صح لازم بروفايل الحبر يطابق اللي Pillow+Raqm بيرسمه من النص المنطقي. أي قلب أو
    تفكيك بيكسر التطابق ده على أي نسخة من أي مكتبة.
    """
    info = _reference_info()
    res: dict = {"reference": info, "text": text}
    if not info["available"]:
        res["ok"] = None
        res["reason"] = "المرجع المستقل مش متاح على الجهاز ده"
        return res
    ref = _pillow_mask(text, rtl=info["raqm"])
    mine = _ink(_render_text(ar(text), fontsize=18, figsize=(4.4, 0.9)))
    if ref is None:
        res["ok"] = None
        res["reason"] = "مفيش خط محدد للرسم"
        return res
    p1, a1 = _profile(mine)
    p2, a2 = _profile(ref)
    if p1 is None or p2 is None:
        res["ok"] = False
        res["reason"] = "مفيش حبر في واحدة من الرسمتين"
        return res
    cos = float(np.dot(p1, p2))
    da = abs(a1 - a2) / max(a1, a2)
    res.update({"cosine": round(cos, 3), "aspect_mpl": round(a1, 3), "aspect_ref": round(a2, 3),
                "aspect_delta": round(da, 3), "mode": "raqm-rtl" if info["raqm"] else "ltr-visual",
                "ok": bool(cos >= 0.85 and da < 0.18)})
    return res


def pixel_check() -> dict:
    """يفحص الصورة المرسومة نفسها، مش النص الداخل.

    كل الفحوص دي بتفشل لو التشكيل أو الترتيب البصري مش شغالين على الجهاز ده:
    - order: ألف طويل قبل باء قصيرة -> المفروض الباء تطلع على الشمال (حبر أقل طولًا)
    - join: حرفين متصلين لازم يكونوا أضيق من ضعف الحرف الواحد (لو الخط بيرسم معزول بس)
    - differ: النص المرتّب لازم يختلف عن النص المنسّق غير المرتّب (لو الاتنين زي بعض، مفيش ترتيب)
    """
    res: dict = {"ok": False, "order": None, "join": None, "differ": None,
                 "mode": text_mode()["mode"]}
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
        # 2) الوصل: نفس الحرفين لازم يطلعوا أضيق لما يتوصلوا. بنقارن بالنسخة الخام
        # غير المنسّقة اللي بتترسم معزولة — أي تشكيل مش واصل للرسم بيطلع النسبة 1.0.
        shaped_pair = _ink_box(_ink(_render_text(ar("بب"))))
        raw_pair = _ink_box(_ink(_render_text("بب"))) if text_mode()["mode"] != "raw" else None
        if raw_pair is None:
            res["join"] = {"ok": None, "skipped": "المكتبة بتشكّل النص بنفسها في الوضع ده"}
        elif shaped_pair and raw_pair:
            ws = shaped_pair[1] - shaped_pair[0] + 1
            wr = raw_pair[1] - raw_pair[0] + 1
            res["join"] = {"shaped_px": int(ws), "raw_px": int(wr),
                           "ratio": round(float(ws) / float(wr), 2),
                           "ok": bool(float(ws) / float(wr) < 0.85)}
        # 3) الترتيب البصري لازم يغيّر النص فعلًا — معنى ده موجود بس لما إحنا اللي بنرتّب.
        if text_mode()["mode"] == "raw":
            res["differ"] = {"ok": None, "skipped": "المكتبة بترتّب بنفسها، الفحص مش منطبق"}
        else:
            s = "خسارة 41"
            a = _ink(_render_text(ar(s)))
            b = _ink(_render_text(arabic_text.shape(s)))
            h = min(a.shape[0], b.shape[0]); w = min(a.shape[1], b.shape[1])
            diff = float(np.abs(a[:h, :w].astype(float) - b[:h, :w].astype(float)).mean())
            res["differ"] = {"mean_abs_diff": round(diff, 4), "ok": bool(diff > 0.002)}
        # 4) بصمة الشكل مقابل مسار مستقل (Pillow + Raqm): لو الترتيب أو الوصل مش واصلين للرسم، دي بتقع.
        try:
            res["fingerprint"] = fingerprint()
        except Exception as e:  # noqa: BLE001
            res["fingerprint"] = {"ok": False, "reason": "%s: %s" % (type(e).__name__, e)}
    except Exception as e:  # noqa: BLE001
        res["reason"] = f"{type(e).__name__}: {e}"
        return res
    checks = ("order", "join", "differ", "fingerprint")
    verdict = []
    for k in checks:
        sub = res.get(k) or {}
        if sub.get("ok") is None:      # فحص اتخطّى لسبب مذكور
            continue
        verdict.append(bool(sub.get("ok")))
    res["ok"] = all(verdict) and bool(verdict)
    return res


def _sources() -> dict:
    """كود الدوال اللي بترسم النص زي ما هو على الجهاز ده — مش زي ما المفروض يكون."""
    import inspect
    out: dict = {}
    for name, fn in (("arabic_text.visual", getattr(arabic_text, "visual", None)),
                     ("arabic_text.shape", getattr(arabic_text, "shape", None)),
                     ("visual_order.reorder", getattr(visual_order, "reorder", None)),
                     ("charts.ar", ar)):
        try:
            out[name] = inspect.getsource(fn) if fn is not None else None
        except Exception as e:  # noqa: BLE001
            out[name] = "<%s: %s>" % (type(e).__name__, e)
    return out


def _mod_info(mod) -> dict:
    """هوية الموديول اللي شغال فعلًا: مساره وبصمة محتواه، مش اسمه."""
    p = Path(getattr(mod, "__file__", "") or "")
    out = {"file": str(p), "exists": p.exists(),
           "sha256": _file_sha(p, 16) if p.exists() else None,
           "bytes": p.stat().st_size if p.exists() else None,
           "has": {n: hasattr(mod, n) for n in
                   ("visual", "shape", "_simple_visual", "to_visual", "stats")}}
    return out


def probe_report(label: str = "خسارة 41") -> dict:
    """تشخيص بيتنفّذ على الجهاز نفسه: النص الداخل، الخارج، وهل الاتنين زي بعض.

    بيرجّع كودبوينتس النص في كل مرحلة (علشان الأبجديّة تتشاف من غير ما نصدّق عيننا)،
    وعدّادات نداء الترتيب، وبصمة ملفات الموديولات الشغالة، وبصمة صورة التحقيق.
    """
    text = str(label)
    shaped = arabic_text.shape(text)
    via_module = arabic_text.visual(text) if hasattr(arabic_text, "visual") else None
    via_new = visual_order.to_visual(shaped)
    variants: dict = {}
    for name, s in (("new_ordered", via_new), ("module_visual", via_module),
                    ("shaped_only", shaped), ("raw", text)):
        if s is None:
            continue
        m = _ink(_render_text(s, fontsize=18, figsize=(4.2, 0.9)))
        box = _ink_box(m)
        variants[name] = {"ink_box": [int(v) for v in box] if box else None,
                          "left_h": int(_col_height(m, box[0] + 1)) if box else None,
                          "right_h": int(_col_height(m, box[1] - 1)) if box else None,
                          "px_sha": hashlib.sha1(m.tobytes()).hexdigest()[:16]}
    png = probe_png()
    return {
        "label": text,
        "input_cp": _cps(text),
        "shaped_cp": _cps(shaped),
        "shape_has_forms": any(0xFE70 <= ord(ch) <= 0xFEFF for ch in shaped),
        "module_visual_cp": _cps(via_module) if via_module is not None else None,
        "module_visual_equals_input": (via_module == text) if via_module is not None else None,
        "new_visual_cp": _cps(via_new),
        "new_visual_equals_input": via_new == text,
        "new_vs_module_identical": (via_new == via_module) if via_module is not None else None,
        "variants": variants,
        "probe_png": {"bytes": len(png), "sha256": hashlib.sha256(png).hexdigest()},
        "ar_stats": dict(AR_STATS),
        "arabic_text_stats": arabic_text.stats() if hasattr(arabic_text, "stats") else None,
        "visual_order_stats": dict(visual_order.STATS),
        "python": platform.python_version(),
        "matplotlib": matplotlib.__version__,
        "text_mode": text_mode(),
        "sys_path": [str(x) for x in sys.path[:5]],
        "sources": _sources(),
        "modules": {"charts": _mod_info(sys.modules[__name__]),
                    "arabic_text": _mod_info(arabic_text),
                    "visual_order": _mod_info(visual_order)},
    }


def diagnostics() -> dict:
    """حالة الخط والتشكيل، بتتعرض في /health/charts علشان أي عطل يبان من غير لوجات."""
    pix = pixel_check()
    try:
        probe = probe_report()
    except Exception as e:  # noqa: BLE001
        probe = {"error": "%s: %s" % (type(e).__name__, e)}
    return {"build_tag": BUILD_TAG, **FONT_STATUS, "library": _library_check(),
            "text_mode": text_mode(),
            "degraded": bool((_reference_info() or {}).get("available") is False),
            "pixels": pix, "pixel_ok": pix["ok"], "probe": probe,
            "ok_all": bool(FONT_STATUS.get("ok")) and pix["ok"]}


def gaussian_filter(H, sigma=1.0):
    r = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    H = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, H)
    return np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 1, H)


AR_STATS = {"calls": 0, "identical_to_shaped": 0, "last": None}

# matplotlib بيرسم الكودبوينتس زي ما هي، لكن من 3.11 بقى بيعمل shaping وbidi بنفسه.
# فالنص اللي لازم يوصله بيختلف حسب النسخة. بدل ما نصدّق رقم نسخة، بنقيس:
# بنرسم سطر معروف بثلاث طرق ونقارن كل واحدة بمرجع Pillow+Raqm، واللي بيطابق هو المسار.
TEXT_MODES = ("visual", "shaped", "raw")
TEXT_MODE: dict = {"mode": None, "score": None, "scores": {}, "ambiguous": None,
                   "reference": None, "chosen_by": None}


def _mode_fn(name: str):
    if name == "visual":
        return lambda t: visual_order.to_visual(arabic_text.shape(str(t)))
    if name == "shaped":
        return lambda t: arabic_text.shape(str(t))
    return lambda t: str(t)


def detect_text_mode(renderer=None, text: str = "خسارة 41") -> dict:
    """يختار شكل النص اللي لازم يتبعت لـmatplotlib على الجهاز ده.

    المرجع: Pillow + Raqm (shaping وbidi مستقلين تمامًا). بنرسم نفس السطر بثلاث طرق
    ونقارن بروفايل الحبر، وأعلى تطابق هو اللي بيكسب. لو الفرق بين الأول والتاني صغير،
    بنعتبره غامض وبنقولها في /health/charts بدل ما نخمّن في صمت.
    """
    renderer = renderer or _render_text
    info = _reference_info()
    out = dict(TEXT_MODE)
    out["reference"] = info
    if not info["available"]:
        # مفيش مرجع مستقل على الجهاز ده. بنرجع لقاعدة النسخة المعلومة، وبنقولها.
        try:
            parts = [int(x) for x in matplotlib.__version__.split(".")[:2]]
        except Exception:  # noqa: BLE001
            parts = [0, 0]
        mode = "raw" if tuple(parts) >= (3, 11) else "visual"
        out.update({"mode": mode, "chosen_by": "fallback:version", "degraded": True,
                    "ambiguous": True, "scores": {},
                    "reason": "مفيش Pillow+Raqm على الجهاز، فالاختيار بقاعدة نسخة matplotlib"})
        TEXT_MODE.update(out)
        return out
    ref = _pillow_mask(text, rtl=bool(info.get("raqm")))
    p_ref, a_ref = _profile(ref) if ref is not None else (None, None)
    if p_ref is None:
        out.update({"mode": "visual", "chosen_by": "fallback:no-ink", "ambiguous": True})
        TEXT_MODE.update(out)
        return out
    scores: dict = {}
    for name in TEXT_MODES:
        try:
            mask = _ink(renderer(_mode_fn(name)(text), fontsize=18, figsize=(4.4, 0.9)))
            prof, _ = _profile(mask)
            scores[name] = round(float(np.dot(prof, p_ref)), 3) if prof is not None else 0.0
        except Exception:  # noqa: BLE001
            scores[name] = 0.0
    # عند التعادل، "raw" أولا: أسلم مسار لما المكتبة بتعمل الشغل كله بنفسها.
    pref = {"raw": 0, "shaped": 1, "visual": 2}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], pref[kv[0]]))
    best, second = ranked[0], ranked[1]
    out.update({"mode": best[0], "score": best[1], "scores": scores,
                "ambiguous": bool(best[1] - second[1] < 0.05),
                "chosen_by": "probe", "reference_aspect": round(a_ref, 3)})
    TEXT_MODE.update(out)
    return out


def text_mode() -> dict:
    if TEXT_MODE["mode"] is None:
        detect_text_mode()
    return TEXT_MODE


def ar(s: str) -> str:
    """النص اللي بيتبعت لـmatplotlib: حسب اللي المكتبة بتعمله على الجهاز ده.

    - visual (matplotlib <= 3.10): إحنا بنشكّل ونرتّب.
    - shaped: المكتبة بترتّب بس، إحنا بنشكّل.
    - raw (matplotlib >= 3.11): المكتبة بتشكّل وترتّب، فبنبعت النص المنطقي زي ما هو.
    """
    text = str(s)
    mode = text_mode()["mode"] or "visual"
    out = _mode_fn(mode)(text)
    AR_STATS["calls"] += 1
    shaped = arabic_text.shape(text)
    if mode == "visual" and out == shaped and len({ch for ch in shaped if visual_order.is_arabic(ch)}) > 1:
        AR_STATS["identical_to_shaped"] += 1
        log.error("ar(): الترتيب رجّع النص المنسّق زي ما هو — العربي هيتترسم مقلوب. in=%s",
                  text.encode("unicode_escape"))
    AR_STATS["last"] = {"input_cp": _cps(text), "out_cp": _cps(out), "mode": mode}
    return out


def _cps(s: str) -> str:
    return " ".join("U+%04X" % ord(ch) for ch in s)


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
             ar("الرقم الرمادي = المئين، والرقم الأبيض بعده = القيمة الخام للمؤشر."),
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
