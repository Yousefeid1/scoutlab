import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/gaps.py')
s = p.read_text(encoding='utf-8')
start = s.index('def split_block() -> str:')
end = s.index('def source_of(', start)

NEW = '''def split_block() -> str:
    """قايستين منفصلتين، كل واحدة بجدولها وعنوان أعمدتها. مفيش صفوف مشتركة بينهم."""
    m = "".join(f"<tr><td>{a}</td><td class='ev'>{b}</td></tr>" for a, b in MEASURED)
    i = "".join(f"<tr><td>{a}</td><td class='ev'>{b}</td></tr>" for a, b in INFERRED)
    return ("<h2>المقيس مقابل المستنتج</h2>"
            "<div class='def'>قايستين منفصلتين، مش صفوف متقابلة: الجدول الأول أرقام مقيسة من حدث مسجّل في الداتا، "
            "والثاني حاجات مستنتجة من تجميع أو قاعدة. الترتيب في كل جدول مش معناه إن الصفوف ليها علاقة ببعضها.</div>"
            "<h3>أولًا: مقيس من الأحداث المسجّلة</h3>"
            "<table><tr><th style='width:34%'>الرقم</th><th>مصدره في الداتا</th></tr>"
            f"{m}</table>"
            "<h3>ثانيًا: مستنتج (مش مقيس مباشرة)</h3>"
            "<table><tr><th style='width:34%'>الحاجة</th><th>إزاي اتجابت</th></tr>"
            f"{i}</table>")


'''
s = s[:start] + NEW + s[end:]
p.write_text(s, encoding='utf-8')
print('split rewritten')
