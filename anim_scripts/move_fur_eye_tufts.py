"""Moves the two Furskin tufts (vertices 816-823) over the eyes' outer corners down onto the cheeks, in the exported garment_Furskin.txt
and in Models/garments/Furskin.glb alike. Usage (from the repository root): python3 anim_scripts/move_fur_eye_tufts.py [--write] [drop cells] [inward cells]"""
import sys, collections
import numpy as np
sys.path.insert(0, 'anim_scripts')
import glb_edit as G
WRITE = '--write' in sys.argv
args = [float(a) for a in sys.argv[1:] if a != '--write']
DROP = args[0] if args else 0.055
IN = args[1] if len(args) > 1 else 0.012
C = "M3AT: Maru's 3D Animated Toons/Models/chibi/"
TXT = C + 'garment_Furskin.txt'
GLB = 'Models/garments/Furskin.glb'
L = open(TXT).read().split('\n')
vi = [i for i, l in enumerate(L) if l.startswith('v ')]
ni = [i for i, l in enumerate(L) if l.startswith('n ')]
v = np.array([[float(x) for x in L[i].split()[1:4]] for i in vi])
n = np.array([[float(x) for x in L[i].split()[1:4]] for i in ni])
f = np.array([[int(x) for x in l.split()[1:4]] for l in L if l.startswith('f ')])
par = list(range(len(v)))
def fd(a):
    while par[a] != a:
        par[a] = par[par[a]]; a = par[a]
    return a
for t in f:
    for a in t[1:]:
        par[fd(a)] = fd(t[0])
comp = collections.defaultdict(list)
for i in range(len(v)):
    comp[fd(i)].append(i)
picked = [s for s in comp.values() if any(np.linalg.norm(v[s].mean(0) - np.array([sx * 0.133, 0.979, 0.085])) < 0.01 for sx in (1, -1))]
assert len(picked) == 2, picked
print('tufts', picked)
sk = [l.split() for l in open(C + 'skin.txt')]
sv = np.array([[float(x) for x in q[1:4]] for q in sk if q and q[0] == 'v'])
sf = np.array([[int(x) for x in q[1:4]] for q in sk if q and q[0] == 'f'])
centre = np.array([float(x) for q in sk if q and q[0] == 'centre' for x in q[1:4]])
head = sf[sv[sf].mean(1)[:, 1] > 0.8]
A, B, Cc = sv[head[:, 0]], sv[head[:, 1]], sv[head[:, 2]]
def radius(d):
    """How far the head's skin is from its middle along d (the furthest hit)."""
    e1, e2 = B - A, Cc - A
    h = np.cross(d, e2); a = (e1 * h).sum(1); ok = np.abs(a) > 1e-12
    s = centre - A; u = (s * h).sum(1) / np.where(ok, a, 1)
    q = np.cross(s, e1); w = (q @ d) / np.where(ok, a, 1); t = (e2 * q).sum(1) / np.where(ok, a, 1)
    hit = ok & (u >= 0) & (w >= 0) & (u + w <= 1) & (t > 0)
    return t[hit].max()
def rot(theta):
    c, s = np.cos(theta), np.sin(theta)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
new_v, new_n = v.copy(), n.copy()
def turn(a, b):
    """The rotation taking unit direction a to b."""
    k = np.cross(a, b); sn = np.linalg.norm(k); cs = a @ b
    if sn < 1e-12:
        return np.eye(3)
    k /= sn; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + sn * K + (1 - cs) * K @ K
for s in picked:
    for i in s:
        p = v[i] - centre
        d0 = p / np.linalg.norm(p)
        off = np.linalg.norm(p) - radius(d0)
        q = p + np.array([-np.sign(p[0]) * IN, -DROP, 0.0])
        d1 = q / np.linalg.norm(q)
        new_v[i] = d1 * (radius(d1) + off) + centre
        new_n[i] = turn(d0, d1) @ n[i]
    print(np.round(v[s], 3).tolist(), '->', np.round(new_v[s], 3).tolist())
np.save('/tmp/fur_eye_tufts_moved.npy', new_v)
# the .glb: the same vertices in the same order, x flipped and scaled (fitted: 0.04235, no shift)
j, binary = G.read_glb(GLB)
prim = j['meshes'][0]['primitives'][0]
pr = G.Prim(j, binary, 0, prim)
g = pr.attrs['POSITION']
M = np.array([-1.0, 1.0, 1.0])
X = np.c_[g, np.ones(len(g))]
sol = np.linalg.lstsq(X, v, rcond=None)[0]
sc = sol[1, 1]
assert len(g) == len(v) and np.abs(g * M * sc - v).max() < 1e-4
for s in picked:
    for i in s:
        pr.attrs['POSITION'][i] = new_v[i] / sc * M
        nn = new_n[i] * M
        pr.attrs['NORMAL'][i] = nn / np.linalg.norm(nn)
if WRITE:
    for k, i in enumerate(vi):
        L[i] = 'v %.5f %.5f %.5f' % tuple(new_v[k])
    for k, i in enumerate(ni):
        L[i] = 'n %.5f %.5f %.5f' % tuple(new_n[k])
    open(TXT, 'w').write('\n'.join(L))
    G.write(j, binary, pr, GLB)
    print('written')
