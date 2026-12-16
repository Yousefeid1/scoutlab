import base64, pathlib, re

root = pathlib.Path('/downloads/scoutlab')
FD = root / 'assets' / 'fonts'


def b64(p):
    return base64.b64encode(pathlib.Path(p).read_bytes()).decode()


CSS_NEW = '''
@font-face{font-family:'NAr';src:url(data:font/ttf;base64,@@AR@@) format('truetype');font-weight:400}
@font-face{font-family:'NAr';src:url(data:font/ttf;base64,@@ARB@@) format('truetype');font-weight:700}
@font-face{font-family:'NMono';src:url(data:font/ttf;base64,@@MO@@) format('truetype');font-weight:400}
@font-face{font-family:'NMono';src:url(data:font/ttf;base64,@@MOB@@) format('truetype');font-weight:700}
@page { size: A4; margin: 13mm 12mm 14mm 12mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family:'NAr','Noto Sans Arabic',sans-serif; direction:rtl; background:#0A120F; color:#E6EFE9;
       font-size:10.6pt; line-height:1.75; margin:0; }
.num,bdi { font-family:'NMono','NAr'; font-weight:700; font-variant-numeric:tabular-nums; letter-spacing:-.02em; }
h1 { font-size:23pt; margin:0 0 6px; line-height:1.3; color:#E6EFE9; }
h2 { font-size:12pt; font-weight:400; letter-spacing:.14em; color:#45D6A4; margin:22px 0 10px;
     padding-top:8px; border-top:1px solid #1B2C25; break-after:avoid; }
h3 { font-size:11pt; color:#9DB3A7; letter-spacing:.06em; margin:14px 0 5px; break-after:avoid; font-weight:700; }
.sub { color:#9DB3A7; font-size:10pt; }
.banner { background:#1A0F12; border:1px solid #5A2430; border-right:4px solid #E4556B; padding:10px 14px;
          margin:10px 0; font-size:10.4pt; line-height:1.85; color:#F0DDE0; break-inside:avoid; }
.banner b { color:#E4556B; }
.card { background:#0C1713; border:1px solid #1B2C25; padding:9px 13px; margin:8px 0; break-inside:avoid; }
.card.threat { border-right:3px solid #E4556B; } .card.weak { border-right:3px solid #45D6A4; }
.card.style { border-right:3px solid #6E8A7C; }
.tag { display:inline-block; font-size:8.6pt; padding:0 7px; border-radius:2px; color:#08120E; margin-left:6px; font-weight:700; }
.tag.threat { background:#E4556B } .tag.weak { background:#45D6A4 } .tag.style { background:#9DB3A7 }
.rec { color:#E6EFE9; margin-top:3px; } .rec b { color:#45D6A4 }
.ev { font-size:8.8pt; color:#9DB3A7; }
.conf { font-size:8.8pt; color:#E0B25C; }
table { border-collapse:collapse; width:100%; font-size:9.4pt; margin:6px 0 12px; }
tr { break-inside:avoid; }
th, td { border-bottom:1px solid #1B2C25; padding:4px 7px; text-align:right; }
th { color:#6E8A7C; font-weight:400; letter-spacing:.08em; font-size:8.6pt; border-bottom:1px solid #2A3A33; }
td { color:#E6EFE9; }
figure { margin:10px 0; text-align:center; break-inside:avoid; } figure img { max-width:100%; }
figcaption { font-size:8.8pt; color:#6E8A7C; margin-top:4px; }
.def { font-size:9.2pt; color:#9DB3A7; background:#0C1713; border:1px solid #14211C; padding:7px 11px; margin:6px 0; }
.two { display:grid; grid-template-columns:1fr 1fr; gap:10px; } .two > div { min-width:0; }
.plan li { margin-bottom:6px; }
.foot { margin-top:18px; border-top:1px solid #1B2C25; padding-top:8px; font-size:8.8pt; color:#6E8A7C; }
.foot img { height:30px; vertical-align:middle; margin-left:10px; }
.pb { break-before:page; }
.replace('@@AR@@', b64(FD / 'NotoSansArabic-Regular.ttf')) \
    .replace('@@ARB@@', b64(FD / 'NotoSansArabic-Bold.ttf')) \
    .replace('@@MO@@', b64(FD / 'DejaVuSansMono.ttf')) \
    .replace('@@MOB@@', b64(FD / 'DejaVuSansMono-Bold.ttf'))

p = root / 'scoutlab' / 'report.py'
s = p.read_text(encoding='utf-8')
start = s.index('CSS = """')
end = s.index('"""', start + 9) + 3
s = s[:start] + 'CSS = """' + CSS_NEW + '"""' + s[end:]
p.write_text(s, encoding='utf-8')
print('report css replaced')

# ---- charts: same style, dark surface ----
c = root / 'scoutlab' / 'charts.py'
cs = c.read_text(encoding='utf-8')
cs = cs.replace('NAVY, RED, GREY, GREEN, GOLD = "#12355b", "#c8382f", "#9aa5b1", "#2d7d46", "#d99a00"',
                'PANEL, LINE, TX, DIM = "#0C1713", "#1B2C25", "#E6EFE9", "#9DB3A7"\n'
                'NAVY, RED, GREY, GREEN, GOLD = "#5B8DEF", "#E4556B", "#6E8A7C", "#45D6A4", "#E0B25C"')
cs = cs.replace('plt.rcParams.update({"font.family": ["Noto Sans Arabic", "DejaVu Sans"], "axes.unicode_minus": False,',
                'plt.rcParams.update({"font.family": ["Noto Sans Arabic", "DejaVu Sans"], "axes.unicode_minus": False,\n'
                '    "figure.facecolor": PANEL, "axes.facecolor": PANEL, "savefig.facecolor": PANEL,\n'
                '    "text.color": TX, "axes.labelcolor": TX, "xtick.color": DIM, "ytick.color": DIM,\n'
                '    "axes.edgecolor": LINE, "grid.color": LINE,')
cs = cs.replace('facecolor="white"', 'facecolor=PANEL')
cs = cs.replace('def pitch(ax, half=False, line="#7b8794"):', 'def pitch(ax, half=False, line="#2E4A40"):')
c.write_text(cs, encoding='utf-8')
print('charts palette patched', cs.count('PANEL'))
