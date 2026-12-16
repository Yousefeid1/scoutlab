import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')
start = s.index('CSS = """')
end = s.index('"""', start + 9) + 3
s = s[:start] + 'from .theme import REPORT_CSS as CSS' + s[end:]
p.write_text(s, encoding='utf-8')
print('css swapped')

c = pathlib.Path('/downloads/scoutlab/scoutlab/charts.py')
cs = c.read_text(encoding='utf-8')
if 'PANEL, LINE, TX, DIM' not in cs:
    cs = cs.replace('NAVY, RED, GREY, GREEN, GOLD = "#12355b", "#c8382f", "#9aa5b1", "#2d7d46", "#d99a00"',
                    'PANEL, LINE, TX, DIM = "#0C1713", "#1B2C25", "#E6EFE9", "#9DB3A7"\n'
                    'NAVY, RED, GREY, GREEN, GOLD = "#5B8DEF", "#E4556B", "#6E8A7C", "#45D6A4", "#E0B25C"')
    cs = cs.replace('"axes.unicode_minus": False,',
                    '"axes.unicode_minus": False,\n'
                    '    "figure.facecolor": PANEL, "axes.facecolor": PANEL, "savefig.facecolor": PANEL,\n'
                    '    "text.color": TX, "axes.labelcolor": TX, "xtick.color": DIM, "ytick.color": DIM,\n'
                    '    "axes.edgecolor": LINE, "grid.color": LINE,')
    cs = cs.replace('facecolor="white"', 'facecolor=PANEL')
    cs = cs.replace('def pitch(ax, half=False, line="#7b8794"):', 'def pitch(ax, half=False, line="#2E4A40"):')
    c.write_text(cs, encoding='utf-8')
    print('charts patched')
else:
    print('charts already patched')
