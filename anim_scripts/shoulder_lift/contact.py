"""Where the lift matters for what the hands do, over every frame of anim.txt (body units; one is 0.0422 cells).
1. Both hands on one thing: the hands keep their turns, so the off hand slips on what the other holds by exactly the
   difference of their two drifts. A clip counts as a two-handed hold where the off wrist stays put in the other hand's
   frame (within STILL of its middle place there) in at least HALF of its frames; the slip is read in those frames
   only. That finds hands moving as one, not what is in them: tied, clasped or idle hands can count, and a hold with a
   sliding hand can be missed. Fists closer than 1.6 are counted too, whatever the rest of the clip does.
2. The fist on the figure's own body or head (the Head mesh is in this): nearest vertex within TOUCH, before and after.
   Distances to vertices, not the surface, so they are a guide for which clips to look at.
3. What a re-aim would cost: how far the elbow moves with the wrist put back."""
from lift import *
import collections, json
STILL, HALF, TOUCH = 0.35, 0.5, 1.5
b = body(); R, ci, fi, names, bones = clips(); R = R.astype(float); Hd = np.load(os.path.join(SD, 'head.npz')); ix = {n: k for k, n in enumerate(bones)}
p0 = Pose(b, R, bones); Rl, inf = lift(b, R, bones); dr = {s: inf[s]['drift'] for s in 'LR'}; mag = {s: np.linalg.norm(dr[s], axis=1) for s in 'LR'}
slip = np.linalg.norm(dr['L'] - dr['R'], axis=1); both = np.zeros(len(R), bool)
gap = np.linalg.norm(p0.x['hand.L'] - p0.x['hand.R'], axis=1)
for c in range(len(names)):
    m = np.where(ci == c)[0]
    for h, o in (('R', 'L'), ('L', 'R')):
        rel = np.einsum('pji,pj->pi', R[m, ix['hand.' + h]], p0.x['hand.' + o][m] - p0.x['hand.' + h][m])
        still = np.linalg.norm(rel - np.median(rel, 0), axis=1) < STILL
        if len(m) >= 6 and still.mean() >= HALF: both[m[still]] = True
both |= gap < 1.6
def table(title, val, mask, least, n=26, extra=None):
    rows = []
    for c in sorted(set(ci[mask & (val > least)])):
        m = (ci == c) & mask; k = np.where(m)[0][np.argmax(val[m])]; rows.append((float(val[k]), names[c], int(fi[k]), int((m & (val > least)).sum()), k))
    rows.sort(reverse=True); print('\n%s: %d clips over %.2f' % (title, len(rows), least))
    for r in rows[:n]: print('   %-46s %.2f (%.3f cells) at frame %d, %d frames%s' % (r[1], r[0], r[0] * 0.0422, r[2], r[3], extra(r[4]) if extra else ''))
    return [r[:4] for r in rows]
out = {}
out['slip'] = table('1. Both hands moving as one: the off hand slips by', slip, both, 0.1)
lost = ~both & (slip > 0.3)
print('   (not counted as two-handed, hands drifting over 0.3 apart: %d clips)' % len(set(ci[lost])), [str(names[c]) for c in sorted(set(ci[lost]))][:60])
dn = [x for x, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[x] for x in dn]]; Wh = Hd['W'][:, [list(Hd['bones']).index(x) for x in dn]]; Wh = Wh / Wh.sum(1, keepdims=True)
arm = np.array([x.split('.')[0] in ('shoulder', 'upper_arm', 'forearm', 'hand') or x.startswith('elbow') for x in dn]); tr = W[:, arm].sum(1) < 0.2
VV = np.concatenate([b.V[tr], Hd['V']]); WW = np.concatenate([W[tr], Wh]); nb = tr.sum()
p1 = Pose(b, Rl, bones); fist = lambda p, s: p.at('hand.' + s, (b.head['hand.' + s] + b.tail['hand.' + s]) / 2)
near0 = {}; near1 = {}; onhead = {}
for s in 'LR':
    f0, f1 = fist(p0, s), fist(p1, s); near0[s] = np.full(len(R), 99.0); near1[s] = np.full(len(R), 99.0); onhead[s] = np.zeros(len(R), bool)
    k = np.where(mag[s] > 0.1)[0]; q, t = p0.arrays(dn)
    for a in range(0, len(k), 400):
        j = k[a:a + 400]; X = lbs(VV, WW, q[j], t[j]); d0 = np.linalg.norm(X - f0[j][:, None], axis=2)
        near0[s][j] = d0.min(1); near1[s][j] = np.linalg.norm(X - f1[j][:, None], axis=2).min(1); onhead[s][j] = d0.argmin(1) >= nb
for s in 'LR':
    out['touch' + s] = table('2. The %s fist near its own body or head (within %.1f before or after): the hand moves by' % (s, TOUCH), mag[s], np.minimum(near0[s], near1[s]) < TOUCH, 0.25, 16,
        lambda k, s=s: '  nearest vertex %.2f -> %.2f (%s)' % (near0[s][k], near1[s][k], 'head' if onhead[s][k] else 'body'))
Rr, ir = lift(b, R, bones, reaim=np.ones(len(R), bool))
for s in 'LR':
    k = mag[s] > 0.1; e = ir[s]['elbow'][k]; left = np.linalg.norm(ir[s]['drift'][k], axis=1)
    print('\n3. re-aim, %s: over %d frames the elbow moves p50/90/max %s; wrist still off by up to %.3f; elbow moved / drift, median %.2f' % (s, k.sum(), np.percentile(e, [50, 90, 100]).round(2), left.max(), np.median(e / mag[s][k])))
json.dump(out, open(os.path.join(SD, 'contact.json'), 'w'))
