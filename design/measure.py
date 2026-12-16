"""يقيس ارتفاع المحتوى الحقيقي لكل اتجاه تصميم (لسكرين شوت بالمقاس)."""
import pathlib, subprocess, re

PROBE = ("<script>window.onload=function(){"
         "var els=[].slice.call(document.body.children).filter(function(e){return e.tagName!=='SCRIPT'});"
         "var last=els[els.length-1];var r=last.getBoundingClientRect();"
         "document.title='H'+Math.ceil(r.bottom+window.scrollY)+'W'+document.documentElement.scrollWidth}"
         "</script>")

for name in ('A_broadcast', 'B_dossier', 'C_room'):
    src = pathlib.Path('/downloads/scoutlab/design/%s.html' % name)
    tmp = pathlib.Path('/tmp/%s_probe.html' % name)
    tmp.write_text(src.read_text(encoding='utf-8').replace('</body>', PROBE + '</body>'), encoding='utf-8')
    dom = subprocess.run(['google-chrome', '--headless=new', '--no-sandbox', '--disable-gpu',
                          '--window-size=1440,1200', '--virtual-time-budget=4000', '--dump-dom',
                          'file://%s' % tmp], capture_output=True, text=True).stdout
    m = re.search(r'<title>(H\d+W\d+)</title>', dom)
    print(name, m.group(1) if m else 'NO TITLE')
