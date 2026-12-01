"""Frames of the game's clips on both bodies, the body types in hard poses, and faces turned over at rest.
  python clip_sheet.py <out prefix>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stack import *
from stride import clip, to_blender
out = os.path.abspath(sys.argv[1]); b, s, hd, r = bodies(); L, G = frame(b, s); T = np.concatenate([b.T, hd['T'] + len(b.V)])
VIEW['c'] = ('', 33, [(-1, 0.35, -0.1), (0, 1, -0.1)]); ONE = {'elbow_half': 1.0, 'knee_half': 1.0}
def posed(body, R, bones, HV, girth): RPose.girth = girth; return skin(body, RPose(body, R, bones), hd, HV)
types = [('chibi', b, hd['V'], ONE), ('realistic', s, r['HV'], GIRTH)]
def level(X):   # the feet (or whatever is lowest) on one floor, the middle in the frame's
    X = X.copy(); X[..., 2] -= X[..., 2].min(1)[:, None]; X[..., :2] -= (X[..., :2].min(1) + X[..., :2].max(1))[:, None] / 2; return X
rows, Rs = [], []
for name, fr in (('walk', 0), ('walk', 6), ('walk', 12), ('run6', 4), ('run6', 14), ('idle', 0), ('sit', 0), ('work_crouch', 10), ('crawl', 8), ('drafted_rifle', 0)):
    bones, K = clip(name)
    if len(K): rows.append('%s, frame %d' % (name, fr)); Rs.append(to_blender(qmat(K[min(fr, len(K) - 1), :, :4])))
Rs = np.array(Rs)
for part, sel in ((1, range(0, 5)), (2, range(5, len(rows)))):
    sel = list(sel)
    sheet(out + '_clips_%d.png' % part, [(rows[i], 'c', k) for k, i in enumerate(sel)], [(n, level(posed(x, Rs[sel], bones, HV, g)), T) for n, x, HV, g in types], lambda k, i: np.array([0, 0, 14.5]), None, 330)
names, R, rb = battery(b); want = ['arm down', 'arm overhead', 'hip forward 90', 'both hips 90', 'trunk forward 60', 'knee 120']; pick = [names.index(n) for n in want]
v = []
for k in ('Fat', 'Hulk', 'Female', 'Thin'):
    x = stacked(b, s, L, [(k, 1)], 'chosen'); v.append((k, level(posed(x, R[pick], rb, r['HV'], GIRTH)), T))
sheet(out + '_types_posed.png', [(n, 'c', i) for i, n in enumerate(want)], v, lambda k, i: np.array([0, 0, 14.5]), None, 270)
n0 = tri_normals(b.V, b.T); n0 = n0 / np.linalg.norm(n0, axis=1)[:, None]
def turned(X):
    n = tri_normals(X, b.T); a = np.linalg.norm(n, axis=1) / 2; n = n / (2 * a + 1e-12)[:, None]
    i = np.where((n * n0).sum(1) < 0)[0]; return [(int(t), np.round(X[b.T[t]].mean(0), 1).tolist()) for t in i if X[b.T[t]][:, 0].mean() >= -0.01], float(a.min())
for lab, X in [('realistic', s.V)] + [(k, stacked(b, s, L, m, 'chosen').V) for k, m in MIXES[1:]]:
    print('turned past 90 from the chibi (left side), smallest face: %-18s' % lab, *turned(X))
