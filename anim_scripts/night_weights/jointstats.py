import numpy as np, collections
from animread import read
clips, bones, parents, rest = read()
bi = {b: i for i, b in enumerate(bones)}
pairs = [('spine', 'spine.001'), ('spine.001', 'spine.002'), ('spine.002', 'spine.003'), ('spine.003', 'spine.004'),
         ('spine.004', 'spine.005'), ('spine.005', 'spine.006'), ('spine.003', 'shoulder.L'), ('shoulder.L', 'upper_arm.L'),
         ('spine.003', 'upper_arm.L'),
         ('forearm.L', 'hand.L'), ('hand.L', 'hand.L.001'), ('hand.L.001', 'hand.L.002'), ('hand.L', 'thumb.L'),
         ('thumb.L', 'thumb.L.001'), ('spine', 'pelvis.L'), ('spine', 'thigh.L'), ('shin.L', 'foot.L'), ('foot.L', 'toe.L')]
for a, b in pairs:
    angs = []; best = collections.defaultdict(float)
    for c, (R, H) in clips.items():
        L = np.einsum('fji,fjk->fik', R[:, bi[a]], R[:, bi[b]])   # parent^T child
        ang = np.degrees(np.arccos(np.clip((np.trace(L, axis1=1, axis2=2) - 1) / 2, -1, 1)))
        angs += list(ang); k = c.split('~')[0]; best[k] = max(best[k], ang.max())
    angs = np.array(angs)
    print('%-12s %-12s p50 %5.1f p90 %5.1f p99 %5.1f max %5.1f  deepest %s' % (a, b, *np.percentile(angs, [50, 90, 99, 100]),
          [(k, round(v)) for k, v in sorted(best.items(), key=lambda t: -t[1])[:5]]))
print(len(clips), 'clips', sum(len(R) for R, H in clips.values()), 'frames')
