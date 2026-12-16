import pathlib
p = pathlib.Path('/downloads/scoutlab/scoutlab/theme.py')
s = p.read_text(encoding='utf-8')
s = s.replace("html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }",
              "html { -webkit-print-color-adjust: exact; print-color-adjust: exact; overflow-x:hidden; }")
p.write_text(s, encoding='utf-8')
print('ok')
