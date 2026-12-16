"""سكرين شوت للصفحة كاملة عند عرض معيّن. أقل من 500px شغالين عبر iframe لأن Chrome بيقلّل عرض النافذة لـ500."""
import re, subprocess, sys, pathlib
from PIL import Image

def _page(url, width, extra=''):
    if width >= 500:
        return url, ['--window-size=%d,1000' % width], url
    frame = '/tmp/frame_%d.html' % width
    pathlib.Path(frame).write_text(
        '<html><body style="margin:0"><iframe id="f" src="%s" width="%d" height="400" style="border:0"></iframe>'
        '<script>document.getElementById("f").addEventListener("load",function(){var f=this;'
        'f.style.height=f.contentDocument.documentElement.scrollHeight+"px";});</script></body></html>'
        % (url, width), encoding='utf-8')
    src = pathlib.Path(frame).read_text(encoding='utf-8')
    tmp = pathlib.Path('/tmp/m_%d.html' % width)
    js = """<script>window.addEventListener('load',function(){setTimeout(function(){var f=document.getElementById('f');
      var h=f?parseInt(f.style.height||0):0; var d=document.documentElement;
      var p=document.createElement('pre');p.id='DIAGOUT';p.textContent='H='+Math.max(h,d.scrollHeight);document.body.appendChild(p);},800)});</script>"""
    tmp.write_text(src.replace('</body>', js + '</body>'), encoding='utf-8')
    return 'file://' + str(tmp), ['--window-size=%d,1000' % (width + 20)], 'file://' + str(frame)

def measure(url, width):
    page, args, _ = _page(url, width)
    if page.startswith('file://') and not page.endswith('m_%d.html' % width):
        src = pathlib.Path(page[7:]).read_text(encoding='utf-8')
        js = "<script>window.addEventListener('load',function(){setTimeout(function(){var d=document.documentElement;var p=document.createElement('pre');p.id='DIAGOUT';p.textContent='H='+Math.max(d.scrollHeight,d.offsetHeight);document.body.appendChild(p);},500)});</script>"
        tmp = pathlib.Path('/tmp/d_%d.html' % width)
        tmp.write_text(src.replace('</body>', js + '</body>'), encoding='utf-8')
        page = 'file://' + str(tmp)
    r = subprocess.run(['google-chrome', '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                        '--allow-file-access-from-files',
                        '--virtual-time-budget=9000', '--dump-dom'] + args + [page], capture_output=True, text=True)
    m = re.search(r'<pre id="DIAGOUT">H=(\d+)</pre>', r.stdout)
    return int(m.group(1)) if m else 3000

def shot(url, width, out):
    h = min(max(measure(url, width) + 40, 800), 16000)
    _, _, target = _page(url, width)
    wsize = '%d,%d' % (width if width >= 500 else width + 20, h)
    subprocess.run(['google-chrome', '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                    '--force-device-scale-factor=1', '--window-size=' + wsize,
                    '--allow-file-access-from-files',
                    '--virtual-time-budget=9000', '--screenshot=' + out, target], capture_output=True, text=True)
    im = Image.open(out)
    im.crop((0, 0, width, min(h, im.height))).save(out)
    print(out, Image.open(out).size)

if __name__ == '__main__':
    for spec in sys.argv[1:]:
        url, width, out = spec.split('|')
        shot(url, int(width), out)
