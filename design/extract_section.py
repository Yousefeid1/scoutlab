import pathlib, re

h = pathlib.Path('/downloads/scoutlab/samples/congo_dr_before_egypt.html').read_text(encoding='utf-8')
i = h.find('بيفرّق اللي كسب')
seg = h[max(0, i - 200): i + 2600]
seg = re.sub(r'<img[^>]*>', '[IMG]', seg)
style = re.search(r'<style>(.*?)</style>', h, re.S).group(1)
pathlib.Path('/tmp/winners_section.html').write_text(
    '<!doctype html><html dir="rtl"><head><meta charset="utf-8"><style>' + style + '</style></head><body>'
    + seg + '</body></html>', encoding='utf-8')
print('extracted', len(seg))
