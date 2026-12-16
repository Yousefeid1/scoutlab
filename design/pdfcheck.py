"""فحص صفحات الـ PDF: هل في حبر لامس حدود الصفحة (قصّ)؟ + عدد الصفحات."""
import subprocess, sys, pathlib, tempfile
import numpy as np
from PIL import Image

def pages(pdf):
    out = subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith('Pages:'):
            return int(line.split()[1])
    return 0

def check(pdf, dpi=80, edge=4):
    n = pages(pdf)
    tmp = tempfile.mkdtemp()
    subprocess.run(['pdftoppm', '-r', str(dpi), '-png', pdf, tmp + '/p'], check=True)
    bad = []
    for i in range(1, n + 1):
        p = pathlib.Path('%s/p-%02d.png' % (tmp, i))
        if not p.exists():
            p = pathlib.Path('%s/p-%d.png' % (tmp, i))
        a = np.asarray(Image.open(p).convert('L'))
        h, w = a.shape
        ink = a < 200
        left = ink[:, :edge].any()
        right = ink[:, w - edge:].any()
        top = ink[:edge, :].any()
        bot = ink[h - edge:, :].any()
        if left or right or top or bot:
            bad.append((i, 'L' if left else '', 'R' if right else '', 'T' if top else '', 'B' if bot else ''))
    return n, bad

if __name__ == '__main__':
    for pdf in sys.argv[1:]:
        n, bad = check(pdf)
        print('%s  pages=%d  edge_hits=%s' % (pdf, n, bad if bad else 'none'))
