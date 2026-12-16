import subprocess, sys, pathlib
from PIL import Image


def seg(url, width, offset, h, out, frame_h):
    frame = '/tmp/seg_%d.html' % offset
    pathlib.Path(frame).write_text(
        '<html><body style="margin:0;background:#0A120F"><div style="width:%dpx;height:%dpx;overflow:hidden">'
        '<iframe src="%s" width="%d" height="%d" style="border:0;margin-top:-%dpx"></iframe></div></body></html>'
        % (width, h, url, width, frame_h, offset), encoding='utf-8')
    subprocess.run(['google-chrome', '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                    '--allow-file-access-from-files', '--force-device-scale-factor=1',
                    '--window-size=%d,%d' % (width + 20, h + 10), '--virtual-time-budget=9000',
                    '--screenshot=' + out, 'file://' + frame], capture_output=True, text=True)
    return Image.open(out).crop((0, 0, width, h))


def full(url, width, total, out, step=1600):
    parts = []
    for off in range(0, total, step):
        h = min(step, total - off)
        parts.append(seg(url, width, off, h, '/tmp/seg_%d.png' % off, total))
    img = Image.new('RGB', (width, total), (10, 18, 15))
    y = 0
    for p in parts:
        img.paste(p, (0, y))
        y += p.height
    img.save(out)
    print(out, img.size)


if __name__ == '__main__':
    url, width, total, out = sys.argv[1:5]
    full(url, int(width), int(total), out)
