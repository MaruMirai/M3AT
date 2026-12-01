"""Tunes the knee's weights on a body that already has the knee helper bones (Models/v2body.blend after Maru's edits,
2026-12-01), on the left side. Posed by plain linear skinning over every bone: the thigh and the rest still, the shin
chain turned by the bend about the knee, knee_half by half of it, knee_crease by half plus the push along the bend's
inner diagonal, r (1/cos(b/2) - 1) capped at CAP r (as the rig's driver).
Maru's two asks: the ring above the fan (the low-thigh ring) takes some of the helpers' weight (its front and sides on
knee_half, its back pair, above the crease, on knee_crease: shares wF, wS, wB fitted), and ring A's outer side (the
kneecap side: OUTER = 1 or 3 vertices) goes wholly on the thigh, as on the elbow, where the two outermost of ring A
are on the upper arm alone. Score as knee_fan.py.
  python3 knee_tune.py <dump.npz> <outer 1|3>
Writes knee_tune_<outer>.npz (weights by vertex for the rings changed, left side) and knee_tune_<outer>.png."""
import sys
from jointlab import *
from mitre import MitreJoint
DUMP = sys.argv[1]; OUTER = int(sys.argv[2]); CAP = 1.5
d = dict(np.load(DUMP)); V = d['V']; W0 = d['W']; T = d['T']; names = list(d['names'])
bi = {n: k for k, n in enumerate(names)}
j = MitreJoint(d, 'thigh.L', 'shin.L', 'foot.L', (1, 0, 0), (0, 1, 0), zone=2.6, capsule=2.0); j.ideal_density = 120.0
M = V * [-1, 1, 1]
def by_group(g): return [i for i in range(len(V)) if V[i, 0] > 0 and W0[i, bi[g]] > 0.5]
AC = by_group('knee_crease.L'); HALF = by_group('knee_half.L')
assert len(AC) == 2, AC
s = (V - j.J) @ j.n_cut; h = -(V - j.J) @ j.inner
# ring A: the half-bone vertices on the thigh side of the crease's line; the ring above: the 9 nearest the knee above
A = [i for i in HALF if s[i] < s[AC].mean() + 0.15]
B = [i for i in HALF if i not in A]
thigh = bi['thigh.L']
above = sorted([i for i in range(len(V)) if V[i, 0] > 0 and W0[i, thigh] > 0.85 and j.in_limb(V[i:i + 1])[0]
                and -1.6 < s[i] < -0.4], key=lambda i: s[i])
above = [i for i in range(len(V)) if i in above and abs(s[i] - np.median(s[above])) < 0.35]
print('ring A', A, '| B', B, '| crease', AC, '| above', above)
assert len(above) == 9, len(above)
ang = lambda i: np.degrees(np.arctan2((V[i] - j.J) @ j.axis, h[i]))       # 0 at the very front (kneecap)
OUT = sorted(A, key=lambda i: abs(ang(i)))[:OUTER]
AB = sorted(above, key=lambda i: -h[i])[-2:]                                 # the back pair, over the crease
AF = sorted([i for i in above if i not in AB], key=lambda i: abs(ang(i)))[:OUTER]
AS = [i for i in above if i not in AB + AF]
print('outer (thigh only)', OUT, ' above: front', AF, 'sides', AS, 'back', AB)
r = float(((V[AC] - j.J) @ j.inner).mean())
chain = j.chain; HB, CB = bi['knee_half.L'], bi['knee_crease.L']
def weights(x):
    wF, wS, wB = x; W = W0.copy()
    for i in OUT: W[i] = 0; W[i, thigh] = 1
    for ids, w, b in ((AF, wF, HB), (AS, wS, HB), (AB, wB, CB)):
        for i in ids:
            tot = W0[i].sum(); W[i] = W0[i] * (1 - w); W[i, b] += w * tot
    return W
def pose(W, deg):
    R = rotmat(j.axis, deg); Rh = rotmat(j.axis, deg / 2)
    push = min(r * (1 / np.cos(np.radians(deg) / 2) - 1), CAP * r) * (Rh @ j.inner)
    D = V - j.J; still = V
    full = D @ R.T + j.J; half = D @ Rh.T + j.J; crease = half + push
    tot = W.sum(1, keepdims=True); tot[tot == 0] = 1; Wn = W / tot
    wc = Wn[:, chain].sum(1, keepdims=True); wh = Wn[:, [HB]]; wk = Wn[:, [CB]]
    return (1 - wc - wh - wk) * still + wc * full + wh * half + wk * crease
def normals(P):
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)
near = np.linalg.norm(V[T].mean(1) - j.J, axis=1) < j.zone + 1.5; Tn = T[near]; ti, bary = tri_samples(V, Tn, 60.0)
zf = np.linalg.norm(V[T].mean(1) - j.J, axis=1) < 3.5
def measure(W, deg):
    P = pose(W, deg); I = j.ideal(deg); S = np.einsum('ij,ijk->ik', bary, P[Tn[ti]]); q = P[Tn[ti]]
    N = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
    m = (np.linalg.norm(S - j.J, axis=1) < j.zone) & j.in_limb(S)
    e = .5 * (nearest(S[m], I).mean() + nearest(I, S[m]).mean()); b = (winding(P, T, S[m] + .01 * N[m]) > .75).mean()
    tot = W.sum(1); tot[tot == 0] = 1
    share = (W[:, chain].sum(1) + 0.5 * (W[:, HB] + W[:, CB])) / tot
    ex = np.array([rotmat(j.axis, deg * a) @ n for a, n in zip(share[T].mean(1)[zf], normals(V)[zf])])
    fl = int(((ex * normals(P)[zf]).sum(1) < 0).sum())
    return e, b, fl, 100 * (volume(P, T) / volume(V, T) - 1)
ANG = {30: .15, 60: .3, 90: .3, 120: .2, 145: .05}
def evaluate(W, detail=False):
    tot = 0; rows = []
    for deg, fr in (ANG if not detail else {**ANG, 160: 0}).items():
        e, b, fl, v = measure(W, deg); tot += fr * (e + b + 0.02 * fl)
        if detail: rows.append('%d: err %.3f bur %2.0f%% turned %d vol %+.2f%%' % (deg, e, 100 * b, fl, v))
    return (tot, rows) if detail else tot
c, rows = evaluate(W0, True); print('as it is %.4f\n  ' % c + '\n  '.join(rows), flush=True)
x = [0.3, 0.3, 0.3]
c, rows = evaluate(weights([0, 0, 0]), True); print('outer on the thigh, ring above untouched %.4f\n  ' % c + '\n  '.join(rows), flush=True)
best = evaluate(weights(x)); step = [0.15] * 3
for it in range(10):
    imp = 0
    for k in range(3):
        for sg in (1, -1):
            tr = list(x); tr[k] = float(np.clip(tr[k] + sg * step[k], 0, 1))
            cc = evaluate(weights(tr))
            if cc < best - 1e-6: best, x = cc, tr; imp += 1; break
        else: step[k] *= 0.6
    print('  iter %d %.4f %s' % (it, best, np.round(x, 3).tolist()), flush=True)
    if not imp and max(step) < 0.02: break
W = weights(x); c, rows = evaluate(W, True)
print('FIT outer %d: %.4f, ring above front %.2f sides %.2f on knee_half, back %.2f on knee_crease\n  ' % (OUTER, c, *x) + '\n  '.join(rows))
ch = sorted(set(OUT + AF + AS + AB))
np.savez('knee_tune_%d.npz' % OUTER, ids=np.array(ch), pos=V[ch], W=W[ch], names=np.array(names), x=np.array(x),
         OUT=np.array(OUT), AF=np.array(AF), AS=np.array(AS), AB=np.array(AB))
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
try:
    import zr
    from PIL import Image
    rows = []
    for deg in (0, 45, 90, 120, 145):
        row = []
        for side in (1, -1):
            for WW in (W0, W):
                P = pose(WW, deg)
                Tz = T[(np.linalg.norm(P[T].mean(1) - j.J, axis=1) < 4.0) & (V[T].mean(1)[:, 0] > 0.2)]
                ax = j.axis * side; y = -j.du; xx = np.cross(y, ax); xx /= np.linalg.norm(xx); y = np.cross(ax, xx); Rm = np.array([xx, y, ax])
                cc = Rm @ j.J; hh = 3.4
                E = sorted({tuple(sorted((t[k], t[(k + 1) % 3]))) for t in Tz for k in range(3)})
                row.append(zr.render(P, Tz, Rm, box=(cc[0] - hh, cc[0] + hh, cc[1] - hh, cc[1] + hh), width=220, edges=True, edge_list=E))
        rows.append(zr.row(row))
    im = Image.new('RGB', (max(q.width for q in rows), sum(q.height + 6 for q in rows)), 'white'); yy = 0
    for q in rows: im.paste(q, (0, yy)); yy += q.height + 6
    im.save('knee_tune_%d.png' % OUTER); print('rendered')
except Exception as ex: print('no render:', ex)
