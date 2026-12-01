"""The neck against the Head mesh: the Body's neck top sits inside the Head at rest (hidden). Posed, any of it that
comes out of the Head shows; and any of the visible neck that goes into it is hidden. Counts both over the neck poses.
  python3 neck_check.py [weights.npz ...]"""
import numpy as np, sys
from nw import *
b = Body(S + '/base.npz', S + '/K_base.npz'); d = np.load(S + '/base.npz')
HV, HT, HWn, HW = d['HV'], d['HT'], list(d['HWn']), d['HW']
WH = np.zeros((len(HV), len(b.deform)))
for k, n in enumerate(HWn):
    if n in b.bi: WH[:, b.bi[n]] = HW[k]
closed = True
inside0 = winding32(HV, HT, b.V) > 0.5
neck = (b.V[:, 2] > 19.0)
print('Body vertices inside the Head at rest:', int(inside0.sum()), 'of', int(neck.sum()), 'above z 19')
poses = [i for i, x in enumerate(b.names) if x.startswith('iso:neck:') or x.startswith('neck:')]
for f in ['base'] + sys.argv[1:]:
    W = b.W0 if f == 'base' else np.load(f)['W']
    X = b.skin(W, poses=poses); XH = b.skin(WH, poses=poses, V=HV)
    out = []; into = []
    for k in range(len(poses)):
        ins = winding32(XH[k], HT, X[k]) > 0.5
        out.append(int((inside0 & ~ins).sum())); into.append(int((~inside0 & ins & neck).sum()))
    print('%-40s hidden neck coming out of the head: total %d (worst pose %d) | visible neck going in: total %d' % (f[-40:], sum(out), max(out), sum(into)))
