"""How high and which way the clips raise the arms, and how far they already lift the collar bone."""
from common import *
b = body(); R, ci, fi, names, bones = clips()
rest_d = arm_dir(b, np.eye(3)[None, None].repeat(len(bones), 1), bones, 'L')
print('rest arm: elevation %.1f, plane %.1f' % (elevation(rest_d)[0], plane(rest_d)[0]))
allE, allP, allU = [], [], []
for s in 'LR':
    d = arm_dir(b, R, bones, s); e = elevation(d); p = plane(d); up, fw = collar_lift(b, R, bones, s)
    allE.append(e); allP.append(p); allU.append(up)
    print(s, 'elevation percentiles 50/90/99/max', np.percentile(e, [50, 90, 99]).round(1), e.max().round(1))
    for t in (90, 110, 120, 135, 150, 165):
        m = e > t; print('  over %d: %d frames in %d clips' % (t, m.sum(), len(set(ci[m]))))
    for lo, hi in ((0, 60), (60, 90), (90, 120), (120, 150), (150, 181)):
        m = (e >= lo) & (e < hi)
        if m.sum(): print('  collar lift by the clip at elevation %d-%d: up p10/50/90 %s, forward %s (n=%d)' % (lo, hi, np.percentile(up[m], [10, 50, 90]).round(1), np.percentile(fw[m], [10, 50, 90]).round(1), m.sum()))
E = np.maximum(*allE); 
top = {}
for k in np.argsort(-E):
    c = names[ci[k]]
    if c not in top: top[c] = (round(float(E[k]), 1), int(fi[k]))
    if len(top) >= 60: break
print('clips raising an arm highest:', top)
# where the high arms point
e = np.concatenate(allE); p = np.concatenate(allP)
for lo in (90, 120, 150):
    m = e > lo; h, _ = np.histogram(p[m], bins=[-180, -135, -90, -45, 0, 45, 90, 135, 181]); print('plane histogram above %d (from -180 by 45):' % lo, h)
m = e > 60; h, _ = np.histogram(p[m], bins=[-180, -135, -90, -45, 0, 45, 90, 135, 181]); print('plane above 60:', h)
np.savez(os.path.join(SD, 'arm_stats.npz'), eL=allE[0], eR=allE[1], pL=allP[0], pR=allP[1], uL=allU[0], uR=allU[1])
