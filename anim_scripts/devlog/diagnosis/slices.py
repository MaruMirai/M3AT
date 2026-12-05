import sys, json, numpy as np
sys.path.insert(0, 'anim_scripts/forearm_twist'); import pose_all
S = sys.argv[1]; rest = json.load(open(S + '/v2rest.json')); M = np.load(S + '/mesh.npz'); V0, T = M['V'], M['T']
D = np.load('Models/unused/chibi_v2/clips_v2.npz'); cn = [str(n) for n in D['names']]; gb = [str(b) for b in D['bones']]
W = [tuple(w.split(':')) for w in sys.argv[2].split(',')]
idx = [int(np.where((D['clip'] == cn.index(c)) & (D['frame'] == int(f)))[0][0]) for c, f in W]
props = dict(a.split('=') for a in sys.argv[3:])
X, K, kn = pose_all.run(S + '/v2obj.blend', D['R'][idx], gb, **props); ki = {n: i for i, n in enumerate(kn)}
def area(P, e, a):   # cross-section area of the arm's triangles cut by the plane through e across unit a
    d = (P - e) @ a; tot = 0.0; segs = []
    for t in T:
        s = d[t]
        if (s > 0).all() or (s < 0).all(): continue
        pts = []
        for i in range(3):
            j = (i + 1) % 3
            if (s[i] > 0) != (s[j] > 0): u = s[i] / (s[i] - s[j]); pts.append(P[t[i]] + u * (P[t[j]] - P[t[i]]))
        if len(pts) != 2: continue
        n = np.cross(P[t[1]] - P[t[0]], P[t[2]] - P[t[0]]); dd = np.cross(a, n)
        p, q = pts if (pts[1] - pts[0]) @ dd > 0 else pts[::-1]; segs.append((p, q))
    if not segs: return 0
    c = np.mean([p for p, q in segs], 0)
    return 0.5 * sum(np.cross(p - c, q - c) @ a for p, q in segs)
for s in 'LR':
    arm = np.zeros(len(V0))
    for k in M.files:
        if k.startswith('w_') and k.endswith('.' + s) and k[2:].split('.')[0] in ('elbow_half', 'elbow_crease', 'arm_roll', 'fore_roll', 'wrist_half', 'hand', 'arm_mid', 'thumb'): arm += M[k]
    keep = arm > 0.5
    Tk = T[keep[T].all(1)]
    eh, hh = np.array(rest['forearm.' + s]['head']), np.array(rest['hand.' + s]['head'])
    ts = np.arange(0.05, 1.16, 0.1)
    def prof(P, Ke, Kh):
        e = Ke[:, :3] @ eh + Ke[:, 3]; h = Kh[:, :3] @ hh + Kh[:, 3]; a = (h - e) / np.linalg.norm(h - e)
        global T0; return [area_k(P, e + t * (h - e), a) for t in ts]
    def area_k(P, e, a):
        global T
        T_, T = T, Tk; r = area(P, e, a); T = T_; return r
    I = np.hstack([np.eye(3), np.zeros((3, 1))]); r0 = prof(V0, I, I)
    print(s, 'rest area  ', ' '.join('%5.2f' % x for x in r0), ' (t = %s)' % ' '.join('%.2f' % t for t in ts))
    for p, (c, f) in enumerate(W):
        r = prof(X[p], K[p, ki['forearm.' + s]], K[p, ki['hand.' + s]])
        print(s, '%-12s' % (c[:8] + ':' + f), ' '.join('%5.0f' % (100 * a / b) for a, b in zip(r, r0)), '% of rest')
