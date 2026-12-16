import pathlib, re

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')
n = s.count('rows = [[m["match_date"], ')
s = s.replace('rows = [[m["match_date"], ', 'rows = [[_d(m["match_date"]), ')
p.write_text(s, encoding='utf-8')
print('date rows patched', n)
