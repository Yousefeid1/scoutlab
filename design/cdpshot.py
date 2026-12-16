"""سكرين شوت للصفحة كاملة بعرض حقيقي (390 / 1440) عبر Chrome DevTools Protocol.

Chrome في وضع headless بيقلّل عرض النافذة لـ500px، فالقياس عند 390 لازم يتم عبر
Emulation.setDeviceMetricsOverride وإلا الصورة بتتقطع من غير ما تبان المشكلة.
"""
import base64
import json
import subprocess
import sys
import time
import urllib.request
import pathlib

import websocket

PORT = 9333


def start_chrome():
    proc = subprocess.Popen(
        ['google-chrome', '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
         '--allow-file-access-from-files', '--remote-debugging-port=%d' % PORT,
         '--user-data-dir=/tmp/cdpprof', 'about:blank'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            data = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/list' % PORT, timeout=1))
            for t in data:
                if t.get('type') == 'page':
                    return proc, t['webSocketDebuggerUrl']
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError('chrome لم يفتح منفذ التنقيح')


class CDP:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=60)
        self.i = 0

    def call(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({'id': self.i, 'method': method, 'params': params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get('id') == self.i:
                if 'error' in msg:
                    raise RuntimeError(method + ': ' + str(msg['error']))
                return msg.get('result', {})

    def close(self):
        self.ws.close()


def shot(cdp, url, width, out):
    cdp.call('Page.enable')
    cdp.call('Emulation.setDeviceMetricsOverride', width=width, height=900,
             deviceScaleFactor=1, mobile=width < 500)
    cdp.call('Page.navigate', url=url)
    time.sleep(2.5)
    m = cdp.call('Runtime.evaluate', expression=(
        "JSON.stringify({h:Math.max(document.documentElement.scrollHeight,document.body.scrollHeight),"
        "w:document.documentElement.scrollWidth,vw:document.documentElement.clientWidth})"),
        returnByValue=True)
    info = json.loads(m['result']['value'])
    chk = cdp.call('Runtime.evaluate', expression=(
        "(function(){var bad=0,worst='';document.querySelectorAll('td,th').forEach(function(e){"
        "if(e.scrollWidth>e.clientWidth+2){bad++;if(!worst)worst=e.innerText.slice(0,40)}});"
        "var out=0;document.querySelectorAll('body *').forEach(function(e){var r=e.getBoundingClientRect();"
        "if(r.width>0&&(r.right>document.documentElement.clientWidth+2||r.left<-2)){var p=e.parentElement,ins=false;"
        "while(p){if(p.classList&&p.classList.contains('tblwrap')){ins=true;break}p=p.parentElement}if(!ins)out++}});"
        "return 'cells='+bad+' worst='+worst.replace(/\\n/g,' ')+' outside='+out})()"),
        returnByValue=True)
    info['check'] = chk['result']['value']
    total = min(info['h'] + 20, 20000)
    cdp.call('Emulation.setDeviceMetricsOverride', width=width, height=total,
             deviceScaleFactor=1, mobile=width < 500)
    time.sleep(0.8)
    res = cdp.call('Page.captureScreenshot', format='png', captureBeyondViewport=True,
                   clip={'x': 0, 'y': 0, 'width': width, 'height': total, 'scale': 1})
    pathlib.Path(out).write_bytes(base64.b64decode(res['data']))
    print('%s  %dx%d  scrollW=%d viewportW=%d  %s' % (out, width, total, info['w'], info['vw'], info.get('check')))
    return info


if __name__ == '__main__':
    proc, ws = start_chrome()
    try:
        cdp = CDP(ws)
        for spec in sys.argv[1:]:
            url, width, out = spec.split('|')
            shot(cdp, url, int(width), out)
        cdp.close()
    finally:
        proc.terminate()
