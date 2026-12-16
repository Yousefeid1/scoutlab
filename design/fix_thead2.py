import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/gaps.py')
s = p.read_text(encoding='utf-8')
n = 0
for head in ("<th style='width:34%'>الرقم</th><th>مصدره في الداتا</th></tr>",
             "<th style='width:34%'>الحاجة</th><th>إزاي اتجابت</th></tr>"):
    if head in s:
        s = s.replace(head, "<thead><tr>" + head.replace("</tr>", "</tr></thead>"), 1)
        n += 1
p.write_text(s, encoding='utf-8')
print('thead in gaps:', n)
