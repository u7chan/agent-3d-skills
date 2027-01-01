# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow"]
# ///
"""参考画像に設定 JSON と同じ座標の目盛りを重ねる。輪郭の数値化もできる。
  正面: measure.py ref.png out.png --top 395 --chin 725 --zero-x 137.5
  横  : measure.py ref.png out.png --top 395 --chin 725 --zero-x 299 [--flip]   zero-x=額の最前面。顔が右向きなら --flip
  目  : --eye 16.4,64.6 を足すと、目の中心を原点にした細かい目盛りで拡大する（画像では右側にある目）
  輪郭: --silhouette を足すと、背景との境目を [y, 左端, 右端] で出力する（背景が単色で、髪がない画像だけ）
--top/--chin/--zero-x は画像のピクセル座標。
"""
import argparse
import numpy as np
from PIL import Image, ImageDraw
a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument('image'); a.add_argument('out')
for k in ('top', 'chin', 'zero-x'): a.add_argument('--' + k, type=float, required=True)
a.add_argument('--flip', action='store_true'); a.add_argument('--eye'); a.add_argument('--silhouette', action='store_true'); a.add_argument('--tolerance', type=int, default=15)
o = a.parse_args(); im = Image.open(o.image).convert('RGBA'); bg = Image.new('RGBA', im.size, 'white'); im = Image.alpha_composite(bg, im).convert('RGB')
u = (o.chin - o.top) / 100; zx = o.zero_x
if o.flip: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT); zx = im.width - zx
ex, ey = map(float, o.eye.split(',')) if o.eye else (0, 0)
x0, x1, y0, y1, st, W = (-14, 14, -18, 12, 1, 1400) if o.eye else (-45, 95, -5, 105, 5, 1400)
k = W / (x1 - x0); H = round((y1 - y0) * k)
v = im.transform((W, H), Image.Transform.AFFINE, (u / k, 0, zx + (ex + x0) * u, 0, u / k, o.top + (ey + y0) * u), Image.Resampling.BICUBIC, fillcolor=(128, 128, 128))
d = ImageDraw.Draw(v, 'RGBA')
for ax, lo, hi in ((0, x0, x1), (1, y0, y1)):
    for t in range(lo, hi + 1, st):
        p = (t - lo) * k; major = t % (st * 5 if o.eye else 10) == 0
        c = (255, 0, 0, 220) if t == 0 else (0, 110, 255, 150 if major else 60)
        d.line([(p, 0), (p, H)] if ax == 0 else [(0, p), (W, p)], fill=c, width=2 if t == 0 else 1)
        if major: d.text((p + 3, 3) if ax == 0 else (3, p + 2), str(t), fill=(220, 0, 90), font_size=18)
v.save(o.out); print('saved', o.out, v.size)
if o.silhouette:
    A = np.asarray(im).astype(int); xs = np.arange(max(0, round(zx - 50 * u)), min(im.width, round(zx + 95 * u))); cz = round(zx + (2 if zx + 2 < im.width else 0))
    for y in (1, 2, 4, 8, 12, 18, 25, 32, 40, 48, 56, 64, 70, 74, 77, 80, 83, 86, 88, 90, 92, 94, 96, 98, 99):
        row = A[min(im.height - 1, round(o.top + y * u))]; m = np.abs(row - A[0, 0]).max(1) > o.tolerance
        hit = xs[m[xs]]
        if not len(hit): continue
        runs = np.split(hit, np.where(np.diff(hit) > 4 * u)[0] + 1); r = min(runs, key=lambda q: 0 if q[0] <= cz <= q[-1] else min(abs(q[0] - cz), abs(q[-1] - cz)))
        print([y, round(float(r[0] - zx) / u, 1), round(float(r[-1] + 1 - zx) / u, 1)])
