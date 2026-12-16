"""سكرين شوت لقسم معيّن بالعرض الكامل: بندوّر على عنصر (img/div) ونصوّر منطقته."""
import base64, json, subprocess, sys, time, urllib.request, pathlib
import websocket

PORT = 9336


def start():
    proc = subprocess.Popen(['google-chrome', '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                             '--allow-file-access-from-files', '--remote-debugging-port=%d' % PORT,
                             '--user-data-dir=/tmp/cdpprof3', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            for t in json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/list' % PORT, timeout=1)):
                if t.get('type') == 'page':
                    return proc, t['webSocketDebuggerUrl']
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError('no devtools')


class C:
    def __init__(self, ws):
        self.ws = websocket.create_connection(ws, timeout=60)
        self.i = 0

    def call(self, m, **p):
        self.i += 1
        self.ws.send(json.dumps({'id': self.i, 'method': m, 'params': p}))
        while True:
            r = json.loads(self.ws.recv())
            if r.get('id') == self.i:
                return r.get('result', {})


def shot(url, width, needle, out, pad=70):
    proc, ws = start()
    try:
        c = C(ws)
        c.call('Page.enable')
        c.call('Emulation.setDeviceMetricsOverride', width=width, height=1000, deviceScaleFactor=1, mobile=width < 500)
        c.call('Page.navigate', url=url)
        time.sleep(3)
        expr = ("(function(){var n=%s;var els=document.querySelectorAll('figure');"
                "for(var i=0;i<els.length;i++){var e=els[i];var t=e.innerText||'';"
                "if(t.indexOf(n)>=0){var r=e.getBoundingClientRect();"
                "return JSON.stringify({y:r.top+window.scrollY,h:r.height,w:r.width})}}return null})()") % json.dumps(needle)
        r = c.call('Runtime.evaluate', expression=expr, returnByValue=True)
        if not r['result'].get('value'):
            print('NOT FOUND', needle)
            return
        info = json.loads(r['result']['value'])
        y = max(0, info['y'] - pad)
        h = min(info['h'] + pad * 2, 20000)
        c.call('Emulation.setDeviceMetricsOverride', width=width, height=int(y + h) + 100,
               deviceScaleFactor=1, mobile=width < 500)
        time.sleep(0.6)
        res = c.call('Page.captureScreenshot', format='png', captureBeyondViewport=True,
                     clip={'x': 0, 'y': y, 'width': width, 'height': h, 'scale': 1})
        pathlib.Path(out).write_bytes(base64.b64decode(res['data']))
        print(out, '%dx%d' % (width, h), 'img y=%.0f h=%.0f' % (info['y'], info['h']))
        c.ws.close()
    finally:
        proc.terminate()


if __name__ == '__main__':
    for spec in sys.argv[1:]:
        url, width, needle, out = spec.split('|')
        shot(url, int(width), needle, out)
