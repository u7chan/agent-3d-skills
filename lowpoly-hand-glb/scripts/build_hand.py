# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pygltflib"]
# ///
"""アニメ調の女性の手（両手・Tポーズ）のローポリ GLB を、設定 JSON から生成する。
  uv run --script build_hand.py config.json out.glb [--wire wire.json]
設定の座標: u=手首→指先、v=親指側が正、w=手の甲が正。原点は手首の中心。基準の手は手首から中指の先まで 170（ほぼ mm）。
出力(m): 左手は指先が +X、手の甲が +Y、親指が +Z（キャラの正面）。右手はその鏡像。
設定は assets/default.json に上書きされるので、変える項目だけ書けばよい（リストは丸ごと置き換わる）。
四角形中心の粗いメッシュを組み、Catmull-Clark の極限曲面に頂点を載せる。
"""
import argparse, json, math, re
from pathlib import Path
import numpy as np
import pygltflib as G

def merge(a, b):
    return {k: merge(a[k], b[k]) if isinstance(a.get(k), dict) and isinstance(b.get(k), dict) else b.get(k, a.get(k)) for k in {**a, **b}}
def glb_path(s):
    p = Path(s)
    if p.suffix.lower() != '.glb': raise argparse.ArgumentTypeError('出力先は .glb にする')
    return p
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('config', type=Path, help='設定 JSON'); ap.add_argument('out', type=glb_path, help='出力先の .glb')
ap.add_argument('--wire', type=Path, help='プレビュー用に四角形の辺を書き出す')
ARGS = ap.parse_args()
BASE = json.loads((Path(__file__).parent.parent / 'assets/default.json').read_text())
C = merge(BASE, json.loads(ARGS.config.read_text()))
def unknown(a, b, path=''):  # 綴り違いが黙って無視されるのを防ぐ
    for k in b:
        if k not in a: ap.error(f'設定に {path}{k} という項目はない')
        if isinstance(a[k], dict):
            if not isinstance(b[k], dict): ap.error(f'{path}{k} は {{ }} で書く')
            unknown(a[k], b[k], f'{path}{k}.')
unknown(BASE, C)
AD, FG = C['adjust'], C['fingers']
num = lambda x: type(x) in (int, float) and math.isfinite(x)
for k, x in [(k, C[k]) for k in ('hand_length_m', 'wrist_gap_m')] + [(f'adjust.{k}', AD[k]) for k in AD if k != 'thumb_open'] + [(f'fingers.{k}.half_width', f['half_width']) for k, f in FG.items()]:
    if not num(x) or x <= 0: ap.error(f'{k} は有限の正数にする')
if not num(AD['thumb_open']) or not -30 <= AD['thumb_open'] <= 30: ap.error('adjust.thumb_open は -30〜30 にする')
if type(C['subdiv']) is not int or not 0 <= C['subdiv'] <= 2: ap.error('subdiv は 0〜2 の整数にする')
if not isinstance(C['skin'], str) or not re.fullmatch('#[0-9a-fA-F]{6}', C['skin']): ap.error('skin は #rrggbb で書く')
def nums(x, n, name):
    if not isinstance(x, list) or len(x) != n or not all(map(num, x)): ap.error(f'{name} は有限の数を{n}個並べる')
def rows(x, name, least):
    if not isinstance(x, list) or len(x) < least: ap.error(f'{name} は{least}行以上のリストにする')
    return [(r, f'{name}[{i}]') for i, r in enumerate(x)]
def heading(a, b, name):  # 真上・真下や長さ 0 では指の横方向が決まらない
    if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-3: ap.error(f'{name} の向きが決まらない（前後の点の u, v を離す）')
for k, f in FG.items():
    for e in ('base', 'tip'): nums(f[e], 3, f'fingers.{k}.{e}')
    heading(f['base'], f['tip'], f'fingers.{k}')
for r, name in rows(C['finger_rings'], 'finger_rings', 2):
    nums(r, 3, name)
    if min(r[1:]) <= 0: ap.error(f'{name} の倍率は正の数にする')
if len(rows(C['palm'], 'palm', 6)) != 6: ap.error('palm は6行にする（2〜4行目に親指が付く）')
for r, name in rows(C['palm'], 'palm', 6):
    nums(r, 5, name)
    if min(r[2:]) <= 0: ap.error(f'{name} の半幅・高さ・深さは正の数にする')
if C['palm'][0][0] != 0: ap.error('palm[0] の u は 0 にする（手首の位置）')
for r, name in rows(C['thumb']['rings'], 'thumb.rings', 2):
    if not isinstance(r, list) or len(r) != 5: ap.error(f'{name} は [中心, 半幅, 半厚, 向き, ひねり] にする')
    nums(r[0], 3, f'{name} の中心'); nums(r[1:], 4, f'{name} の中心以外')
    if min(r[1:3]) <= 0: ap.error(f'{name} の半幅・半厚は正の数にする')
nums(C['thumb']['tip'], 3, 'thumb.tip')

SHRINK = .902  # 8角形の断面が曲面化で縮む率。半径をこの分だけ太らせておく
RINGS, PALM = C['finger_rings'], C['palm']
FINGERS = {}
for k in ('index', 'middle', 'ring', 'pinky'):
    b, t = np.array(FG[k]['base'], float), np.array(FG[k]['tip'], float)
    FINGERS[k] = (b, b + (t - b) * AD['finger_length'], FG[k]['half_width'] * AD['finger_width'])
names = list(FINGERS)
for a, b in zip(names, names[1:]):
    for f, kw, _ in RINGS:
        (p, q, r), (p2, q2, r2) = FINGERS[a], FINGERS[b]
        if (p + (q - p) * f)[1] - (p2 + (q2 - p2) * f)[1] <= (r + r2) * kw / SHRINK:
            ap.error(f'{a} と {b} の指が重なる（付け根から {f:.0%} の所）。指を細くするか、fingers の間隔を広げる')

def thumb():
    """adjust を反映した親指の輪。付け根に近い輪ほど変化を弱めて手のひらとなじませる"""
    R = C['thumb']['rings']; P = np.array([r[0] for r in R] + [C['thumb']['tip']], float)
    k = np.minimum(np.arange(len(P)) / 3, 1)
    P = P[0] + (P - P[0]) * AD['thumb_length']
    a = np.radians(AD['thumb_open']) * k; d = P - P[0]  # 0番の輪を支点に、指から離れる向きへ回す
    P = P[0] + np.c_[d[:, 0] * np.cos(a) - d[:, 1] * np.sin(a), d[:, 0] * np.sin(a) + d[:, 1] * np.cos(a), d[:, 2]]
    w = 1 + (AD['thumb_width'] - 1) * k
    return [(P[i], r[1] * w[i], r[2] * w[i], r[3] + AD['thumb_open'] * k[i], r[4]) for i, r in enumerate(R)], P[-1]
THUMB, THUMB_TIP = thumb()
_c = [r[0] for r in THUMB] + [THUMB_TIP]
for i in range(len(THUMB)): heading(_c[max(i - 1, 0)], _c[i + 1], f'thumb.rings[{i}]')
COL = np.array([.90, .74, .50, .26, 0, -.26, -.50, -.74, -.90])  # 甲と掌の9列（半幅に対する比）
# 断面の8点（外角→上→反対の角→…）: (横, 上)
OCT = np.array([(-.76, .76), (0, 1.02), (.76, .76), (1, 0), (.76, -.74), (0, -.98), (-.76, -.74), (-1, 0)]) / SHRINK

def cage():
    V, F = [], []
    def add(p): V.append(np.array(p, float)); return len(V) - 1
    def strip(a, b):
        for i in range(8): F.append((a[i], a[(i + 1) % 8], b[(i + 1) % 8], b[i]))
    def cap(r, tip):
        c = add(tip)
        for i in (0, 2, 4, 6): F.append((r[i], r[(i + 1) % 8], c, r[i - 1]))
    def ring(c, s, n, a, b): return [add(np.array(c) + s * x * a + n * y * b) for x, y in OCT]

    top, bot, mi, mo = [], [], [], []   # mi=親指側の側面、mo=小指側
    for i, (u, vc, hw, h, d) in enumerate(PALM):
        k = i / (len(PALM) - 1); arch = lambda t: (1 - abs(t) ** 2.5) ** (1 / 2.5)
        top.append([add((u + k * 3 * (1 - t * t), vc + hw * t, h * arch(t) * 1.04)) for t in COL])
        # 掌の中央を浅くくぼませ、親指の付け根と小指側をふくらませる
        def under(t):
            w = -d * arch(t) * 1.02
            w += 3.6 * np.exp(-((t + .02) / .33) ** 2) * np.exp(-((u - 46) / 20) ** 2)
            w -= 4.5 * np.exp(-((t - .68) / .3) ** 2) * np.exp(-((u - 28) / 17) ** 2)
            w -= 1.6 * np.exp(-((t + .7) / .3) ** 2) * np.exp(-((u - 30) / 22) ** 2)
            return w
        bot.append([add((u, vc + hw * t, under(t))) for t in COL])
        mi.append(None if i == 2 else add((u, vc + hw * 1.03 + (1.5 if i == 1 else 0), -1.0))); mo.append(add((u, vc - hw * 1.03, -1.0)))
    for i in range(len(PALM) - 1):
        for j in range(8):
            F.append((top[i][j], top[i][j + 1], top[i + 1][j + 1], top[i + 1][j]))
            F.append((bot[i][j], bot[i + 1][j], bot[i + 1][j + 1], bot[i][j + 1]))
        F.append((top[i][8], mo[i], mo[i + 1], top[i + 1][8])); F.append((mo[i], bot[i][8], bot[i + 1][8], mo[i + 1]))
        if i not in (1, 2):  # 1,2 は親指の穴
            F.append((mi[i], top[i][0], top[i + 1][0], mi[i + 1])); F.append((bot[i][0], mi[i], mi[i + 1], bot[i + 1][0]))

    bases = []; up = np.array([0, 0, 1.])
    for b, t, r in FINGERS.values():
        b, t = np.array(b), np.array(t); d = (t - b) / np.linalg.norm(t - b); s = np.cross(d, up); s /= np.linalg.norm(s)
        n = np.cross(s, d); prev = None
        for f, kw, kh in RINGS:
            sag = 2.2 * np.sin(np.pi * f)          # 軽く山なりにして力の抜けた指にする
            cur = ring(b + (t - b) * f + n * sag, s, n, r * kw, r * kh)
            if prev: strip(prev, cur)
            else:
                bases.append(cur)
                for i, h in ((0, 1.7), (2, 1.7), (4, -1.4), (6, -1.4)): V[cur[i]] += h * n - 3 * d   # 股の上下の縁を寝かせ、水かきをなだらかにする
            prev = cur
        cap(prev, t)
    T, B = top[-1], bot[-1]
    for k, r in enumerate(bases):
        j = 2 * k
        F += [(T[j], T[j + 1], r[1], r[0]), (T[j + 1], T[j + 2], r[2], r[1]), (B[j + 1], B[j], r[6], r[5]), (B[j + 2], B[j + 1], r[5], r[4])]
        if k < 3:  # 指の股
            q = bases[k + 1]; c = j + 2
            F += [(T[c], q[0], r[2]), (B[c], r[4], q[6]), (r[2], q[0], q[7], r[3]), (r[3], q[7], q[6], r[4])]
    a, z = bases[0], bases[3]
    F += [(mi[-1], T[0], a[0], a[7]), (B[0], mi[-1], a[7], a[6]), (T[8], mo[-1], z[3], z[2]), (mo[-1], B[8], z[4], z[3])]

    prev = [top[1][0], top[2][0], top[3][0], mi[3], bot[3][0], bot[2][0], bot[1][0], mi[1]]
    C = np.array([c for c, *_ in THUMB] + [THUMB_TIP], float)
    for i, (c, a, b, yaw, roll) in enumerate(THUMB):
        d = C[i + 1] - C[max(i - 1, 0)]; d /= np.linalg.norm(d); h = np.hypot(d[0], d[1]); y = np.radians(yaw); d[:2] = h * np.cos(y), h * np.sin(y); s = np.cross(d, up); s /= np.linalg.norm(s); n = np.cross(s, d)
        q = np.radians(roll); s, n = np.cos(q) * s + np.sin(q) * n, np.cos(q) * n - np.sin(q) * s
        cur = ring(c, s, n, a, b); strip(prev, cur); prev = cur
    cap(prev, THUMB_TIP)
    return np.array(V), F

def subdivide(V, F):
    """Catmull-Clark。元の頂点は番号を保ったまま先頭に残る"""
    n = len(V); E, ef = {}, []
    for k, f in enumerate(F):
        for a, b in zip(f, f[1:] + f[:1]):
            e = (min(a, b), max(a, b))
            if e not in E: E[e] = len(E); ef.append([])
            ef[E[e]].append(k)
    fp = np.array([V[list(f)].mean(0) for f in F]); ep = np.zeros((len(E), 3))
    Q, R, cnt, B = np.zeros_like(V), np.zeros_like(V), np.zeros(n), {}
    for (a, b), i in E.items():
        m = (V[a] + V[b]) / 2; R[a] += m; R[b] += m; cnt[a] += 1; cnt[b] += 1
        if len(ef[i]) == 1: ep[i] = m; B.setdefault(a, []).append(b); B.setdefault(b, []).append(a)
        else: ep[i] = (V[a] + V[b] + fp[ef[i]].sum(0)) / 4
    nf = np.zeros(n)
    for k, f in enumerate(F):
        for a in f: Q[a] += fp[k]; nf[a] += 1
    c = cnt[:, None]; N = (Q / nf[:, None] + 2 * R / c + (c - 3) * V) / c
    for a, (p, q) in B.items(): N[a] = .75 * V[a] + .125 * (V[p] + V[q])
    key = lambda a, b: n + E[min(a, b), max(a, b)]; o = n + len(E)
    return np.r_[N, ep, fp], [(a, key(a, f[(i + 1) % len(f)]), o + k, key(f[i - 1], a)) for k, f in enumerate(F) for i, a in enumerate(f)]

def check(V, F):
    """開いた縁が手首だけで、面の向きがそろっているか"""
    d = {}
    for f in F:
        for e in zip(f, f[1:] + f[:1]): assert e not in d, f'面の向きが不揃い {e}'; d[e] = 1
    rim = [a for a, b in d if (b, a) not in d]
    assert len(rim) == 20 and np.allclose(V[rim, 0], 0), '手首以外に穴がある'

def surface(level):
    V, F = cage(); check(V, F)
    for _ in range(level): V, F = subdivide(V, F)
    L, H = V, F
    for _ in range(3): L, H = subdivide(L, H)   # 極限曲面に十分近い位置
    P = L[:len(V)]; fn = np.zeros_like(L)
    for f in H:
        a, b, c, e = L[list(f)]; n = np.cross(c - a, e - b)
        for i in f: fn[i] += n
    N = fn[:len(V)]; N /= np.linalg.norm(N, axis=1)[:, None]  # 法線も曲面から取る
    T = []
    for f in F:
        if len(f) == 3: T.append(f); continue
        a, b, c, e = f  # 短い対角線で割る
        T += [(a, b, c), (a, c, e)] if np.linalg.norm(P[a] - P[c]) <= np.linalg.norm(P[b] - P[e]) else [(a, b, e), (b, c, e)]
    return P, N, np.array(T), F

def main():
    P, N, T, F = surface(C['subdiv'])
    if not (np.isfinite(P).all() and np.isfinite(N).all()): ap.error('面がつぶれている。点が重なっていないか設定を見直す')
    if len(P) > 65535: ap.error('頂点が多すぎる')
    M = np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0.]])            # (u,v,w) → (x=u, y=w, z=v)
    P, N = P @ M * C['hand_length_m'] / 170, N @ M
    def outward(P, N, T):
        a, b, c = (P[T[:, i]] for i in range(3)); n = np.cross(b - a, c - a)
        return T if (n * N[T].sum(1)).sum() > 0 else T[:, ::-1]
    # 法線を外側へそろえる（体積の符号で判定）
    a, b, c = (P[T[:, i]] - P.mean(0) for i in range(3)); vol = (a * np.cross(b, c)).sum(); n0 = np.cross(b - a, c - a)
    if ((n0 * N[T[:, 0]]).sum() < 0) != (vol < 0): N = -N
    g = G.GLTF2(asset=G.Asset(version='2.0', generator='build_hand.py')); blob = bytearray()
    def acc(a, typ, ct, tg):
        b = a.tobytes(); g.bufferViews.append(G.BufferView(buffer=0, byteOffset=len(blob), byteLength=len(b), target=tg)); blob.extend(b); blob.extend(b'\0' * (-len(blob) % 4))
        mm = dict(min=a.min(0).tolist(), max=a.max(0).tolist()) if typ == 'VEC3' else {}
        g.accessors.append(G.Accessor(bufferView=len(g.bufferViews) - 1, componentType=ct, count=len(a), type=typ, **mm)); return len(g.accessors) - 1
    col = [((int(C['skin'][i:i + 2], 16) / 255 + .055) / 1.055) ** 2.4 for i in (1, 3, 5)] + [1.0]
    g.materials.append(G.Material(name='Skin', pbrMetallicRoughness=G.PbrMetallicRoughness(baseColorFactor=col, metallicFactor=0, roughnessFactor=.9)))
    g.nodes.append(G.Node(name='Hands', children=[1, 2]))
    for name, sx in (('Hand_L', 1), ('Hand_R', -1)):
        p, n = P * [sx, 1, 1], N * [sx, 1, 1]; t = outward(p, n, T)
        at = G.Attributes(POSITION=acc(p.astype('<f4'), 'VEC3', 5126, 34962), NORMAL=acc(n.astype('<f4'), 'VEC3', 5126, 34962))
        g.meshes.append(G.Mesh(name=name, primitives=[G.Primitive(attributes=at, indices=acc(t.astype('<u2').ravel(), 'SCALAR', 5123, 34963), material=0)]))
        g.nodes.append(G.Node(name=name, mesh=len(g.meshes) - 1, translation=[sx * C['wrist_gap_m'] / 2, 0, 0]))
        print(f'{name}: {len(p)} verts {len(t)} tris')
    g.scenes.append(G.Scene(nodes=[0])); g.scene = 0; g.buffers.append(G.Buffer(byteLength=len(blob))); g.set_binary_blob(bytes(blob)); g.save_binary(str(ARGS.out))
    if ARGS.wire:  # プレビュー用: 三角形の対角線を除いた四角形の辺（左手）
        E = {(min(a, b), max(a, b)) for f in F for a, b in zip(f, f[1:] + f[:1])}
        ARGS.wire.write_text(json.dumps([round(float(x), 6) for e in E for i in e for x in P[i]]))
if __name__ == '__main__': main()
