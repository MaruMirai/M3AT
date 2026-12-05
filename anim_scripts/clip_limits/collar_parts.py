"""The clip's collar turn (shoulder on spine.003) split into: elevation (+ up), protraction (+ forward), and twist about the
collarbone, degrees from rest, in the chest's own rest frame (Blender: x out to the side, -y forward, z up).
python3 collar_parts.py <rest.json> <clips.npz> [<other clips.npz>]"""
import sys, numpy as np, collections
from limits import *
def parts(Q, d0, s):
    d = Q @ d0; sg = 1 if s == 'L' else -1
    el = np.degrees(np.arcsin(np.clip(d[2], -1, 1)) - np.arcsin(np.clip(d0[2], -1, 1)))
    pr = np.degrees(np.arctan2(-d[1], sg * d[0]) - np.arctan2(-d0[1], sg * d0[0]))
    S = swing(d0, d); T = S.T @ Q   # the twist left after the swing, about d0
    w = np.sqrt(max(0, 1 + np.trace(T))) / 2; v = np.array([T[2, 1] - T[1, 2], T[0, 2] - T[2, 0], T[1, 0] - T[0, 1]]) / (4 * max(w, 1e-9))
    tw = np.degrees(2 * np.arctan2(v @ d0, w)) * sg
    return el, pr, tw
if __name__ == '__main__':
    rest = load_rest(sys.argv[1])
    for path in sys.argv[2:]:
        D = np.load(path); gb = [str(b) for b in D['bones']]; cn = [str(n) for n in D['names']]; rig = Rig(rest, gb)
        print('==', path)
        for s in 'LR':
            A = Arm(rig, s); d0 = rig.dir['shoulder.' + s]
            X = np.array([parts(r[A.ch].T @ r[A.sh], d0, s) for r in D['R']])
            for k, n in enumerate(('elevation', 'protraction', 'twist')):
                print(s, '%-11s p1 %4.0f p5 %4.0f p50 %4.0f p95 %4.0f p99 %4.0f  min %4.0f max %4.0f' % (n, *np.percentile(X[:, k], [1, 5, 50, 95, 99]), X[:, k].min(), X[:, k].max()))
            for c, f in (('work_crouch', 26), ('work_research_floor', 44), ('lovin_L', 10), ('sleep~3', 10), ('idle', 0), ('drafted_rifle', 0)):
                i = np.where((D['clip'] == cn.index(c)) & (D['frame'] == f))[0][0]; print('   %-20s el %+4.0f pr %+4.0f tw %+4.0f' % ((c,) + tuple(X[i])))
