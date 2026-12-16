import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/report.py')
s = p.read_text(encoding='utf-8')
old = '''    return f"<table><tr>{h}</tr>{b}</table>"'''
new = '''    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"'''
assert old in s
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')

t = pathlib.Path('/downloads/scoutlab/scoutlab/theme.py')
ts = t.read_text(encoding='utf-8')
ts = ts.replace("tr { break-inside:avoid; }",
                "tr { break-inside:avoid; }\nthead { display:table-header-group; }\ntbody tr:first-child td { border-top:0; }")
t.write_text(ts, encoding='utf-8')
print('thead ok')
