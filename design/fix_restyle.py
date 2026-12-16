import pathlib

p = pathlib.Path('/downloads/scoutlab/design/restyle_report.py')
s = p.read_text(encoding='utf-8')

s = s.replace("""''' % (b64(FD / 'NotoSansArabic-Regular.ttf'), b64(FD / 'NotoSansArabic-Bold.ttf'),
       b64(FD / 'DejaVuSansMono.ttf'), b64(FD / 'DejaVuSansMono-Bold.ttf'))""",
""".replace('@@AR@@', b64(FD / 'NotoSansArabic-Regular.ttf')) \\
    .replace('@@ARB@@', b64(FD / 'NotoSansArabic-Bold.ttf')) \\
    .replace('@@MO@@', b64(FD / 'DejaVuSansMono.ttf')) \\
    .replace('@@MOB@@', b64(FD / 'DejaVuSansMono-Bold.ttf'))""")

s = s.replace("src:url(data:font/ttf;base64,%s) format('truetype');font-weight:400}\n@font-face{font-family:'NAr';src:url(data:font/ttf;base64,%s) format('truetype');font-weight:700}\n@font-face{font-family:'NMono';src:url(data:font/ttf;base64,%s) format('truetype');font-weight:400}\n@font-face{font-family:'NMono';src:url(data:font/ttf;base64,%s) format('truetype');font-weight:700}",
              "src:url(data:font/ttf;base64,@@AR@@) format('truetype');font-weight:400}\n@font-face{font-family:'NAr';src:url(data:font/ttf;base64,@@ARB@@) format('truetype');font-weight:700}\n@font-face{font-family:'NMono';src:url(data:font/ttf;base64,@@MO@@) format('truetype');font-weight:400}\n@font-face{font-family:'NMono';src:url(data:font/ttf;base64,@@MOB@@) format('truetype');font-weight:700}")

p.write_text(s, encoding='utf-8')
print('ok', '%s' in s.split("CSS_NEW")[1][:400])
