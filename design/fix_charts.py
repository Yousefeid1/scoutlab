import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/charts.py')
s = p.read_text(encoding='utf-8')
if s.index('PANEL, LINE, TX, DIM') > s.index('plt.rcParams.update'):
    const = 'PANEL, LINE, TX, DIM = "#0C1713", "#1B2C25", "#E6EFE9", "#9DB3A7"\n'
    s = s.replace(const, '', 1)          # drop the late definition
    s = s.replace('matplotlib.use("Agg")', const + 'matplotlib.use("Agg")', 1)
    p.write_text(s, encoding='utf-8')
    print('moved constants to top')
else:
    print('already at top')
