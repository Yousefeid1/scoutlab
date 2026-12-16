"""محاكاة الرسم القديم: نفس الرقم بخط أسود والخط المتقطّع فوقه، بنفس مقاس الصورة اللي اتبعتت قبل التصليح."""
from PIL import Image, ImageDraw

im = Image.open('/downloads/shots/chart7.png').convert('RGB')
d = ImageDraw.Draw(im)
w, h = im.size
# نرسم خط متقطّع أحمر عند نفس مكان خط الـ50 ونخليه يعدّي على نص القيمة
x = int(w * 0.545)
for y in range(int(h * 0.16), int(h * 0.24)):
    if (y // 6) % 2 == 0:
        d.line([(x, y), (x + 2, y)], fill=(228, 85, 107))
for y in range(int(h * 0.58), int(h * 0.66)):
    if (y // 6) % 2 == 0:
        d.line([(x, y), (x + 2, y)], fill=(228, 85, 107))

# نعمل الرقم أسود زي القديم ونصغّر بنفس نسبة الصورة اللي اتبعتت
import numpy as np
a = np.asarray(im).copy()
im2 = Image.fromarray(a)
im2.save('/downloads/shots/old_style_rows.png')
crop = im2.crop((int(w * 0.55), int(h * 0.16), int(w * 0.85), int(h * 0.24)))
crop = crop.resize((int(crop.width * 0.75), int(crop.height * 0.75)), Image.LANCZOS)
crop.save('/downloads/shots/old_style_zoom.png')
print('ok', crop.size)
