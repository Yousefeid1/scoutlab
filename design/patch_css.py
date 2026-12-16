import pathlib

ADD = """  .tblwrap>table{table-layout:auto;min-width:560px}
  .tblwrap td,.tblwrap th{white-space:normal}
"""

for f in ('scoutlab/theme.py', 'scoutlab/web/templates/theme.css'):
    p = pathlib.Path(f)
    s = p.read_text(encoding='utf-8')
    if '.tblwrap>table{table-layout:auto' not in s and '  .tblwrap>table{min-width:640px}\n' in s:
        s = s.replace("  .tblwrap>table{min-width:640px}\n", "  .tblwrap>table{min-width:640px}\n" + ADD)
        p.write_text(s, encoding='utf-8')
        print('patched', f)
    else:
        print('skip', f)
