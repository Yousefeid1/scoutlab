import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/web/templates/replay.html')
s = p.read_text(encoding='utf-8')
head, rest = s.split('<script>', 1)
rest = '<script>' + rest

NEW = '''{% extends "base.html" %}
{% block title %}المباراة | ScoutLab{% endblock %}
{% block nav_match %}on{% endblock %}
{% block body %}
<style>
.statusbar{display:flex;align-items:center;gap:10px;font-size:13px;color:var(--mut);padding:2px 0 12px;flex-wrap:wrap}
.mhead{display:flex;align-items:flex-end;justify-content:space-between;gap:14px;flex-wrap:wrap;
  padding:14px 0 16px;border-bottom:1px solid var(--line);margin-bottom:16px}
.mhead .side{display:flex;align-items:center;gap:9px;font-size:18px;font-weight:700}
.mhead .mid{display:flex;align-items:baseline;gap:14px}
.mhead .sc{font-size:38px;line-height:1}
.mhead .clk{font-size:20px}
.mhead .fm{font-size:11.5px;color:var(--dim);font-weight:400;letter-spacing:.05em;margin-top:4px;display:block}
.mgrid{display:grid;grid-template-columns:290px minmax(0,1fr) 336px;gap:14px;align-items:start}
.mgrid>*{min-width:0}
.rail{background:var(--pan);border:1px solid var(--line);padding:14px 16px}
.rail>h3,.side>h3{margin:0 0 10px;font-size:11px;font-weight:400;letter-spacing:.15em;color:var(--dim)}
.rail .legend{display:flex;gap:12px;font-size:11px;color:var(--dim);margin-bottom:6px;flex-wrap:wrap}
.rail .legend span{display:flex;align-items:center;gap:5px}
table.st{width:100%}
table.st tr{display:grid;grid-template-columns:1fr 1fr;gap:0 10px;padding:10px 0;border-bottom:1px solid var(--line2)}
table.st td{border:0;padding:0;font-size:14px}
table.st td.l{grid-column:1/-1;order:-1;font-size:11px;color:var(--dim);letter-spacing:.05em;margin-bottom:3px}
table.st td.v{font-family:'NMono';font-weight:700;font-size:29px;line-height:1.1;letter-spacing:-.02em}
table.st td.v:last-child{text-align:left;color:var(--mut)}
table.st tr.dim td.v{opacity:.45;font-size:20px}
.stage{background:var(--pan);border:1px solid var(--line);padding:14px 16px}
.side{background:var(--pan);border:1px solid var(--line);padding:14px 16px}
#vwrap{position:relative;line-height:0;background:#000;overflow:hidden;border:1px solid var(--line)}
#vwrap video{width:100%;height:auto;display:block}
#vwrap canvas{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.vwait{background:var(--pan2);border:1px dashed var(--line);padding:18px;text-align:center}
.vwait .box{aspect-ratio:16/9;max-height:240px;margin:0 auto 10px;background:#000;color:var(--mut);
  display:flex;align-items:center;justify-content:center;font-weight:700;font-size:1.1rem;border:1px solid var(--line)}
.chk{display:flex;gap:8px;justify-content:center;align-items:center;font-size:13px;margin:3px 0}
.ok{color:var(--ok)}.no{color:var(--warn)}
#eval table{margin-top:6px}
#eval{overflow-x:auto}
#eval .cap{font-size:11.5px;color:var(--dim);margin-top:8px;line-height:1.8}
.note{font-size:12.5px;color:var(--mut);line-height:1.8}
.warnbox{background:#1A0F12;border:1px solid #5A2430;border-right:4px solid var(--warn);
  padding:10px 13px;font-size:13px;color:#F0DDE0;margin:0 0 12px}
input[type=range]{width:100%;accent-color:var(--ok);padding:0;background:none;border:0}
.rate{display:inline-block;min-width:2.6em;text-align:center;font-family:'NMono';font-weight:700;
  padding:1px 6px;border-radius:2px;color:#08120E}
table.pl{width:100%}
table.pl td,table.pl th{text-align:center}
table.pl td:first-child,table.pl th:first-child{text-align:right}
.feed div{padding:6px 0;border-bottom:1px solid var(--line2);font-size:13px}
.feed .goal{color:var(--warn);font-weight:700}
.ins{border-right:3px solid var(--dim);padding:8px 12px;margin:8px 0;background:var(--pan2);font-size:13px;line-height:1.8}
.ins.threat{border-color:var(--warn)}.ins.weak{border-color:var(--ok)}
svg{width:100%;height:auto;display:block}
details{margin-top:10px}summary{cursor:pointer;color:var(--ok);font-weight:700;font-size:13px}
.below{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
.below>*{min-width:0}
@media(max-width:1100px){
  .mgrid{grid-template-columns:minmax(0,1fr) 320px}
  .rail{grid-column:1/-1;order:2;display:block;padding:10px 0 0;background:none;border:0}
  .stage{order:1}
  .side{order:3}
  .rail>h3,.rail .legend{margin:0 0 6px}
  .rail table.st{display:flex;gap:0;overflow-x:auto;border-top:1px solid var(--line)}
  .rail table.st tr{flex:0 0 auto;min-width:118px;border-bottom:0;border-left:1px solid var(--line2);padding:10px 12px}
  table.st td.v{font-size:26px}
}
@media(max-width:760px){
  .mgrid{grid-template-columns:1fr}
  .side{order:3}
  .mhead{gap:10px}
  .mhead .sc{font-size:30px}
  .below{grid-template-columns:1fr}
  .stage{padding:10px}
  table.st td.v{font-size:26px}
}
</style>

<h1 style="font-size:19px;margin:0 0 2px">صفحة المباراة</h1>
<div class="statusbar" id="statusbar"><span class="muted">بيتحقق من مصدر الفيديو...</span></div>

<div class="mhead">
  <div><div class="side"><span class="chip fr"></span><span id="hn">-</span></div><span class="fm" id="hf">التشكيل: —</span></div>
  <div class="mid"><span class="sc num" id="sc">- : -</span><span class="clk num" id="clk">--:--</span></div>
  <div style="text-align:left"><div class="side"><span id="an">-</span><span class="chip chk"><i></i><i></i><i></i><i></i></span></div><span class="fm" id="af">التشكيل: —</span></div>
</div>

<div id="vlimits" class="honest" style="display:none"></div>

<div class="mgrid">
  <div class="rail" id="vidcard-rail">
    <h3>العدّادات</h3>
    <div class="legend"><span><span class="chip fr"></span> فرنسا</span><span><span class="chip chk"><i></i><i></i><i></i><i></i></span> كرواتيا</span></div>
    <div id="cnote" class="warnbox" style="display:none"></div>
    <table class="st" id="stats"></table>
    <div id="ballspeed" class="note" style="margin-top:10px">سرعة الكرة: —</div>
    <div id="basis" class="note" style="margin-top:4px"></div>
  </div>

  <div class="stage">
    <div id="vwait" class="vwait">
      <div class="box">⏳ في انتظار مصدر الفيديو</div>
      <p><b>الصفحة شغالة، بس مفيش فيديو متوصّل لسه.</b> أول ما وحدة الفيديو تحط مخرجاتها في المكان الصحيح، المباراة الحقيقية هتشتغل هنا ومعاها مربعات التتبع، والعدّادات جنبها هتتحدّث لحظيًا. مفيش رسمة ملعب بديلة.</p>
      <div id="vchecks"></div>
      <p class="note">المكان: <bdi>video_data/&lt;key&gt;/</bdi> ويحتوي <bdi>manifest.json</bdi> و<bdi>match.mp4</bdi> و<bdi>events.json</bdi> و<bdi>tracking.json</bdi>. العقد كامل في <bdi>docs/VIDEO_CONTRACT.md</bdi>.</p>
      <button class="alt" id="vrecheck">إعادة الفحص</button>
    </div>
    <div id="vready" style="display:none">
      <div id="vsyn" class="warnbox" style="display:none"><b>مصدر تجريبي صناعي:</b> فيديو وتتبع مولّدين لاختبار الصفحة، مش مباراة حقيقية.</div>
      <div id="vwrap"><video id="vid" controls playsinline preload="auto"></video><canvas id="ov"></canvas></div>
      <div class="note" style="margin-top:8px">المربعات = لاعبين (أزرق: صاحب الأرض، أحمر: الضيف). شفافية أقل وخط متقطّع = ثقة منخفضة. الدايرة الصفرا = الكرة.</div>
      <label style="display:flex;gap:8px;align-items:center;font-size:12.5px;margin:10px 0 4px">
        <input type="checkbox" id="ovtoggle" style="width:auto"> ارسم مربعات التتبع بتاعتنا فوق الفيديو
        <span class="muted" id="ovnote"></span></label>
      <div class="note" id="scalenote"></div>
      <div id="eval" style="margin-top:14px"></div>
      <label style="margin-top:12px">أقل ثقة مقبولة للحدث: <b class="num" id="mcv">0.00</b></label>
      <input type="range" id="minconf" min="0" max="100" value="0">
      <div class="note" id="vstream" style="margin-top:6px"></div>
      <div class="note" id="vref"></div>
    </div>
  </div>

  <div class="side">
    <h3>نقاط الضعف والاستنتاجات</h3>
    <select id="focus" style="width:auto;display:inline-block;margin-bottom:10px"></select>
    <div id="ins"><div class="note">بينتظر الفيديو.</div></div>
    <div class="note" style="margin-top:8px">الاستنتاجات بتبدأ بعد 15 دقيقة لعب وبتتقارن بمتوسط فرق البطولة، وثقتها منخفضة لحد ما العينة تكبر.</div>
  </div>
</div>

<div class="below">
  <div class="panel"><h3>xG التراكمي</h3><svg id="xg" viewBox="0 0 300 120"></svg></div>
  <div class="panel"><h3>أحداث مهمة</h3><div class="feed" id="feed"></div></div>
</div>

<div class="panel"><h3>تقييم اللاعبين (لحد اللحظة دي)</h3>
  <div class="two eq" id="ratings"><div class="note">بينتظر الفيديو.</div></div>
  <div class="note" style="margin-top:8px">التقييم من صيغة ScoutLab مبسطة بتعتمد على الأحداث (تمريرات، تقدّم، فرص، دفاع، خسارة كرة) وبيبدأ من 6.0.
  <b>مش تقييم رسمي ومش معايَر لسه</b>، وبيعتمد على جودة أحداث الفيديو. الصيغة في <bdi>scoutlab/ratings.py</bdi>.</div></div>

<details class="panel"><summary>إيه معنى كل رقم؟</summary>
<p class="note" style="margin-top:8px"><b>تمريرات</b>: ناجحة من إجمالي المحاولات (من أحداث الفيديو). <b>تسديدات</b> و<b>xG</b>: xG احتمال إن التسديدة تبقى هدف.
<b>مراوغات</b>: ناجحة من المحاولات. <b>سرعة الكرة</b>: من تتبع الكرة بإحداثيات الملعب (لو التتبع مش بيدّي إحداثيات الملعب بنكتب إنها غير متاحة).
<b>PPDA</b>: تمريرات الخصم لكل تدخل دفاعي، أقل = ضغط أقوى. الشرح الكامل في <bdi>docs/EXPLAINED_AR.md</bdi>.</p></details>

'''

# keep the JS, but the ratings wrapper class changed from .two.eq -> still .two.eq (kept)
p.write_text(NEW + rest, encoding='utf-8')
print('rewritten', len(NEW), len(rest))
