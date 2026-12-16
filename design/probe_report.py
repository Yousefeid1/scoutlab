import pathlib, subprocess, re, json

src = pathlib.Path('/downloads/scoutlab/samples/congo_dr_before_egypt.html')
s = src.read_text(encoding='utf-8')
probe = ("<script>window.onload=function(){var w=document.documentElement.scrollWidth;var bad=[];"
         "document.querySelectorAll('*').forEach(function(e){var r=e.getBoundingClientRect();"
         "if(r.width>window.innerWidth+1){bad.push(e.tagName+'.'+(e.className||'')+'@'+Math.round(r.width))}});"
         "document.title='W'+w+'/'+window.innerWidth+' :: '+bad.slice(0,8).join(' | ')}</script>")
tmp = pathlib.Path('/tmp/rep_probe.html')
tmp.write_text(s.replace('</body>', probe + '</body>'), encoding='utf-8')
dom = subprocess.run(['google-chrome', '--headless=new', '--no-sandbox', '--disable-gpu',
                      '--window-size=1440,1000', '--virtual-time-budget=4000', '--dump-dom',
                      'file://%s' % tmp], capture_output=True, text=True).stdout
m = re.search(r'<title>(.*?)</title>', dom, re.S)
print(m.group(1)[:600] if m else 'no title')
