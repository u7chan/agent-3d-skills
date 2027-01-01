# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "scipy", "pillow", "shapely>=2.1", "pygltflib"]
# ///
"""アニメ調の頭部（髪なし）のローポリ GLB を、設定 JSON から生成する。
  uv run --script build_face.py config.json out.glb
設定の座標: 頭頂 y=0、顎先 y=100（下向き）。x は顔の中心からの距離、奥行き d は額の最前面が 0 で後ろが正。単位はすべて共通。
目・まつ毛・眉（eye と parts）の座標だけは landmarks.eye からの相対値で、eye.scale で拡大できる（x は外側が正）。
設定は assets/default.json に上書きされるので、変える項目だけ書けばよい（リストは丸ごと置き換わる）。
内部では default を採寸した画像のピクセル単位に直して計算する。
"""
import argparse, io, json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator as Pchip
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import Delaunay
from shapely.geometry import Point, Polygon
from shapely import constrained_delaunay_triangles, contains_xy
import pygltflib as G

def merge(a, b):
    return {k: merge(a[k], b[k]) if isinstance(a.get(k), dict) and isinstance(b.get(k), dict) else b.get(k, a.get(k)) for k in {**a, **b}}
def glb_path(s):
    p = Path(s)
    if p.suffix.lower() != '.glb': raise argparse.ArgumentTypeError('出力先は .glb にする')
    return p
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('config', type=Path, help='設定 JSON'); ap.add_argument('out', type=glb_path, help='出力先の .glb')
ARGS = ap.parse_args()
C = merge(json.loads((Path(__file__).parent.parent / 'assets/default.json').read_text()), json.loads(ARGS.config.read_text()))
height = C['head']['height_m']
if type(height) not in (int, float) or not 0 < height < float('inf'):
    ap.error('head.height_m は有限の正数にする')
if not 0 < C['nose']['width'] < float('inf'): ap.error('nose.width は 0 より大きくする（鼻の出っ張りをなくすなら nose.height を 0 にする）')
for p in C['parts']:
    for s in p['shapes']:
        n = s.get('segments', 8)
        if type(n) is not int or not 2 <= n <= 256: ap.error(f"{p['name']} の segments は 2〜256 の整数にする")
YT, YB, PX, D0 = 395.4, 724.6, 3.292, 299.2
xy = lambda p: np.array(p, float) * PX + [0, YT]
prof = lambda p: [(YT + y * PX, D0 + d * PX) for y, d in p]
rgb = lambda h: tuple(int(h.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
LM = C['landmarks']; eye_c = xy(LM['eye']); NOSE_Y, MOUTH_Y, JAW_Y = (YT + LM[k] * PX for k in ('nose_y', 'mouth_y', 'jaw_y'))
ANCHOR = [YT, eye_c[1], NOSE_Y, MOUTH_Y, YB]; BASE = [YT, 608.0, 648.5, 680.5, YB]
if np.any(np.diff(ANCHOR) <= 0): ap.error('landmarks は 目 < 鼻 < 口 < 顎先(100) の順にする')
ES = C['eye']['scale'] * PX; exy = lambda p: np.array(p, float) * ES + eye_c  # 目まわりの座標は目の中心からの相対値
warp = lambda y: np.interp(y, ANCHOR, BASE)    # 目鼻口の高さを基準の顔に合わせる
unwarp = lambda y: np.interp(y, BASE, ANCHOR)
ang = lambda y: np.arccos(np.clip(1 - 2 * (np.asarray(y, float) - YT) / (YB - YT), -1, 1))
def curve(pts, sig=.055):  # 上下の極でも丸くつながるよう角度で補間
    p = np.array(sorted(pts), float)
    f = Pchip(ang(p[:, 0]), p[:, 1]); t = np.linspace(0, np.pi, 801)
    v = f(t); sm = gaussian_filter1d(v, sig * 801 / np.pi, mode='nearest') if sig else v  # 採寸の折れ目をならす
    if sig: k = np.clip(np.minimum(t, np.pi - t) / .25, 0, 1); sm = v * (1 - k) + sm * k
    return lambda y: np.interp(ang(y), t, sm)

# --- 輪郭 ---
HD = C['head']
width = curve([(YT + y * PX, w * PX) for y, w in HD['width']])
front, _back_skull, _back_jaw = (curve(prof(HD[k])) for k in ('front', 'back_skull', 'back_jaw'))
TOP_D, CHIN_D = prof(HD['front'])[0][1], prof(HD['front'])[-1][1]
def step(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
back = lambda y: _back_skull(y) * (1 - step(JAW_Y - 5, JAW_Y + 5, y)) + _back_jaw(y) * step(JAW_Y - 5, JAW_Y + 5, y)
_expo = curve([(YT,2),(430,2.2),(500,2.6),(600,3.0),(640,2.7),(680,2.2),(YB,2)])
expo = lambda y: _expo(warp(y))
def mid(y):  # 断面が最も広くなる奥行き
    v = warp(y); k = np.interp(v, [YT, 560, 640, 690, YB], [.5, .48, .5, .55, .5]); return front(y) + k * (_back_skull(y) * (1 - step(640, 690, v)) + _back_jaw(y) * step(640, 690, v) - front(y))

_nose_h = Pchip([618, 626, 638, 645, 648.5, 652, 664, 677, 686], [0, 2, 12.5, 19.5, 21, 19.5, 11, 4, 0])
def relief(x, y):  # 鼻・口・眼窩の凹凸（正面側のみ、負=手前）
    x, y = np.abs(x), warp(y); mw = C['mouth']['half_width'] * PX
    h = _nose_h(np.clip(y, 618, 686)) * C['nose']['height'] * PX / 21
    s = np.interp(y, [624, 645, 652, 664, 678], [6, 8.5, 9.5, 14, 20]) * C['nose']['width']
    d = -h * np.exp(-(x / s) ** np.interp(y, [640, 655], [1.7, 2]))
    d += 2.2 * np.exp(-((y - 680.5) / 1.5) ** 2) * (1 - step(mw - 1.3, mw + 3.7, x))
    d += -1.2 * np.exp(-((y - 686) / 3) ** 2) * np.exp(-(x / 8) ** 2)
    d += 6.5 * np.exp(-((x - eye_c[0] + 12) / 24) ** 2 - ((y - 608) / 24) ** 2)
    return d
def depth(x, y):
    w, n = np.maximum(width(y), 1e-6), expo(y)
    u = np.clip(np.abs(x) / w, 0, 1)
    return mid(y) - (mid(y) - front(y)) * (1 - u ** n) ** (1 / n) + relief(x, y)

NS = 400
def section(y):  # 正面中央→後頭部中央の半断面
    t = np.linspace(0, 1, NS) ; a = t * np.pi; n = float(expo(y)); w, f, m, b = (float(g(y)) for g in (width, front, mid, back))
    e = np.where(a < np.pi / 2, 2 / n, 2 / (n / 2 + 1.05)); c, s = np.cos(a), np.sin(a)
    x = w * np.abs(s) ** e
    d = np.where(c >= 0, m - (m - f) * np.abs(c) ** e, m + (b - m) * np.abs(c) ** e)
    L = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(d)))]
    return x, d, L / max(L[-1], 1e-9)
W = 300.0  # 展開座標の横幅
IRIS_Z = float(depth(*eye_c)) + C['eye']['iris_inset'] * PX
def white_depth(x, y):  # 白目は顔の表面ではなく瞳に沿わせ、正面に近い平面にする
    return np.maximum(IRIS_Z + 3.5 + .22 * (x - eye_c[0]), depth(x, y) + 2.5)
def unfold(x, y):
    sx, _, L = section(y); k = np.argmax(sx); return W * np.interp(x, sx[:k + 1], L[:k + 1])
def fold(X, y):
    sx, sd, L = section(y); t = X / W; x = np.interp(t, L, sx); d = np.interp(t, L, sd)
    return x, d + (relief(x, y) if d < mid(y) else 0)

# --- 部品 ---
def smooth(p, n=64, closed=False):
    p = np.asarray(p, float)
    if closed: p = np.r_[p, p[:1]]
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    from scipy.interpolate import CubicSpline
    if closed: f = CubicSpline(L, p, bc_type='periodic'); return f(np.linspace(0, L[-1], n, endpoint=False))
    return Pchip(L, p)(np.linspace(0, L[-1], n))
opening = smooth(exy(C['eye']['opening']), 16, True)

# --- 頭部メッシュ ---
def head():
    cols = np.r_[0, 7, 16, 30, 48, 70, 95, 125, np.linspace(160, W, 6)]; coarse = set(cols) - {7, 30}  # 額と顎先は列を間引く
    rows = np.unique(np.round(unwarp(np.array([402, 418, 442, 472, 506, 540, 564, 582, 600, 618, 632, 648.5, 662, 672, 680.5, 690, 704, 717])), 3))
    P = [(unfold(x, y), y) for x, y in opening]; no = len(P)
    P += [(unfold(x, y), y) for x, y in eye_c + (opening - eye_c) * 1.22]
    keep_out = Polygon([(unfold(x, y), y) for x, y in eye_c + (opening - eye_c) * 1.42])
    for y in rows:
        for X in cols:
            if not keep_out.contains(Point(X, y)) and (545 < warp(y) < 712 or X in coarse): P.append((X, y))
    P = np.array(P); T = Delaunay(P).simplices
    hole = Polygon(P[:no]).buffer(-1e-3); c = P[T].mean(1)
    T = T[~contains_xy(hole, c[:, 0], c[:, 1])]
    a, b, e = (P[T[:, i]] for i in range(3))
    area = (b[:, 0]-a[:, 0])*(e[:, 1]-a[:, 1])-(b[:, 1]-a[:, 1])*(e[:, 0]-a[:, 0]); T = T[np.abs(area) > 1e-3]
    V = np.array([(fold(X, y)[0], y, fold(X, y)[1]) for X, y in P])
    V[P[:, 0] == 0, 0] = 0; V[P[:, 0] == W, 0] = 0
    V, T = V.tolist(), T.tolist()
    for y, pt in ((rows[0], (0, YT, TOP_D)), (rows[-1], (0, YB, CHIN_D))):  # 頭頂と顎先を閉じる
        ids = [i for i in np.argsort(P[:, 0]) if P[i, 1] == y]; k = len(V); V.append(pt)
        T += [(k, ids[i], ids[i + 1]) for i in range(len(ids) - 1)]
    # まぶたの厚み
    k = len(V); V += [(x, y, white_depth(x, y)) for x, y in opening]
    n = no; rim = [(i, (i + 1) % n, k + i) for i in range(n)] + [((i + 1) % n, k + (i + 1) % n, k + i) for i in range(n)]
    return np.array(V, float), np.array(T), np.array(rim), opening

def patch(poly, off):
    """正面図のポリゴンを三角形化して顔の表面に貼る（off=表面からの奥行き、負=手前）"""
    pg = Polygon(poly)
    if not pg.is_valid or pg.is_empty:
        ap.error('patch の輪郭は自己交差のない多角形にする')
    # 凹んだ輪郭の辺も保持し、元の頂点順を使う（白目の奥行き計算と共通）。
    indices = {tuple(point): i for i, point in enumerate(poly)}
    triangles = constrained_delaunay_triangles(pg)
    T = np.array([[indices[p] for p in t.exterior.coords[:-1]] for t in triangles.geoms])
    return np.c_[poly, depth(poly[:, 0], poly[:, 1]) + off], T
def band(a, b, oa, ob, n):
    """2本の曲線の間を帯でつなぐ。a と b は同じ向きに並べる"""
    P = np.r_[smooth(a, n), smooth(b, n)]
    T = [t for i in range(n - 1) for t in ((i, i+1, n+i), (i+1, n+i+1, n+i))]
    return np.c_[P, depth(P[:, 0], P[:, 1]) + np.r_[np.full(n, oa), np.full(n, ob)]], np.array(T)
def shape(s):
    if s['type'] == 'patch': return patch(exy(s['points']), -s['lift'] * PX)
    return band(exy(s['a']), exy(s['b']), -s['lift'][0] * PX, -s['lift'][1] * PX, s.get('segments', 8))

def iris_png():
    """瞳のテクスチャ。中心(0,0)・半径1・x は正面から見て右・y は下が正の座標で、下の層から順に塗る"""
    I = C['iris']
    if I.get('image'):  # 正方形の画像をそのまま使う（パスは設定 JSON からの相対）
        im = Image.open(ARGS.config.parent / I['image']).convert('RGB').resize((512, 512), Image.LANCZOS)
    else:
        N = 2048; yy, xx = np.mgrid[0:N, 0:N] / N * 2 - 1
        oval = lambda o: np.hypot((xx - o['center'][0]) / o['radius'][0], (yy - o['center'][1]) / o['radius'][1]) < 1
        a = np.full((N, N, 3), rgb(I['outline']), 'uint8'); inner = oval(I['inner']); a[inner] = rgb(I['inner']['color'])
        for l in I['layers']:
            m = oval(l) if l['type'] == 'oval' else yy > l['y'] - l.get('curve', 0) * (xx / .8) ** 2
            a[inner & m] = rgb(l['color'])
        im = Image.fromarray(a).resize((512, 512), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()

def eye_parts():
    (cx, cy), (rx, ry), N = exy(C['eye']['iris_center']), np.array(C['eye']['iris_radius']) * ES, 16
    a = 2 * np.pi * np.arange(N) / N; c, s = np.cos(a), np.sin(a)  # わずかに凸の円盤
    V = np.r_[[(cx, cy, IRIS_Z)], np.c_[cx + rx * c, cy + ry * s, IRIS_Z + 1.5 + .2 * rx * c]]
    U = np.r_[[(.5, .5)], np.c_[.5 + c / 2, .5 + s / 2]]; T = [(0, 1 + j, 1 + (j + 1) % N) for j in range(N)]
    iris = (np.array(V), np.array(T), np.array(U))
    o = eye_c + (opening - eye_c) * 1.03; W_, TW = patch(o, 0); W_[:, 2] = white_depth(W_[:, 0], W_[:, 1])
    return iris, (W_, TW)

# --- GLB 出力 ---
SC = height / (YB - YT); ORG = prof([HD['origin']])[0]  # 原点は首の付け根
to3 = lambda V: np.c_[V[:, 0], ORG[0] - V[:, 1], ORG[1] - V[:, 2]] * SC
def orient(V, T, ref=None):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); c = V[T].mean(1)
    want = np.broadcast_to([0, 0, 1.], n.shape) if ref is None else c - ref
    f = (n * want).sum(1) < 0; T = T.copy(); T[f] = T[f][:, ::-1]; return T
def mirror(V, T, U=None):  # UV の横を反転し、瞳の絵が両目とも正面から見て同じ向きになるようにする
    M = V * [-1, 1, 1]; same = np.abs(V[:, 0]) < 1e-9; idx = np.arange(len(V)) + len(V); idx[same] = np.where(same)[0]
    A, F = np.r_[V, M], np.r_[T, idx[T][:, ::-1]]; u, inv = np.unique(F, return_inverse=True)
    return A[u], inv.reshape(-1, 3), None if U is None else np.r_[U, U * [-1, 1] + [1, 0]][u]
def normals(V, T):
    f = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); n = np.zeros_like(V)
    for i in range(3): np.add.at(n, T[:, i], f)
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
def join(parts):
    V, T, k = [], [], 0
    for v, t in parts: V.append(v); T.append(t + k); k += len(v)
    return np.concatenate(V), np.concatenate(T)

def main(out):
    g = G.GLTF2(asset=G.Asset(version='2.0', generator='build_face.py'), extensionsUsed=['KHR_materials_unlit']); blob = bytearray()
    def view(b, target=None):
        while len(blob) % 4: blob.append(0)
        g.bufferViews.append(G.BufferView(buffer=0, byteOffset=len(blob), byteLength=len(b), target=target)); blob.extend(b); return len(g.bufferViews) - 1
    def acc(a, typ, ct, tg):
        mm = dict(min=a.min(0).tolist(), max=a.max(0).tolist()) if typ == 'VEC3' else {}
        g.accessors.append(G.Accessor(bufferView=view(a.tobytes(), tg), componentType=ct, count=len(a) if typ != 'SCALAR' else a.size, type=typ, **mm)); return len(g.accessors) - 1
    g.images.append(G.Image(bufferView=view(iris_png()), mimeType='image/png')); g.samplers.append(G.Sampler(magFilter=9729, minFilter=9987, wrapS=33071, wrapT=33071)); g.textures.append(G.Texture(source=0, sampler=0))
    root = G.Node(name='Face', children=[]); g.nodes.append(root); total = 0
    def add(name, V, T, color, U=None, tex=False, double=False, unlit=True):
        nonlocal total
        if len(V) > 65535: ap.error(f'{name} の頂点が多すぎる（{len(V)}、上限 65535）')
        c = [(v / 255 / 12.92 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4) for v in color] + [1.0]
        pbr = G.PbrMetallicRoughness(baseColorFactor=c, metallicFactor=0, roughnessFactor=.9)
        if tex: pbr.baseColorTexture = G.TextureInfo(index=0)
        g.materials.append(G.Material(name=name, pbrMetallicRoughness=pbr, doubleSided=double, extensions={'KHR_materials_unlit': {}} if unlit else {}))
        at = G.Attributes(POSITION=acc(V.astype('<f4'), 'VEC3', 5126, 34962), NORMAL=acc(normals(V, T).astype('<f4'), 'VEC3', 5126, 34962))
        if U is not None: at.TEXCOORD_0 = acc(U.astype('<f4'), 'VEC2', 5126, 34962)
        ix = acc(T.astype('<u2').ravel(), 'SCALAR', 5123, 34963); k = len(g.materials) - 1
        g.meshes.append(G.Mesh(name=name, primitives=[G.Primitive(attributes=at, indices=ix, material=k)]))
        g.nodes.append(G.Node(name=name, mesh=len(g.meshes) - 1)); root.children.append(len(g.nodes) - 1)
        total += len(T); print(f'{name:10s} {len(V):6d} verts {len(T):6d} tris')
    CO = C['colors']; V, T, rim, _ = head(); V = to3(V)
    T = orient(V, T, to3(np.array([[0, 560., 430.]]))[0]); e = to3(np.array([[eye_c[0], eye_c[1], IRIS_Z - 6]]))[0]
    rim = orient(V, rim, e)[:, ::-1]
    # まぶたの縁は法線を分けて折り目を立てる
    u, inv = np.unique(rim, return_inverse=True); RV, RT = V[u], inv.reshape(-1, 3)
    used, inv = np.unique(T, return_inverse=True); HV, HT, _ = mirror(V[used], inv.reshape(-1, 3))
    RV, RT, _ = mirror(RV, RT)
    add('Head', HV, HT, rgb(CO['skin']), unlit=False); add('EyelidRim', RV, RT, rgb(CO['eyelid_rim']), double=True, unlit=False)
    (iv, it, iu), (wv, wt) = eye_parts()
    for name, v, t, c, uu in (('EyeWhite', wv, wt, rgb(CO['eye_white']), None), ('Iris', iv, it, (255, 255, 255), iu)):
        v = to3(v); a, b, uu = mirror(v, orient(v, t), uu); add(name, a, b, c, uu, tex=uu is not None)
    m, h = C['mouth']['half_width'] * PX, C['mouth']['thickness'] * PX / 2
    mouth = np.array([(0, -h), (m * .68, -h * .95), (m, -h * .4), (m, h * .6), (m * .68, h), (0, h)]) + [0, MOUTH_Y]
    for name, color, parts in [(p['name'], p['color'], [shape(x) for x in p['shapes']]) for p in C['parts']] + [('Mouth', CO['mouth'], [patch(mouth, -.7)])]:
        v, t = join(parts); v = to3(v); a, b, _ = mirror(v, orient(v, t)); add(name, a, b, rgb(color), double=True)
    g.scenes.append(G.Scene(nodes=[0])); g.scene = 0
    while len(blob) % 4: blob.append(0)
    g.buffers.append(G.Buffer(byteLength=len(blob))); g.set_binary_blob(bytes(blob)); g.save_binary(str(out)); print('total', total, 'tris ->', out)
if __name__ == '__main__':
    main(ARGS.out)
