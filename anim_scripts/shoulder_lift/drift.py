"""The hand's drift under the lift, over every frame of anim.txt: per clip, the most each hand moves (body units and
cells) and how high the arm was; what the hand is doing, from the clip's name; and hands that meet (both on one thing)
or touch the head, whose gap the drift changes."""
from lift import *
import collections, re, json
b = body(); R, ci, fi, names, bones = clips()
Hd = np.load(os.path.join(SD, "head.npz"))["V"]; H = max(b.V[:, 2].max(), Hd[:, 2].max()) - b.V[:, 2].min(); cells = 1.25 / H   # FIGURE_HEIGHT: the figure, head and all, is 1.25 cells tall
print('body height %.2f units; one unit = %.4f cells' % (H, cells))
out = []; CH = 4000
for a in range(0, len(R), CH):
    Rk = R[a:a + CH].astype(float); p0 = Pose(b, Rk, bones); Rl, inf = lift(b, Rk, bones); p1 = Pose(b, Rl, bones)
    hh0 = np.linalg.norm(p0.x['hand.L'] - p0.x['hand.R'], axis=1); hh1 = np.linalg.norm(p1.x['hand.L'] - p1.x['hand.R'], axis=1)
    head = lambda p: p.at('spine.006', b.tail['spine.006'] * 0 + b.head['spine.006'] + np.array([0, 0, 2.0]))
    hd0 = {s: np.linalg.norm(p0.x['hand.' + s] - head(p0), axis=1) for s in 'LR'}
    out.append(dict(up=np.stack([inf[s]['up'] for s in 'LR'], 1), fwd=np.stack([inf[s]['fwd'] for s in 'LR'], 1),
                    e=np.stack([inf[s]['e'] for s in 'LR'], 1), drift=np.stack([np.linalg.norm(inf[s]['drift'], axis=1) for s in 'LR'], 1),
                    hh0=hh0, dhh=np.abs(hh1 - hh0), hd0=np.stack([hd0[s] for s in 'LR'], 1)))
D = {k: np.concatenate([o[k] for o in out]) for k in out[0]}
np.savez(os.path.join(SD, 'drift.npz'), clip=ci, frame=fi, names=names, **D)
dr = D['drift'].max(1)
print('frames lifted at all: %d of %d; drift p50/90/99/max over lifted %s units' % ((dr > 1e-4).sum(), len(dr), np.percentile(dr[dr > 1e-4], [50, 90, 99]).round(3)), dr.max().round(3))
for t in (0.05, 0.1, 0.25, 0.5, 1.0):
    m = dr > t; print('  drift over %.2f units (%.3f cells): %d frames in %d clips' % (t, t * cells, m.sum(), len(set(ci[m]))))
KIND = [('weapon', r'^(aim|fire|melee|drafted|draw|reload|holster|throw|snowball|hunker|cover|swing)'),
        ('tool or work', r'^work_'), ('eating', r'^(eat|drink|smoke|joint|spoon_eat)'), ('carrying or another pawn', r'(carr|lovin|spoon|hug|wed|kiss|fireman|pet|stroke|tied|grab)'),
        ('dressing', r'^dress'), ('lying, downed, dying', r'^(sleep|lie|downed|die|knockdown|getup|crawl|dive)')]
def kind(n):
    for k, r in KIND:
        if re.search(r, n): return k
    return 'free'
rows = []
for c in range(len(names)):
    m = ci == c
    if not m.any(): continue
    j = np.argmax(dr[m]); rows.append((float(dr[m].max()), names[c], kind(names[c]), float(D['e'][m].max()), float(D['up'][m].max()), float(D['fwd'][m].max()), float(D['fwd'][m].min()),
                                       float(np.where(D['hh0'][m] < 2.0, D['dhh'][m], 0).max()), float(np.where(D['hd0'][m].min(1) < 3.0, dr[m], 0).max())))
rows.sort(reverse=True)
by = collections.defaultdict(list)
for r in rows:
    if r[0] > 0.05: by[r[2]].append(r)
for k, rs in by.items():
    print('\n%s: %d clips drift over 0.05' % (k, len(rs)))
    for r in rs[:14]: print('   %-44s drift %.2f (%.3f cells)  arm up to %3.0f  lift up %4.1f fwd %+5.1f/%+5.1f  hands-together gap change %.2f  near head %.2f' % (r[1], r[0], r[0] * cells, r[3], r[4], r[5], r[6], r[7], r[8]))
json.dump([dict(zip(['drift', 'clip', 'kind', 'elev', 'up', 'fwd_max', 'fwd_min', 'hands_gap_change', 'near_head_drift'], r)) for r in rows], open(os.path.join(SD, 'drift_by_clip.json'), 'w'), indent=0)
