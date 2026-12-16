import pathlib, re

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')
m = re.search(r'_LAT = re\.compile\(r".*?"\)\n', s)
assert m, 'pattern not found'
new = ('_LAT = re.compile(r"[+\\-\\u2212]?[A-Za-z0-9\\u00C0-\\u024F]'
       '[A-Za-z0-9\\u00C0-\\u024F\\.\\-\\+/%\'’ ×÷]*[A-Za-z0-9\\u00C0-\\u024F%]'
       '|[+\\-\\u2212]?[A-Za-z0-9]")\n')
s = s[:m.start()] + new + s[m.end():]
p.write_text(s, encoding='utf-8')
print('old:', m.group(0).strip()[:80])
print('new:', new.strip()[:80])
