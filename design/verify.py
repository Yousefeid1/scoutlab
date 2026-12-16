"""فحص التخطيط عند عرض معيّن: عرض الصفحة، والخلايا اللي بتفيض، والعناصر اللي بتخرج بره الشاشة."""
import re, subprocess, sys, pathlib

JS = """<script>window.addEventListener('load',function(){setTimeout(function(){
  var d=document.documentElement, o=[];
  o.push('DOCW='+d.scrollWidth+' VW='+d.clientWidth+' H='+d.scrollHeight);
  var bad=0, scrolled=0;
  document.querySelectorAll('td,th').forEach(function(e){
    if(e.scrollWidth>e.clientWidth+2){bad++; if(o.length<8)o.push('CELL sw='+e.scrollWidth+' cw='+e.clientWidth+' :: '+e.innerText.slice(0,40).replace(/\\n/g,' '));}
  });
  document.querySelectorAll('.tblwrap').forEach(function(e){ if(e.scrollWidth>e.clientWidth+2) scrolled++; });
  o.push('overflowing_cells='+bad+' scrolling_tables='+scrolled);
  var out=[];
  document.querySelectorAll('body *').forEach(function(e){
    var r=e.getBoundingClientRect();
    if(r.width>0 && (r.right > d.clientWidth+2 || r.left < -2)){
      var p=e.parentElement, inside=false;
      while(p){ if(p.classList && p.classList.contains('tblwrap')){inside=true;break;} p=p.parentElement; }
      if(!inside) out.push(e.tagName+'.'+(e.className||'')+' L='+Math.round(r.left)+' R='+Math.round(r.right));
    }
  });
  o.push('outside_viewport='+out.length);
  out.slice(0,6).forEach(function(x){o.push('  '+x)});
  var pre=document.createElement('pre');pre.id='DIAGOUT';pre.textContent=o.join('\\n');
  document.documentElement.appendChild(pre);
},900)});</script>"""


def run(url, width):
    src = pathlib.Path(url[7:]).read_text(encoding='utf-8')
    tmp = pathlib.Path('/tmp/v_%d.html' % width)
    tmp.write_text(src.replace('</body>', JS + '</body>'), encoding='utf-8')
    dsf = 1 if width >= 500 else 2      # نافذة Chrome مبتنزلش تحت 500، فبنصغّر الـ viewport بالـ scale
    args = ['--window-size=%d,1000' % (width * dsf), '--force-device-scale-factor=%d' % dsf]
    r = subprocess.run(['google-chrome', '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                        '--allow-file-access-from-files', '--virtual-time-budget=12000', '--dump-dom'] + args + ['file://' + str(tmp)],
                       capture_output=True, text=True)
    m = re.search(r'<pre id="DIAGOUT">(.*?)</pre>', r.stdout, re.S)
    return m.group(1) if m else 'NO DIAG'


if __name__ == '__main__':
    for spec in sys.argv[1:]:
        url, width = spec.split('|')
        print('==', pathlib.Path(url).name, width)
        print(run(url, int(width)))
