# -*- coding: utf-8 -*-
"""ثلاث اتجاهات تصميم لصفحة المباراة بنفس المحتوى الحقيقي (مباراة 8658، إطار عند 00:36)."""
import base64, pathlib, json

ROOT = pathlib.Path('/downloads/scoutlab')
FD = ROOT / 'assets' / 'fonts'
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
MONO_B = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'


def b64(p):
    return base64.b64encode(pathlib.Path(p).read_bytes()).decode()


FONTS = """
@font-face{font-family:'NAr';src:url(data:font/ttf;base64,%s) format('truetype');font-weight:400}
@font-face{font-family:'NAr';src:url(data:font/ttf;base64,%s) format('truetype');font-weight:700}
@font-face{font-family:'NMono';src:url(data:font/ttf;base64,%s) format('truetype');font-weight:400}
@font-face{font-family:'NMono';src:url(data:font/ttf;base64,%s) format('truetype');font-weight:700}
""" % (b64(FD / 'NotoSansArabic-Regular.ttf'), b64(FD / 'NotoSansArabic-Bold.ttf'), b64(MONO), b64(MONO_B))

VIDEO = b64('/tmp/f30.png')
S = json.load(open('/tmp/state40.json'))
LIMITS = S['limits']

WEAK = [
    ("التسديد عليهم بيجي من العمق", "0.27", "8", "منخفضة", "8 تسديدة، xG 0.81، و9 دخول للثلث الأخير من نفس الجهة"),
    ("أخطر منطقة بيتسدد منها: جوه المنطقة (وسط)", "0.15", "5", "منخفضة", "5 تسديدة، xG 0.44، هدف واحد"),
    ("الكرات الثابتة ضدهم (ركنيات + ضربات حرة)", "0.06", "3", "منخفضة", "3 تسديدة، xG 0.17، هدف؛ 4 ركنية ضدهم · متوسط البطولة 0.34"),
    ("خسارة الكرة في نصفهم الدفاعي", "0.04", "109", "متوسطة", "4 من 109 خسارة انتهت بتسديدة ضدهم خلال 15 ثانية"),
    ("الهجمات المرتدة ضدهم", "0.00", "0", "منخفضة", "0 تسديدة مرتدة · متوسط البطولة 0.07"),
]
CMP = [
    ("Pass", "تمريرة", "4", "17", "4", "100%", "24%", 24),
    ("Carry", "تحرك بالكرة", "0", "14", "0", "—", "0%", 0),
    ("Pressure", "ضغط", "0", "8", "0", "—", "0%", 0),
    ("Ball Recovery", "استرجاع", "1", "0", "0", "0%", "—", 0),
    ("Duel", "التحام", "0", "1", "0", "—", "0%", 0),
]

CHIP_FR = "<span class='chip fr'></span>"
CHIP_HR = "<span class='chip chk'><i></i><i></i><i></i><i></i></span>"
CHIPS = """
.chip{display:inline-block;width:11px;height:11px;border-radius:2px;vertical-align:-1px}
.chip.fr{background:#1B2B5A;box-shadow:inset 0 0 0 1px rgba(255,255,255,.25)}
.chk{display:inline-grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;width:11px;height:11px;overflow:hidden;border-radius:2px}
.chk i:nth-child(1),.chk i:nth-child(4){background:#C8102E}.chk i:nth-child(2),.chk i:nth-child(3){background:#F2F0EC}
"""

HEAD = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>__TITLE__</title><style>__CSS__</style></head><body>__BODY__</body></html>"""

# =====================================================================
# A — البث
# =====================================================================
A_CSS = FONTS + CHIPS + """
*{margin:0;padding:0;box-sizing:border-box}
body{background:#08090B;color:#F3F5F7;font-family:'NAr';-webkit-font-smoothing:antialiased}
.num{font-family:'NMono';font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.cap{font-size:12px;letter-spacing:.08em;color:#8B939B}
.top{display:flex;align-items:center;justify-content:space-between;height:66px;padding:0 40px;border-bottom:1px solid #1A1E22}
.top .l{display:flex;align-items:center;gap:13px;font-size:16px}
.top .l b{font-weight:700}
.vs{color:#5E666D;font-size:13px}
.pill{font-size:11px;letter-spacing:.06em;border:1px solid #2A3036;color:#B9C1C8;padding:4px 10px;border-radius:99px}
.hero{background:#000}
.hero img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover}
.hnote{padding:9px 40px;font-size:11.5px;color:#6E767D;border-bottom:1px solid #14181B}
.strip{display:grid;grid-template-columns:repeat(5,1fr);border-bottom:1px solid #1A1E22}
.cell{padding:20px 26px 22px;border-left:1px solid #14181B}
.cell:first-child{border-left:0}
.cell .k{font-size:11.5px;letter-spacing:.1em;color:#8B939B;margin-bottom:12px}
.cell .v{display:flex;align-items:flex-end;gap:14px}
.cell .v .u{display:flex;flex-direction:column;gap:3px}
.cell .v .u b{font-size:44px;line-height:.92}
.cell .v .u i{font-style:normal;font-size:10.5px;color:#79828A;letter-spacing:.04em}
.cell .v .sl{color:#39414A;font-size:22px;line-height:1}
.cell .s{margin-top:10px;font-size:11.5px;color:#7B838A}
.cell .s.warn{color:#E4556B}
.body{display:grid;grid-template-columns:1fr 402px;gap:0 54px;padding:30px 40px 40px}
h2{font-size:12.5px;font-weight:700;letter-spacing:.13em;color:#8B939B;margin-bottom:14px}
table{width:100%;border-collapse:collapse}
th{font-size:11px;font-weight:400;letter-spacing:.08em;color:#7B838A;text-align:right;padding:0 0 10px}
td{padding:12px 0;border-top:1px solid #1A1E22;font-size:15px}
td.n{font-family:'NMono';font-weight:700;font-size:17px}
.bar{height:4px;background:#1F252A;width:66px;position:relative;display:inline-block;vertical-align:middle;margin-left:10px}
.bar i{position:absolute;inset:0 auto 0 0;background:#E4556B}
.fm{margin-top:20px;padding:15px 18px;border:1px solid #1A1E22;border-right:3px solid #2E4478}
.fm b{font-size:15px}.fm .num{font-size:15px}
.fm .s{font-size:11.5px;color:#8B939B;margin-top:6px;line-height:1.85}
.wk{display:flex;gap:15px;padding:13px 0;border-top:1px solid #1A1E22}
.wk .r{font-family:'NMono';font-weight:700;font-size:28px;color:#6B747C;line-height:.95;width:32px;flex:none}
.wk .t{font-size:15px;line-height:1.45}
.wk .x{font-family:'NMono';font-weight:700;font-size:19px;margin-top:5px}
.wk .x s{text-decoration:none;font-family:'NAr';font-weight:400;font-size:11.5px;color:#8B939B;margin-right:6px}
.limits{grid-column:1/-1;margin-top:26px;border-top:1px solid #1A1E22;padding-top:13px;font-size:13px;color:#9AA2A9;line-height:1.95}
.limits b{color:#E4556B;font-weight:700}

.compnote{padding:14px 40px 18px;font-size:11.5px;line-height:1.8;border-top:1px solid #1A1E22;color:#8B939B}
.compnote b{color:#D6DDE3;font-weight:700}
"""


def a_body():
    rows = ''.join(
        '<tr><td>%s <span class="cap">%s</span></td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td>'
        '<td class="n">%s</td><td><span class="num" style="font-size:15px">%s</span>'
        '<span class="bar"><i style="width:%d%%"></i></span></td></tr>'
        % (lab, en, v, r, m, p, rc, bw) for en, lab, v, r, m, p, rc, bw in CMP)
    wk = ''.join(
        '<div class="wk"><div class="r">%d</div><div><div class="t">%s</div>'
        '<div class="x">%s<s>xG مستقبَل / مباراة · %s حالة · ثقة %s</s></div></div></div>'
        % (i, t, x, c, cf) for i, (t, x, c, cf, basis) in enumerate(WEAK, 1))
    cells = [
        ('تمريرات', '4', '0', 'المسجّل بإيد 16 / 1', ''),
        ('تسديدات', '0', '0', 'مفيش تسديد في النافذة', ''),
        ('xG', '0.00', '0.00', 'مبني على التسديدات', ''),
        ('دقة التمرير', '100%', '—', '4 من 4', ''),
        ('سرعة الكرة', '—', '—', 'غير موثوقة: مواقع منحرفة 30–35 وحدة', 'warn'),
    ]
    strip = ''.join(
        '<div class="cell"><div class="k">%s</div><div class="v">'
        '<span class="u"><b class="num">%s</b><i>%s كرواتيا</i></span><span class="sl">/</span>'
        '<span class="u"><b class="num">%s</b><i>%s فرنسا</i></span></div>'
        '<div class="s %s">%s</div></div>' % (k, v, CHIP_HR, v2, CHIP_FR, cls, d)
        for k, v, v2, d, cls in cells)
    return """
<div class="top">
 <div class="l">%s<b>فرنسا</b><span class="vs">×</span>%s<b>كرواتيا</b>
  <span class="cap" style="margin-right:8px">نهائي كأس العالم 2018 · موسكو</span></div>
 <div class="l"><span class="num" style="font-size:23px">00:36</span><span class="pill">الفيديو متوصّل</span></div>
</div>
<div class="hero"><img src="data:image/png;base64,%s" alt=""></div>
<div class="hnote">الفيديو 33.6 ثانية · التتبع 40.3 ثانية · الفيديو أسرع 1.20 مرة من الزمن الحقيقي، والصفحة بتوزّع الزمن بالتناسب · المربّعات والميني-ماب مرسومين جوه الفيديو من وحدة الرؤية</div>
<div class="strip">%s</div>
<div class="body">
 <div>
  <h2>الفيديو مقابل المسجّل بإيد — من 0 إلى 40 ثانية</h2>
  <table>
   <tr><th>نوع الحدث</th><th>الفيديو</th><th>المسجّل بإيد</th><th>متطابق</th><th>precision</th><th>recall</th></tr>
   %s
  </table>
  <div class="fm"><b>التشكيل: غير مسجّل (مجهول)</b>
   <div class="s">الفيديو استنتج <span class="num">4-3-3</span> (ثقة 0.94) و<span class="num">2-3-5</span> (0.96) من متوسط المراكز في 42 ثانية — مش معلن ومش مربوط بفريق.</div></div>
 </div>
 <div>
  <h2>نقاط الضعف — مرتبة بتأثيرها على النتيجة</h2>
  %s
 </div>
 <div class="limits"><b>حدود:</b> %s %s %s %s</div>
 <div class="compnote"><b>الاتجاه أ · البث</b> — للتشغيل أثناء المباراة على شاشة واحدة: الفيديو هو الصفحة، والأرقام تتحرك تحته.
  التكلفة: الثيم الغامق بيتعب في النور القوي، ومفيش مكان إلا لخمس عدّادات وثلاث نقاط ضعف قبل ما تحتاج تمرير.</div>
</div>
""" % (CHIP_FR, CHIP_HR, VIDEO, strip, rows, wk, LIMITS[0], LIMITS[1], LIMITS[2], LIMITS[3])


# =====================================================================
# B — الملف
# =====================================================================
B_CSS = FONTS + CHIPS + """
*{margin:0;padding:0;box-sizing:border-box}
body{background:#F7F3EA;color:#14161A;font-family:'NAr';-webkit-font-smoothing:antialiased}
.num{font-family:'NMono';font-weight:700;font-variant-numeric:tabular-nums}
.wrap{max-width:1180px;margin:0 auto;padding:44px 56px 56px}
.mast{display:flex;justify-content:space-between;align-items:baseline;border-bottom:2px solid #14161A;padding-bottom:10px}
.mast .brand{font-size:12px;letter-spacing:.22em;color:#8C1D2B;font-weight:700}
.mast .meta{font-size:11.5px;letter-spacing:.08em;color:#6B6459}
.head{display:flex;justify-content:space-between;align-items:flex-end;margin:22px 0 18px}
h1{font-size:40px;line-height:1.2;letter-spacing:-.01em}
.head .sc{display:flex;align-items:baseline;gap:14px}
.head .sc .t{font-size:16px;font-weight:700}
.head .sc .n{font-size:40px;line-height:1}
.head .sc .clk{font-size:12px;color:#6B6459;margin-right:10px}
figure img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;background:#000;border:1px solid #D8D0C0}
figcaption{font-size:11.5px;color:#6B6459;margin-top:9px;line-height:1.75;border-right:2px solid #D8D0C0;padding-right:10px}
.legend{display:flex;align-items:center;gap:14px;margin-top:22px;font-size:11.5px;color:#6B6459}
.legend .lg{display:flex;align-items:center;gap:6px}
.legend .lgnote{margin-right:auto;letter-spacing:.06em;color:#8A8272}
.band{display:grid;grid-template-columns:repeat(5,1fr);margin-top:8px;border-top:2px solid #14161A;border-bottom:1px solid #D8D0C0}
.band .c{padding:16px 14px 18px;border-left:1px solid #E4DDCF}
.band .c:first-child{border-left:0}
.band .k{font-size:11px;letter-spacing:.1em;color:#6B6459}
.band .v{margin-top:7px;display:flex;align-items:baseline;gap:9px}
.band .v b{font-size:30px;line-height:1}
.band .v s{text-decoration:none;font-size:14px;color:#8A8272}
.band .d{font-size:11px;color:#8A8272;margin-top:6px;line-height:1.6}
.band .d.warn{color:#8C1D2B}
h2{font-size:21px;margin:38px 0 5px}
.def{font-size:12.5px;color:#6B6459;line-height:1.8;margin-bottom:14px;max-width:86ch}
table{width:100%;border-collapse:collapse;font-size:14px}
th{font-size:11px;letter-spacing:.1em;color:#6B6459;font-weight:400;text-align:right;padding:8px 6px;border-bottom:1.5px solid #14161A}
td{padding:11px 6px;border-bottom:1px solid #E4DDCF}
td.n{font-family:'NMono';font-weight:700;font-size:15px}
td.rc{white-space:nowrap}
.bar{height:5px;background:#E4DDCF;width:86px;display:inline-block;vertical-align:middle;margin-left:10px}
.bar i{display:block;height:5px;background:#8C1D2B}
.fm{display:flex;gap:16px;align-items:baseline;border:1px solid #D8D0C0;border-right:4px solid #1B2B5A;padding:14px 16px;margin-top:20px;background:#FBF8F2}
.fm b{font-size:15px;white-space:nowrap}
.fm .s{font-size:12px;color:#6B6459;line-height:1.75}
.wgrid{display:grid;grid-template-columns:1fr 1fr;gap:0 40px;margin-top:10px}
.wk{padding:15px 0;border-bottom:1px solid #E4DDCF;display:flex;gap:13px}
.wk .r{font-size:25px;color:#B7AE9C;line-height:1;width:28px;flex:none}
.wk .t{font-size:15.5px;font-weight:700;line-height:1.4}
.wk .x{font-size:16px;margin-top:5px}
.wk .x s{text-decoration:none;font-family:'NAr';font-weight:400;font-size:11.5px;color:#6B6459;margin-right:8px}
.wk .b{font-size:11.5px;color:#6B6459;margin-top:5px;line-height:1.7}
.foot{margin-top:34px;border-top:1.5px solid #14161A;padding-top:13px;font-size:11.5px;color:#6B6459;line-height:1.9}
.foot b{color:#8C1D2B}

.compnote{margin-top:26px;padding-top:12px;border-top:1px solid #E4DDCF;font-size:11.5px;line-height:1.8;color:#6B6459}
.compnote b{color:#8C1D2B;font-weight:700}
"""


def b_body():
    band = ''.join(
        '<div class="c"><div class="k">%s</div><div class="v"><b class="num">%s</b>%s</div>'
        '<div class="d %s">%s</div></div>'
        % (k, v, ('<s class="num">%s</s>' % v2) if v2 != '—' else '', cls, d)
        for k, v, v2, d, cls in [
            ('تمريرات · كرواتيا / فرنسا', '4', '0', 'المسجّل بإيد 16 / 1', ''),
            ('تسديدات', '0', '0', 'مفيش تسديد في النافذة', ''),
            ('xG', '0.00', '0.00', 'مبني على التسديدات', ''),
            ('دقة التمرير · كرواتيا', '100%', '—', '4 من 4', ''),
            ('سرعة الكرة', '—', '—', 'غير موثوقة: مواقع منحرفة 30–35 وحدة', 'warn'),
        ])
    rows = ''.join('<tr><td>%s</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td>'
                   '<td class="rc"><span class="num">%s</span><span class="bar"><i style="width:%d%%"></i></span></td></tr>'
                   % (lab, v, r, m, p, rc, bw) for en, lab, v, r, m, p, rc, bw in CMP)
    wk = ''.join('<div class="wk"><div class="r num">%d</div><div><div class="t">%s</div>'
                 '<div class="x num">%s<s>xG / مباراة · %s حالة · ثقة %s</s></div><div class="b">%s</div></div></div>'
                 % (i, t, x, c, cf, basis) for i, (t, x, c, cf, basis) in enumerate(WEAK, 1))
    return """
<div class="wrap">
 <div class="mast"><div class="brand">SCOUTLAB · تقرير مباراة</div>
  <div class="meta">مباراة 8658 · نهائي كأس العالم 2018 · موسكو</div></div>
 <div class="head">
  <h1>فرنسا × كرواتيا</h1>
  <div class="sc"><span class="t">فرنسا</span><span class="n num">0 – 0</span><span class="t">كرواتيا</span>
   <span class="clk">الدقيقة <span class="num">00:36</span></span></div>
 </div>
 <figure><img src="data:image/png;base64,%s" alt="">
  <figcaption>الفيديو 33.6 ثانية، والتتبع 40.3 ثانية: الفيديو أسرع 1.20 مرة من الزمن الحقيقي والصفحة بتوزّع الزمن بالتناسب. المربّعات والميني-ماب مرسومين جوه الفيديو من وحدة الرؤية، مش من الصفحة.</figcaption></figure>

 <div class="legend"><span class="lg">%s كرواتيا</span><span class="lg">%s فرنسا</span><span class="lgnote">ترتيب الأرقام في الشريط</span></div>
 <div class="band">%s</div>

 <h2>الفيديو مقابل المسجّل بإيد</h2>
 <div class="def">نفس النافذة (0 إلى 40 ثانية). التطابق بالزمن (±3 ث) والفريق والنوع فقط — المواقع مش بتتقارن لأن مواقع الفيديو منحرفة. تقدير أولي على نافذة قصيرة، مش رقم دقة رسمي.</div>
 <table>
  <tr><th>نوع الحدث</th><th>الفيديو</th><th>المسجّل بإيد</th><th>متطابق</th><th>precision</th><th>recall</th></tr>
  %s
 </table>
 <div class="fm"><b>التشكيل: غير مسجّل (مجهول)</b>
  <div class="s">الفيديو استنتج <span class="num">4-3-3</span> (0.94) و<span class="num">2-3-5</span> (0.96) من متوسط المراكز في 42 ثانية، مش معلن ومش مربوط بفريق.</div></div>

 <h2>نقاط الضعف — مرتبة بتأثيرها على النتيجة</h2>
 <div class="def">الترتيب بالـ xG المستقبَل لكل مباراة. عدد الحالات = التسديدات أو الأحداث اللي الرقم مبني عليها. الفئات بتتداخل فالأرقام مش بتتجمع.</div>
 <div class="wgrid">%s</div>

 <div class="foot"><b>حدود:</b> %s %s %s %s<br>
  الداتا تحت اتفاقية StatsBomb Public Data User Agreement — للبحث والتحليل، وممنوع إعادة التوزيع.</div>
 <div class="compnote"><b>الاتجاه ب · الملف</b> — للقراءة قبل المباراة أو بعدها: ورقة واحدة مرتبة، الفيديو صورة كبيرة في أولها، وكل رقم في جدول مسطر.
  التكلفة: مابيتقريش من متر، والأرقام صغيرة وقت اللعب؛ بيحتاج دقيقة تركيز.</div>
</div>
""" % (VIDEO, CHIP_HR, CHIP_FR, band, rows, wk, LIMITS[0], LIMITS[1], LIMITS[2], LIMITS[3])


# =====================================================================
# C — الغرفة
# =====================================================================
C_CSS = FONTS + CHIPS + """
*{margin:0;padding:0;box-sizing:border-box}
body{background:#0A120F;color:#E6EFE9;font-family:'NAr';-webkit-font-smoothing:antialiased}
.num{font-family:'NMono';font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.top{display:flex;align-items:center;justify-content:space-between;height:56px;padding:0 26px;border-bottom:1px solid #17251F;background:#0C1713}
.top .l{display:flex;align-items:center;gap:11px;font-size:15px}
.live{font-size:10.5px;letter-spacing:.13em;color:#45D6A4;border:1px solid #1E4A3B;background:#0E241C;padding:4px 9px;border-radius:3px}
.grid{display:grid;grid-template-columns:292px minmax(0,1fr) 352px;gap:1px;background:#17251F;align-items:stretch}
.pan{background:#0C1713;padding:18px 20px}
h3{font-size:10.5px;letter-spacing:.15em;color:#6E8A7C;font-weight:400;margin-bottom:12px}
.row{padding:11px 0;border-bottom:1px solid #14211C}
.row .k{font-size:11.5px;color:#9DB3A7}
.row .v{display:flex;align-items:flex-end;gap:8px;margin-top:3px}
.row .v b{font-size:31px;line-height:1}
.row .v s{text-decoration:none;font-size:12.5px;color:#5F7A6C}
.row .v .u{display:flex;flex-direction:column;gap:2px}
.row .v .u i{font-style:normal;font-size:9.5px;color:#5F7A6C;letter-spacing:.03em}
.row .d{font-size:10px;color:#6E8A7C;margin-top:5px}
.mb{height:3px;background:#14211C;margin-top:7px;position:relative}
.mb{display:flex;justify-content:flex-start}
.mb i{height:3px;background:#45D6A4;display:block}
.center{background:#0C1713;padding:18px 20px}
img.shot{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;background:#000;border:1px solid #1B2C25}
.cap{font-size:10.5px;color:#6E8A7C;margin-top:7px;line-height:1.7}
table{width:100%;border-collapse:collapse;margin-top:4px}
th{font-size:10px;letter-spacing:.09em;color:#6E8A7C;font-weight:400;text-align:right;padding:6px 0 7px;border-bottom:1px solid #1B2C25}
td{padding:8px 0;border-bottom:1px solid #14211C;font-size:12.5px}
td.n{font-family:'NMono';font-weight:700;font-size:13px}
.tag{font-size:10px;color:#8FA89B;border:1px solid #1E332B;padding:1px 5px;border-radius:2px;margin-right:6px}
.card{border:1px solid #1B2C25;padding:13px 14px;margin-bottom:12px}
.card .big{font-size:18px;font-weight:700}
.card .s{font-size:11px;color:#6E8A7C;margin-top:6px;line-height:1.8}
.wk{padding:10px 0;border-bottom:1px solid #14211C}
.wk .h{display:flex;justify-content:space-between;align-items:baseline;gap:10px}
.wk .t{font-size:12.5px;line-height:1.45}
.wk .x{font-size:13px;flex:none}
.wk .b{height:4px;background:#14211C;margin-top:7px;display:flex;justify-content:flex-start}
.wk .b i{height:4px;background:#C8102E}
.wk .m{font-size:10.5px;color:#6E8A7C;margin-top:5px}
.limits{grid-column:1/-1;background:#0C1713;padding:14px 26px;font-size:11px;color:#7E988B;line-height:1.9;border-top:1px solid #17251F}
.limits b{color:#E4556B}
.limits span{display:inline-block;margin-left:16px}

.compnote{padding:12px 26px 16px;font-size:11.5px;line-height:1.8;color:#7E988B;border-top:1px solid #17251F}
.compnote b{color:#BFD6C9;font-weight:700}
"""


def c_body():
    def cell(k, v, d, fill=None, mark=None):
        bar = ''
        if fill is not None:
            bar = '<div class="mb"><i style="width:%d%%"></i></div>' % fill
        return ('<div class="row"><div class="k">%s</div><div class="v">'
                '<b class="num">%s</b></div><div class="d">%s</div>%s</div>' % (k, v, d, bar))
    counters = ''.join([
        cell('تمريرات · كرواتيا', '4', 'المسجّل بإيد 16 · فرنسا 0', 25, 100),
        cell('تسديدات · كرواتيا', '0', 'المسجّل بإيد 0 · فرنسا 0', 0, None),
        cell('xG · كرواتيا', '0.00', 'المسجّل بإيد 0.00', 0, None),
        cell('دقة التمرير · كرواتيا', '100%', '4 من 4 · فرنسا مفيش تمريرات'),
        cell('Pressures · كرواتيا', '0', 'المسجّل بإيد 0 · فرنسا 8', 0, 100),
        cell('سرعة الكرة', '—', 'غير موثوقة: مواقع منحرفة 30–35 وحدة'),
    ])
    cmp_rows = ''.join(
        '<tr><td>%s<span class="tag" style="float:left">%s</span></td><td class="n">%s</td><td class="n">%s</td>'
        '<td class="n">%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (lab, en, v, r, m, p, rc)
        for en, lab, v, r, m, p, rc, bw in CMP)
    wk = ''.join(
        '<div class="wk"><div class="h"><div class="t"><span class="tag">%d</span>%s</div><div class="x num">%s</div></div>'
        '<div class="b"><i style="width:%d%%"></i></div><div class="m">%s حالة · ثقة %s</div></div>'
        % (i, t, x, round(float(x) / 0.27 * 100), c, cf) for i, (t, x, c, cf, basis) in enumerate(WEAK, 1))
    lim = ''.join('<span>%s</span>' % l for l in LIMITS)
    return """
<div class="top"><div class="l">%s<b>فرنسا</b><span style="color:#4C6157">×</span>%s<b>كرواتيا</b>
 <span style="font-size:11px;color:#6E8A7C">نهائي كأس العالم 2018 · مباراة 8658</span></div>
 <div class="l"><span class="num" style="font-size:19px">00:36</span><span class="live">الفيديو متوصّل</span></div></div>
<div class="grid">
 <div class="pan"><h3>العدّادات · كرواتيا (فرنسا بين قوسين)</h3>%s</div>
 <div class="center">
  <img class="shot" src="data:image/png;base64,%s" alt="">
  <div class="cap">الفيديو 33.6 ث · التتبع 40.3 ث · الفيديو أسرع 1.20 مرة · المربّعات والميني-ماب جوه الفيديو من وحدة الرؤية</div>
  <h3 style="margin-top:16px">الفيديو مقابل المسجّل بإيد · 0 إلى 40 ث</h3>
  <table>
   <tr><th>نوع الحدث</th><th>الفيديو</th><th>مسجّل</th><th>متطابق</th><th>P</th><th>R</th></tr>
   %s
  </table>
  <div class="cap">التطابق بالزمن (±3 ث) والفريق والنوع فقط؛ المواقع مش بتتقارن. تقدير أولي على نافذة قصيرة.</div>
 </div>
 <div class="pan">
  <h3>التشكيل</h3>
  <div class="card"><div class="big">غير مسجّل (مجهول)</div>
   <div class="s">الفيديو استنتج <span class="num">4-3-3</span> (0.94) و<span class="num">2-3-5</span> (0.96) من متوسط المراكز في 42 ثانية — استنتاج مش معلن، ومش مربوط بفريق.</div></div>
  <h3>نقاط الضعف · مرتبة بالـ xG المستقبَل</h3>%s
 </div>
 <div class="limits"><b>حدود:</b>%s</div>
 <div class="compnote"><b>الاتجاه ج · الغرفة</b> — لغرفة التحليل على شاشة عريضة: عمود عدّادات ثابت، فيديو كبير، والتشكيل ونقاط الضعف على اليمين.
  التكلفة: أعلى كثافة وأكتر تفاصيل؛ على الموبايل بيتحوّل لستاك طويل، وبيحتاج شاشة 1300 بكسل فأكتر.</div>
</div>
""" % (CHIP_FR, CHIP_HR, counters, VIDEO, cmp_rows, wk, lim)


out = pathlib.Path('/downloads/scoutlab/design')
for name, css, body, title in (
    ('A_broadcast', A_CSS, a_body(), 'A · البث'),
    ('B_dossier', B_CSS, b_body(), 'B · الملف'),
    ('C_room', C_CSS, c_body(), 'C · الغرفة'),
):
    html = HEAD.replace('__TITLE__', title).replace('__CSS__', css).replace('__BODY__', body)
    (out / (name + '.html')).write_text(html, encoding='utf-8')
    print(name, len(html))
