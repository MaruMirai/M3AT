"""The auto weights with their clear faults mended, keeping their smoothness (the other candidate besides build.py's):
- pelvis.X's weight goes to the trunk bones by height (the clips turn the pelvis bones off the spine only in nine sat poses, from motion
  capture, where they crumpled the belly);
- a bone of the other side (shoulder.R, thigh.R on the left...) off the middle line goes to its own side's twin;
- the thumb bones only on the thumb (its membership field over 0.2), elsewhere to hand.X;
- the shoulder bone only near the shoulder (its weight fades out below the armpit and towards the middle of the chest
  and back; what it gives up goes to the trunk chain by height);
- weights under 0.01 dropped. Rows normalised; frozen rings (the elbows' and knees') as they are.
  python3 clean.py <out.npz>"""
import numpy as np, sys, re
from build import *
import os
PELVIS = os.environ.get('NW_PELVIS', 'height')   # or 'spine': all on spine, as first tried
def cleaned(b, B):
    W = b.norm(b.W0.copy()); D = b.deform; bi = b.bi; V = b.V; x = V[:, 0]
    # the pelvis bones' weight by height along the trunk (all of it on spine pinched the waist where spine.001 turns far
    # off spine: work_visit, crouching), each changeover a smooth step 1.6 cells wide round the joint
    pel = W[:, bi['pelvis.L']] + W[:, bi['pelvis.R']]
    for s in 'LR': W[:, bi['pelvis.' + s]] = 0
    if PELVIS == 'height':
        g1, g2 = (smooth((V[:, 2] - b.head[k][2]) / 1.6 + 0.5) for k in ('spine.001', 'spine.002'))
        W[:, bi['spine']] += pel * (1 - g1); W[:, bi['spine.001']] += pel * g1 * (1 - g2); W[:, bi['spine.002']] += pel * g1 * g2
    else:
        W[:, bi['spine']] += pel
    flip = lambda n: re.sub(r'\.([LR])(?=$|\.)', lambda m: '.' + {'L': 'R', 'R': 'L'}[m.group(1)], n)
    for j, n in enumerate(D):
        if '.R' in n:   # on the left (x > 0.15) a .R bone's weight goes to the .L twin, and the mirror
            m = x > 0.15; W[m, bi[flip(n)]] += W[m, j]; W[m, j] = 0
        if '.L' in n:
            m = x < -0.15; W[m, bi[flip(n)]] += W[m, j]; W[m, j] = 0
    for s in 'LR':
        mth = B.m_th if s == 'L' else B.m_th[B.mi]
        for t in ('thumb.' + s, 'thumb.%s.001' % s):
            m = mth < 0.2; W[m, bi['hand.' + s]] += W[m, bi[t]]; W[m, bi[t]] = 0
        # the shoulder bone: kept fully within the shoulder's own region (its arm membership field over 0.05, or above
        # z 17.8), fading to nothing by membership 0 / z 16.8
        marm = B.m_arm if s == 'L' else B.m_arm[B.mi]
        keep = np.clip(np.maximum(marm / 0.05, (V[:, 2] - 16.8) / 1.0), 0, 1)
        sh = bi['shoulder.' + s]; give = W[:, sh] * (1 - keep); W[:, sh] -= give
        trunk = [bi[n] for n in ('spine', 'spine.001', 'spine.002', 'spine.003')]
        tw = W[:, trunk].sum(1, keepdims=True)
        share = np.where(tw > 1e-6, W[:, trunk] / np.maximum(tw, 1e-9), np.eye(4)[np.clip(np.searchsorted([13.66, 15.25, 17.26], V[:, 2]), 0, 3)])
        W[:, trunk] += give[:, None] * share
    W[W < 0.01] = 0; W = W / W.sum(1, keepdims=True)
    W[B.frozen] = b.norm(b.W0)[B.frozen]
    # exact mirror: average each vertex with its mirror's flipped weights
    perm = [bi[flip(n)] for n in D]
    W = 0.5 * (W + W[B.mi][:, perm])
    return W
if __name__ == '__main__':
    b = Body(S + '/base.npz', S + '/K_base.npz'); B = Builder(b); W = cleaned(b, B)
    np.savez(sys.argv[1], W=W, names=np.array(b.deform), keep=np.where(B.frozen)[0])
    for i in [46, 263, 433, 39, 303, 350, 24, 0, 34]:
        print(i, b.V[i].round(2), {b.deform[k]: round(W[i, k], 2) for k in np.nonzero(W[i] > 0.01)[0]})
