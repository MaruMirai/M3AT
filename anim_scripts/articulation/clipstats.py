"""What the clips ask of the joints: the collar bone's lift against the arm's, and each limb's roll (swing-twist) at each joint."""
import sys; sys.path.insert(0, '../night_weights')
from lab import *
from animread import read
b = Body(); clips, bones, parents, rest = read(); bi = {n: i for i, n in enumerate(bones)}
keep = [c for c in clips if '~' not in c]
R = np.concatenate([clips[c][0][::3] for c in keep]); src = np.concatenate([[c] * len(clips[c][0][::3]) for c in keep]); print(len(keep), 'clips', len(R), 'frames (every third)')
def rel(a, c): return np.einsum('pji,pjk->pik', R[:, bi[a]], R[:, bi[c]])
arm = b.head['forearm.L'] - b.head['upper_arm.L']; arm /= np.linalg.norm(arm)
d = rel('spine.003', 'upper_arm.L') @ arm; lift = np.degrees(np.arcsin(np.clip(d[:, 2], -1, 1)))
col = b.tail['shoulder.L'] - b.head['shoulder.L']; col /= np.linalg.norm(col)
c = rel('spine.003', 'shoulder.L') @ col; clift = np.degrees(np.arcsin(np.clip(c[:, 2], -1, 1)) - np.arcsin(col[2]))
for lo, hi in ((-90, -60), (-60, -30), (-30, 0), (0, 30), (30, 60), (60, 91)):
    m = (lift >= lo) & (lift < hi)
    if m.sum(): print('arm %4d..%3d above level: %5.1f%% of frames, collar bone lift p10 %5.1f p50 %5.1f p90 %5.1f' % (lo, hi, 100 * m.mean(), *np.percentile(clift[m], [10, 50, 90])))
print('most raised:', [(x, round(v)) for x, v in sorted({x: lift[src == x].max() for x in set(src)}.items(), key=lambda t: -t[1])[:14]])
def ax(a, z): v = b.head[z] - b.head[a]; return v / np.linalg.norm(v)
for par, ch, a in (('spine.003', 'upper_arm', ('upper_arm.L', 'forearm.L')), ('shoulder', 'upper_arm', ('upper_arm.L', 'forearm.L')), ('upper_arm', 'forearm', ('forearm.L', 'hand.L')),
                   ('forearm', 'hand', ('forearm.L', 'hand.L')), ('spine', 'thigh', ('thigh.L', 'shin.L')), ('thigh', 'shin', ('shin.L', 'foot.L'))):
    pn = par if par.startswith('spine') else par + '.L'; q = matq(rel(pn, ch + '.L')); s, t = twist(q, ax(*a))
    print('%-10s>%-10s roll p50 %5.1f p90 %5.1f p99 %5.1f max %5.1f | swing p50 %5.1f p90 %5.1f p99 %5.1f' % (pn, ch, *np.percentile(angle(t), [50, 90, 99, 100]), *np.percentile(angle(s), [50, 90, 99])))
