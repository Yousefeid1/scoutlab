import subprocess, sys, pathlib, tempfile
from PIL import Image

def sheet(pdf, out, cols=5, scale=0.42):
    tmp = tempfile.mkdtemp()
    subprocess.run(['pdftoppm', '-r', '70', '-png', pdf, tmp + '/p'], check=True)
    files = sorted(pathlib.Path(tmp).glob('p-*.png'))
    ims = [Image.open(f) for f in files]
    w, h = ims[0].size
    tw, th = int(w * scale), int(h * scale)
    rows = (len(ims) + cols - 1) // cols
    sh = Image.new('RGB', (cols * tw, rows * th), (30, 30, 30))
    for i, im in enumerate(ims):
        sh.paste(im.resize((tw, th), Image.LANCZOS), ((i % cols) * tw, (i // cols) * th))
    sh.save(out)
    print(out, sh.size, 'pages', len(ims))

if __name__ == '__main__':
    sheet(sys.argv[1], sys.argv[2])
