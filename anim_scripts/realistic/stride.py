"""The walk cycle (anim.txt) played on the chibi's joints and the realistic body's: how far a planted foot slides back
a cycle against ground_per_cycle, how high the hips must stand, and how far the exporter's joint rule (anchor) would put
each realistic joint from where it should be.  python stride.py"""
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pose_sheet import *
CH_ = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons/Models/chibi")
def clip(name):
    bones, out, on = [], [], False; n = 0
    for l in open(os.path.join(CH_, 'anim.txt')):
        p = l.split()
        if not p: continue
        if p[0] == 'bone': bones.append(p[1])
        elif p[0] == 'clip': on = p[1] == name; n = int(p[2]) if on else n
        elif p[0] == 'k' and on:
            out.append([float(x) for x in p[1:8]])
            if len(out) == n * len(bones): break
    return bones, np.array(out).reshape(n, len(bones), 7)
def to_blender(R):   # game (x, y, z) = (-x, z, -y) of Blender's, to_game in export_frames.py
    G = np.array([[-1, 0, 0], [0, 0, 1], [0, -1, 0.0]]); return np.einsum('ji,...jk,kl->...il', G, R, G)
if __name__ == '__main__':
    b, s, hd, r = bodies()
    print('joint rule (anchor) against the joints built, Blender units:')
    for n in b.bones:
        if n.endswith('.R') or '.R.' in n or is_helper(n): continue
        a = b.head[n] + anchored(b.V, s.V - b.V, b.head[n]); e = np.linalg.norm(a - s.head[n])
        if e > 0.15: print('   %-12s off by %.2f' % (n, e))
    for name in ('walk', 'run3', 'run6', 'idle'):
        bones, K = clip(name); R = to_blender(qmat(K[:, :, :4]))
        res = []
        for body in (b, s):
            p = Pose.__new__(Pose); p.b = body; p.n = len(R); p.q, p.x = {}, {}
            for i, nme in enumerate(body.bones):
                if is_helper(nme): continue
                par = body.bones[body.parent[i]] if body.parent[i] >= 0 else None
                p.q[nme] = matq(R[:, bones.index(nme)]) if nme in bones else p.q[par]
                p.x[nme] = np.repeat(body.head[nme][None], p.n, 0) if par is None else p.at(par, body.head[nme])
            foot = p.x['toe.L']; low = np.minimum(p.x['toe.L'][:, 2], p.x['toe.R'][:, 2])
            span = np.ptp(foot[:, 1]); legs = np.linalg.norm(body.head['shin.L'] - body.head['thigh.L']) + np.linalg.norm(body.head['foot.L'] - body.head['shin.L'])
            res.append((span, legs, (body.head['spine'][2] - low).mean(), p.x['toe.L'][:, 0].mean() - p.x['toe.R'][:, 0].mean(), np.ptp(low)))
        a, c = res
        print('%-5s foot sweep %.2f -> %.2f (x%.3f); leg %.2f -> %.2f (x%.3f); hips over the lower toe %.2f -> %.2f (+%.2f); feet apart %.2f -> %.2f'
              % (name, a[0], c[0], c[0] / max(a[0], 1e-6), a[1], c[1], c[1] / a[1], a[2], c[2], c[2] - a[2], a[3], c[3]))
    # How far the realistic body's lowest point is from where the chibi's is, over clips, by how the hips are placed.
    print('lowest point against the chibi\'s, cells (+ floats, - sunk): constant = the game now (boneMove of the root); scaled = the clip\'s hip height times the standing ratio')
    cell = 0.50565 / 11.94; ratio = s.head['spine'][2] / b.head['spine'][2]
    for name in ('idle', 'walk', 'run3', 'run6', 'sit', 'work_crouch', 'work_tame_kneel', 'meditate', 'crawl', 'lie', 'sleep', 'downed'):
        try: bones, K = clip(name)
        except Exception: continue
        if not len(K): continue
        K = K[::max(1, len(K) // 24)]; R = to_blender(qmat(K[:, :, :4])); low = {}; root = K[:, bones.index('spine'), 5] / cell
        for key, body in (('c', b), ('r', s)):
            RPose.girth = {'elbow_half': 1.0, 'knee_half': 1.0} if key == 'c' else GIRTH
            p = RPose(body, R, bones); X = skin(body, p); base = body.head['spine'][2]
            low[key] = X[:, :, 2].min(1) - base
        lc = (root + low['c']) * cell
        k = (root + (s.head['spine'][2] - b.head['spine'][2]) + low['r']) * cell; sc = (root * ratio + low['r']) * cell
        print('   %-16s hips at %.2f cells: constant %+.3f  scaled %+.3f' % (name, root.mean() * cell, (k - lc).mean(), (sc - lc).mean()))
