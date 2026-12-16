"""ثيم واحد للمنتج (اتجاه «غرفة التحليل»): نفس ألوان صفحة المباراة في تقرير HTML و PDF."""
import base64
import pathlib

_FD = pathlib.Path(__file__).resolve().parent.parent / "assets" / "fonts"


def _b(name: str) -> str:
    try:
        return base64.b64encode((_FD / name).read_bytes()).decode()
    except OSError:
        return ""


REPORT_CSS = """
@font-face{font-family:'NAr';src:url(data:font/ttf;base64,@@AR@@) format('truetype');font-weight:400}
@font-face{font-family:'NAr';src:url(data:font/ttf;base64,@@ARB@@) format('truetype');font-weight:700}
@font-face{font-family:'NMono';src:url(data:font/ttf;base64,@@MO@@) format('truetype');font-weight:400}
@font-face{font-family:'NMono';src:url(data:font/ttf;base64,@@MOB@@) format('truetype');font-weight:700}
@page { size: A4; margin: 13mm 12mm 14mm 12mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; overflow-x:hidden; }
body { font-family:'NAr','Noto Sans Arabic',sans-serif; direction:rtl; background:#0A120F; color:#E6EFE9;
       font-size:10.6pt; line-height:1.75; margin:0; }
bdi { font-family:'NMono','NAr'; font-weight:700; font-variant-numeric:tabular-nums; letter-spacing:-.02em; }
h1 { font-size:23pt; margin:0 0 6px; line-height:1.3; color:#E6EFE9; }
h2 { font-size:12pt; font-weight:400; letter-spacing:.14em; color:#45D6A4; margin:22px 0 10px;
     padding-top:8px; border-top:1px solid #1B2C25; break-after:avoid; }
h3 { font-size:11pt; color:#9DB3A7; letter-spacing:.06em; margin:14px 0 5px; break-after:avoid; font-weight:700; }
.sub { color:#9DB3A7; font-size:10pt; }
.banner { background:#12211B; border:1px solid #26453A; border-right:5px solid #E4556B; padding:12px 16px;
          margin:10px 0; font-size:11.4pt; line-height:1.95; color:#F2F6F4; break-inside:avoid; }
.banner b { color:#FFFFFF; font-weight:700; }
.banner .lbl { color:#E4556B; font-weight:700; }
.banner ul { margin:8px 0 0; padding-inline-start:20px; }
.banner li { margin:4px 0; }
.card { background:#0C1713; border:1px solid #1B2C25; padding:9px 13px; margin:8px 0; break-inside:avoid; }
.card.threat { border-right:3px solid #E4556B; } .card.weak { border-right:3px solid #45D6A4; }
.card.style { border-right:3px solid #6E8A7C; }
.tag { display:inline-block; font-size:8.6pt; padding:0 7px; border-radius:2px; color:#08120E; margin-left:6px; font-weight:700; }
.tag.threat { background:#E4556B } .tag.weak { background:#45D6A4 } .tag.style { background:#9DB3A7 }
.rec { color:#E6EFE9; margin-top:3px; } .rec b { color:#45D6A4 }
.ev { font-size:8.8pt; color:#9DB3A7; }
.conf { font-size:8.8pt; color:#E0B25C; }
table { border-collapse:collapse; width:100%; font-size:9.4pt; margin:6px 0 12px; table-layout:fixed; }
td, th { overflow-wrap:anywhere; word-break:normal; }
bdi { white-space:nowrap; }
td bdi, th bdi, .tblwrap bdi { white-space:normal; }
td bdi.numc, .numc { white-space:nowrap; }
.numc { unicode-bidi:isolate; direction:ltr; font-variant-numeric:tabular-nums; }
.split table td:first-child, .split table th:first-child { width:40%; }
.split table td:last-child { color:#9DB3A7; }
tr { break-inside:avoid; }
thead { display:table-header-group; }
tbody tr:first-child td { border-top:0; }
th, td { border-bottom:1px solid #1B2C25; padding:4px 7px; text-align:right; }
th { color:#6E8A7C; font-weight:400; letter-spacing:.08em; font-size:8.6pt; border-bottom:1px solid #2A3A33; }
td { color:#E6EFE9; }
figure { margin:10px 0; text-align:center; break-inside:avoid; } figure img { max-width:100%; }
figcaption { font-size:8.8pt; color:#6E8A7C; margin-top:4px; }
.def { font-size:9.2pt; color:#9DB3A7; background:#0C1713; border:1px solid #14211C; padding:7px 11px; margin:6px 0; line-height:2.0; word-break:keep-all; }
.two { display:grid; grid-template-columns:1fr 1fr; gap:14px; } .two > div { min-width:0; overflow:hidden; }
.two table { width:100%; table-layout:fixed; }
.plan li { margin-bottom:6px; }
.foot { margin-top:18px; border-top:1px solid #1B2C25; padding-top:8px; font-size:8.8pt; color:#6E8A7C; }
.foot img { height:30px; vertical-align:middle; margin-left:10px; }
.fmrow { border-bottom:1px solid #14211C; padding:6px 0; }
.fmrow .d { color:#6E8A7C; font-size:8.8pt; }
.fmrow .f { font-family:'NMono','NAr'; font-weight:700; }
.bul { margin:6px 0 0; padding-inline-start:20px; font-size:9.4pt; color:#9DB3A7; line-height:1.9; }
.bul li { margin:3px 0; }
.pb { break-before:page; }

html,body{max-width:100%;overflow-x:hidden}
@media screen{body{padding:22px 28px}}
@media screen and (max-width:760px){body{padding:14px 14px 24px}}
.tblwrap{max-width:100%;overflow-x:auto;overflow-y:hidden;-webkit-overflow-scrolling:touch;scrollbar-width:thin;scrollbar-color:#3A5148 transparent;padding-bottom:2px}
.tblwrap::-webkit-scrollbar{height:8px}
.tblwrap::-webkit-scrollbar-thumb{background:#3A5148;border-radius:4px}
.tblwrap::-webkit-scrollbar-track{background:#101B17}
.tblhint{display:none}
td,th{overflow-wrap:anywhere}
.tblwrap td bdi,.tblwrap th bdi{overflow-wrap:anywhere;word-break:break-word}
.n,.numc,td.n,th.n{unicode-bidi:isolate;direction:ltr}
@media (max-width:760px){
  .tblwrap>table{min-width:640px}
  figure{overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:thin;direction:ltr}
  figcaption{direction:rtl;text-align:right}
  figure img{min-width:560px}
  .tblwrap>table{table-layout:auto;min-width:560px}
  .tblwrap td,.tblwrap th{white-space:normal}
  .tblhint{display:block;font-size:8.6pt;color:#8FA79B;margin:2px 0 10px}
  table.vt{min-width:0}
  table.vt,table.vt tbody,table.vt tr,table.vt td{display:block;width:auto}
  table.vt thead{display:none}
  table.vt tr{display:grid;grid-template-columns:1fr 1fr;gap:2px 10px;border-bottom:1px solid #1B2C25;padding:9px 0}
  table.vt td{white-space:normal;font-size:9.2pt}
  table.vt td:first-child{grid-column:1/-1;font-weight:700;font-size:10pt;margin-bottom:2px}
  table.vt td:last-child{grid-column:1/-1;margin-top:5px}
  table.vt td[data-l]::before{content:attr(data-l) " ";color:#9DB3A7;font-size:8.4pt}
  table.vt .tag{white-space:normal}
}
@media print{.tblwrap{overflow:visible}.tblhint{display:none}}
""".replace("@@AR@@", _b("NotoSansArabic-Regular.ttf")).replace("@@ARB@@", _b("NotoSansArabic-Bold.ttf")) \
   .replace("@@MO@@", _b("DejaVuSansMono.ttf")).replace("@@MOB@@", _b("DejaVuSansMono-Bold.ttf"))
