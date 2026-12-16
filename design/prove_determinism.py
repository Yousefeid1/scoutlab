import json, re
from PIL import Image

A = json.load(open('/tmp/runA/metrics.json'))['derived']
C = json.load(open('/tmp/runC/metrics.json'))['derived']   # كاش فاضي تمامًا: حساب من الأحداث الخام
keys = ['ppda', 'press_regain', 'bu_final_rate', 'gk_long_share', 'loss_own_half_shot_pm', 'xg_pm',
        'xga_pm', 'box_conceded_pm', 'sp_xg_for_share', 'sp_xga_pm', 'pass_share', 'cross_pm']
print('%-22s %12s %12s %s' % ('key', 'cached', 'fresh', 'same'))
for k in keys:
    a, c = A.get(k), C.get(k)
    same = (abs(a - c) < 1e-12) if isinstance(a, float) and isinstance(c, float) else (a == c)
    print('%-22s %12.4f %12.4f %s' % (k, a, c, 'YES' if same else 'NO'))

im = Image.open('/downloads/shots/chart7.png')
w, h = im.size
# اقتطاع صفّي «نجاح الضغط» و«حصة الثوابت» بالحجم الكامل
im.crop((int(w * 0.55), int(h * 0.16), int(w * 0.85), int(h * 0.24))).resize((int(w * 0.30 * 2), int(h * 0.08 * 2)), Image.LANCZOS).save('/downloads/shots/zoom_row1.png')
im.crop((int(w * 0.55), int(h * 0.58), int(w * 0.85), int(h * 0.66))).resize((int(w * 0.30 * 2), int(h * 0.08 * 2)), Image.LANCZOS).save('/downloads/shots/zoom_row2.png')
print('crops ok')
