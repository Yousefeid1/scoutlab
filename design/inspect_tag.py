import json, subprocess, time, urllib.request
import websocket

PORT = 9334
URL = 'file:///downloads/scoutlab/samples/verdicts_wc2022/verdicts.html'
proc = subprocess.Popen(['google-chrome', '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                         '--allow-file-access-from-files', '--remote-debugging-port=%d' % PORT,
                         '--user-data-dir=/tmp/cdpprof2', 'about:blank'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws = None
for _ in range(60):
    try:
        for t in json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/list' % PORT, timeout=1)):
            if t.get('type') == 'page':
                ws = t['webSocketDebuggerUrl']
                break
    except Exception:
        pass
    if ws:
        break
    time.sleep(0.25)
c = websocket.create_connection(ws, timeout=60)
i = [0]


def call(m, **p):
    i[0] += 1
    c.send(json.dumps({'id': i[0], 'method': m, 'params': p}))
    while True:
        r = json.loads(c.recv())
        if r.get('id') == i[0]:
            return r.get('result', {})


call('Page.enable')
call('Emulation.setDeviceMetricsOverride', width=390, height=900, deviceScaleFactor=1, mobile=True)
call('Page.navigate', url=URL)
time.sleep(2.5)
expr = """(function(){
var td=null;document.querySelectorAll('td').forEach(function(e){if(!td&&e.innerText.indexOf('التنفيذ')>=0)td=e});
if(!td)return 'none';var tag=td.querySelector('.tag');if(!tag)return 'no tag';
var ct=getComputedStyle(td),cg=getComputedStyle(tag);
return JSON.stringify({tdW:Math.round(td.getBoundingClientRect().width),tdSW:td.scrollWidth,tdWS:ct.whiteSpace,
tagW:Math.round(tag.getBoundingClientRect().width),tagSW:tag.scrollWidth,tagWS:cg.whiteSpace,
tagDisp:cg.display,tagOvw:cg.overflowWrap,tagWb:cg.wordBreak})})()"""
r = call('Runtime.evaluate', expression=expr, returnByValue=True)
print(r['result']['value'])
c.close()
proc.terminate()
