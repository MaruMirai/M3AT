import sys, json, numpy as np
sys.path.insert(0, 'anim_scripts/forearm_twist'); import pose_all
S = sys.argv[1]; rest = json.load(open(S + '/v2rest.json')); M = np.load(S + '/mesh.npz'); V0 = M['V']
D = np.load('Models/unused/chibi_v2/clips_v2.npz'); cn = [str(n) for n in D['names']]; gb = [str(b) for b in D['bones']]
W = [tuple(w.split(':')) for w in sys.argv[2].split(',')]
idx = [int(np.where((D['clip'] == cn.index(c)) & (D['frame'] == int(f)))[0][0]) for c, f in W]
X, K, kn = pose_all.run(S + '/v2obj.blend', D['R'][idx], gb); ki = {n: i for i, n in enumerate(kn)}
for s in 'LR':
    eh, hh = np.array(rest['forearm.' + s]['head']), np.array(rest['hand.' + s]['head'])
    rings = {'elbow ring': M['w_elbow_half.' + s] > 0.5, 'forearm ring': M['w_fore_roll.' + s] > 0.99, 'wrist ring': M['w_wrist_half.' + s] > 0.99}
    def offs(P, e, h):
        a = (h - e) / np.linalg.norm(h - e); out = {}
        for n, m in rings.items():
            c = P[m].mean(0); v = c - e; v -= (v @ a) * a; r = np.linalg.norm(P[m] - c, axis=1).mean(); out[n] = (v, r)
        return out
    o0 = offs(V0, eh, hh)
    print(s, 'rest: ring centre off the elbow-wrist line ' + ', '.join('%s %.3f (radius %.2f)' % (n, np.linalg.norm(v), r) for n, (v, r) in o0.items()))
    for p, (c, f) in enumerate(W):
        Ke, Kh = K[p, ki['forearm.' + s]], K[p, ki['hand.' + s]]
        e = Ke[:, :3] @ eh + Ke[:, 3]; h = Kh[:, :3] @ hh + Kh[:, 3]
        o = offs(X[p], e, h)
        # how far each ring's centre has moved sideways against where the forearm would carry it rigidly
        print('  %-10s' % (c[:8] + ':' + f), ', '.join('%s %.3f' % (n, np.linalg.norm(o[n][0] - K[p, ki['fore_line.' + s], :, :3] @ o0[n][0])) for n in rings), ' (shift against the unrolled forearm line carrying it; a roll T about the bone line gives 2 d sin(T/2))')
