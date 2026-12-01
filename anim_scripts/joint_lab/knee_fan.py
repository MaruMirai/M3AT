"""The elbow's approved layout (two-ring fan, driven crease bones) put on the left knee of Models/v2body.blend.
Ring A is the knee ring (375-383); ring B is cut into the band between it and mid-shin (384-392), and B's back pair
(the crease, behind the knee) is not made: its faces take A's crease pair (380, 381), so the two rings share one crease.
Posed as the elbow is: A's and B's fronts wholly on knee_half (turned half the bend), the crease pair wholly on
knee_crease (knee_half's child, pushed out along the bend's inner diagonal by r (1/cos(b/2) - 1), capped at CAP r),
plain linear skinning. Fits the crease's place along the leg (sC), A's front (sA) and B's (sB), each ring a straight
line from the crease; optionally mid-shin's shin share (MID). Scored as crease_half.py: error to the mitre plus the
buried share, 30/60/90/120/145 = 0.15/0.3/0.3/0.2/0.05.
  python3 knee_fan.py <dump.npz> [mid]      (dump: b_export.py of v2body.blend)
Writes knee_fan.npz (left side: places, the cut's edges, r) and knee_fan.png (now | fan, from the side, 0-160)."""
import sys
from jointlab import *
from mitre import MitreJoint
from fitjoint import ray_hit
CAP = 1.5
DUMP = sys.argv[1]; FIT_MID = 'mid' in sys.argv[2:]
d = dict(np.load(DUMP)); V0 = d['V']; W0 = d['W']; names = list(d['names'])
A = list(range(375, 384)); MS = list(range(384, 393)); AC = [380, 381]
AM = [i for i in A if i not in AC]
polys = []; k = 0
for n in d['P']: polys.append([int(x) for x in d['Pv'][k:k + n]]); k += n
# the cut: a new vertex on each straight edge A[k]-MS[k], but the crease pair's edges take A's own crease vertices
newv = {}; NV = []
def cut(a, b):
    if a in AC: return a
    if (a, b) not in newv: newv[(a, b)] = len(V0) + len(NV); NV.append(V0[a] + 0.3 * (V0[b] - V0[a]))
    return newv[(a, b)]
band = set(A) | set(MS)
out = [p for p in polys if not (set(p) <= band and set(p) & set(A) and set(p) & set(MS))]
for q in range(9):
    k0, k1 = A[q], A[(q + 1) % 9]; m0, m1 = MS[q], MS[(q + 1) % 9]
    c0, c1 = cut(k0, m0), cut(k1, m1)
    out += [[c1, k1, k0, c0], [m1, c1, c0, m0]]
T = []
for p in out:
    p2 = [v for i, v in enumerate(p) if v != p[i - 1]]            # a quad with a welded edge is a triangle
    if len(p2) >= 3: T += [(p2[0], p2[i], p2[i + 1]) for i in range(1, len(p2) - 1)]
T = np.array(T)
BM = [newv[(a, b)] for a, b in zip(AM, [MS[A.index(a)] for a in AM])]
V1 = np.vstack([V0, NV])
Wn = np.array([W0[a] * 0.7 + W0[b] * 0.3 for (a, b) in newv])
W1 = np.vstack([W0, Wn])
# orientation: the band's new faces must turn the way the old ones did (outward)
vol0 = volume(V0, d['T']); vol1 = np.einsum('ij,ij->i', V1[T[:, 0]], np.cross(V1[T[:, 1]], V1[T[:, 2]])).sum() / 6
assert abs(abs(vol1) - vol0) < 5e-3 * vol0, (vol0, vol1)   # the band re-split moves the surface a little
sgn0 = np.sign(np.einsum('ij,ij->i', V0[d['T'][:, 0]], np.cross(V0[d['T'][:, 1]], V0[d['T'][:, 2]])).sum())
if np.sign(vol1) != sgn0: raise SystemExit('band faces turned inside out')
d1 = dict(d); d1.update(V=V1, W=W1, T=T)
j = MitreJoint(d1, 'thigh.L', 'shin.L', 'foot.L', (1, 0, 0), (0, 1, 0), zone=2.6, capsule=2.0); j.ideal_density = 120.0
Ts = d['T'][j.in_limb(V0[d['T']].mean(1))]
h0 = -(V1 - j.J) @ j.inner                                         # > 0 on the outer side (the kneecap)
hc = h0[AC].mean(); hb = h0[A].max()
f = lambda i: float(np.clip((h0[i] - hc) / (hb - hc), 0, 1))
def place(i, s_t):
    axis = j.dl if s_t >= 0 else j.du; base = j.J + s_t * axis
    rad = (V1[i] - j.J) - ((V1[i] - j.J) @ j.n_cut) * j.n_cut; rad -= (rad @ axis) * axis; rad /= np.linalg.norm(rad)
    p = ray_hit(base[None], rad[None], V0, Ts)[0]; return V1[i] if np.isnan(p[0]) else p
si, ti_ = names.index('shin.L'), names.index('thigh.L')
def build(x):
    sC, sA, sB = x[:3]
    V = V1.copy(); W = W1.copy()
    for i in AC: V[i] = place(i, sC)
    for a, b in zip(AM, BM):
        V[a] = place(a, sC + (sA - sC) * f(a)); V[b] = place(b, sC + (sB - sC) * f(a))
    if len(x) > 3:                                                  # mid-shin's shin share
        for i in MS:
            tot = W[i].sum(); W[i] = 0; W[i, si] = x[3] * tot; W[i, ti_] = (1 - x[3]) * tot
    return V, W
r_of = lambda V: float(((V[AC] - j.J) @ j.inner).mean())
def formula(r, deg): return min(r * (1 / np.cos(np.radians(deg) / 2) - 1), CAP * r)
def pose(V, W, deg):
    P = j.pose(V, W, deg); Rh = rotmat(j.axis, deg / 2); out = Rh @ j.inner; push = formula(r_of(V), deg)
    for i in AM + BM: P[i] = Rh @ (V[i] - j.J) + j.J
    for i in AC: P[i] = Rh @ (V[i] - j.J) + j.J + push * out
    return P
def normals(P, TT):
    n = np.cross(P[TT[:, 1]] - P[TT[:, 0]], P[TT[:, 2]] - P[TT[:, 0]]); return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)
near = np.linalg.norm(V1[T].mean(1) - j.J, axis=1) < j.zone + 1.5; Tn = T[near]; ti, bary = tri_samples(V1, Tn, 60.0)
zf = np.linalg.norm(V1[T].mean(1) - j.J, axis=1) < 3.5
def measure(V, W, P, deg):
    I = j.ideal(deg); S = np.einsum('ij,ijk->ik', bary, P[Tn[ti]]); q = P[Tn[ti]]
    N = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
    m = (np.linalg.norm(S - j.J, axis=1) < j.zone) & j.in_limb(S)
    e = .5 * (nearest(S[m], I).mean() + nearest(I, S[m]).mean()); b = (winding(P, T, S[m] + .01 * N[m]) > .75).mean()
    wl = j.wl(W).copy(); wl[AM + BM + AC] = .5; w = wl[T].mean(1)
    ex = np.array([rotmat(j.axis, deg * a) @ n for a, n in zip(w[zf], normals(V, T)[zf])])
    fl = int(((ex * normals(P, T)[zf]).sum(1) < 0).sum())
    return e, b, fl, 100 * (volume(P, T) / volume(V, T) - 1)
ANG = {30: .15, 60: .3, 90: .3, 120: .2, 145: .05}
def evaluate(x, detail=False):
    V, W = build(x); s = (V - j.J) @ j.n_cut
    tot = 5 * np.clip(0.08 - (s[BM] - s[AM]), 0, None).sum()      # B's front below A's
    rows = []
    for deg, fr in (ANG if not detail else {**ANG, 160: 0}).items():
        e, b, fl, v = measure(V, W, pose(V, W, deg), deg); tot += fr * (e + b + 0.02 * fl)
        if detail: rows.append('%d: err %.3f bur %2.0f%% turned %d vol %+.2f%%' % (deg, e, 100 * b, fl, v))
    return (tot, rows) if detail else tot
# the old knee as it is (linear, its own weights), for comparison
now = []
for g in (30, 60, 90, 120, 145, 160):
    e, b, fl, v = measure(V1, W1, j.pose(V1, W1, g), g); now.append('%d: err %.3f bur %2.0f%% vol %+.2f%%' % (g, e, 100 * b, v))
print('now (linear, its own weights):\n  ' + '\n  '.join(now), flush=True)
sA0 = float(((V0[AM] - j.J) @ j.n_cut).mean()); sC0 = float(((V0[AC] - j.J) @ j.n_cut).mean())
print('A now: crease s %.2f, front s %.2f; r %.2f' % (sC0, sA0, r_of(V1)), flush=True)
x = [sC0, sA0, sA0 + 0.5] + ([0.8] if FIT_MID else [])
c, rows = evaluate(x, True); print('seed %.4f\n  ' % c + '\n  '.join(rows), flush=True)
step = [0.15, 0.15, 0.15] + ([0.1] if FIT_MID else []); best = c
for it in range(12):
    imp = 0
    for k in range(len(x)):
        for sg in (1, -1):
            tr = list(x); tr[k] += sg * step[k]
            if k == 3: tr[k] = float(np.clip(tr[k], 0, 1))
            cc = evaluate(tr)
            if cc < best - 1e-6: best, x = cc, tr; imp += 1; break
        else: step[k] *= 0.6
    print('  iter %d %.4f %s' % (it, best, np.round(x, 3).tolist()), flush=True)
    if not imp and max(step) < 0.01: break
c, rows = evaluate(x, True); print('FIT %.4f\n  ' % c + '\n  '.join(rows))
V, W = build(x); r = r_of(V)
print('crease s %.2f, A front %.2f, B front %.2f%s; r %.3f' % (x[0], x[1], x[2], ', mid-shin shin %.2f' % x[3] if FIT_MID else '', r))
np.savez('knee_fan.npz', V=V, W=W, T=T, x=np.array(x), r=r, cap=CAP, J=j.J, n=j.n_cut, inner=j.inner, axis=j.axis,
         newv=np.array([(a, b, i) for (a, b), i in newv.items()]), AC=np.array(AC), AM=np.array(AM), BM=np.array(BM))
# pictures: from the outside of the leg, now (linear) | fan, at 0/45/90/120/145/160
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
try:
    import zr
    from PIL import Image
    rows = []
    for deg in (0, 45, 90, 120, 145, 160):
        row = []
        for P, TT in ((j.pose(V1, W1, deg), T), (pose(V, W, deg), T)):
            Tz = TT[(np.linalg.norm(P[TT].mean(1) - j.J, axis=1) < 4.0) & (V1[TT].mean(1)[:, 0] > 0.2)]
            ax = j.axis; y = -j.du; xx = np.cross(y, ax); xx /= np.linalg.norm(xx); y = np.cross(ax, xx); Rm = np.array([xx, y, ax])
            cc = Rm @ j.J; h = 3.6
            E = sorted({tuple(sorted((t[k], t[(k + 1) % 3]))) for t in Tz for k in range(3)})
            row.append(zr.render(P, Tz, Rm, box=(cc[0] - h, cc[0] + h, cc[1] - h, cc[1] + h), width=260, edges=True, edge_list=E))
        rows.append(zr.row(row))
    im = Image.new('RGB', (max(q.width for q in rows), sum(q.height + 6 for q in rows)), 'white'); yy = 0
    for q in rows: im.paste(q, (0, yy)); yy += q.height + 6
    im.save('knee_fan.png'); print('rendered knee_fan.png')
except Exception as ex: print('no render:', ex)
