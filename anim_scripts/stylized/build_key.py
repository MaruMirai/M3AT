"""A stylized body for the v2 body as a shape key: less chibi than the default, still a toon. Longer legs, a longer
torso and a neck that shows, broader shoulders over a narrower waist, slimmer lower legs with a calf, arms that reach
the thigh, chunky hands, and a real foot (heel, arch, instep, toe box) on the vertices cut_feet.py adds.

It reuses the realistic body's tools (anim_scripts/realistic/build_key.py: the limb and trunk carriers, the helper
bones' placing, the shares), with its own proportions, given here as factors on the chibi's own lengths and girths
rather than as absolute adult sizes, so it stays the chibi's family. As there, the head keeps its shape and size and is
only moved to the top of the new neck: ShrinkHead sets its size, and the game's kept-height rule would restore the height.
Blender units and axes: z up, facing -y, the figure's left at +x. Left side worked out, then mirrored.

  python3 build_key.py     reads $STYLIZED_DATA/base.npz and head.npz (articulation/dump.py, realistic/dump_head.py)
                            on the cut copy; writes stylized.npz there"""
import numpy as np, os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, 'Models/unused', os.environ.get('STYLIZED_DATA', 'stylized_2026-12-08_data'))
os.environ['REALISTIC_DATA'] = os.path.basename(DATA)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'realistic'))
import build_key as R   # noqa: E402
from build_key import lerp, smooth, limb, share, LEG, LEG_PART, ARM, ARM_PART, CHIBI   # noqa: E402

# The key's whole amount is this much of the tables below (Maru, 2026-12-08: two thirds). Every move is linear in
# the tables' factors (joints are sums of lengths along kept directions, rows and girths scale about the chibi's), so
# taking this much of each move is the same as taking this much off each factor's excess over 1.
STRENGTH = 2 / 3
# Lengths: each bone's, times this. Directions are all kept, so the clips' turns mean the same.
SPINE = [1.06, 1.12, 1.16, 1.18, 1.45, 1.45]   # root to .001, .001-.002, .002-.003 (belly to chest), .003-.004 (chest), the neck's two
LEGS = dict(thigh=1.20, shin=1.12, foot=1.10, toe=1.15)
ARMS = dict(clavicle=1.14, upper_arm=1.30, forearm=1.26, hand=1.10, hand_across=1.05, fingers=1.10)
# The trunk's rows (the chibi's own, CHIBI in the realistic script: crotch, hip joint, buttock, hip crest, waist, lower
# ribs, chest, pectoral line, armpit, collarbone, neck base, neck top), each row's half width, front and back as
# factors of the chibi's. A V: shoulders and chest out, waist in, the chibi's pear hips and round belly taken in.
#             crotch hipj  butt  crest waist ribs  chest pec   armpit coll  neckb necktop
ROW_W     = [0.90, 0.92, 0.94, 0.96, 1.02, 1.10, 1.13, 1.15, 1.12, 1.10, 1.12, 1.00]
ROW_FRONT = [0.85, 0.82, 0.82, 0.78, 0.78, 0.88, 1.06, 1.12, 1.12, 1.05, 1.00, 1.00]
ROW_BACK  = [0.98, 1.06, 1.14, 1.04, 1.08, 1.12, 1.12, 1.10, 1.06, 1.02, 1.05, 1.00]
# Limb girths along the limb (0 at its top joint, 1 at the middle joint, 2 at the end): (place, side to side, front to
# back, outward shift, backward shift), times the chibi's.
LEG_PLACES = [(0, 0), (0.25, 0.27), (0.81, 0.83), (1, 1), (1.10, 1.09), (1.50, 1.31), (1.86, 1.86), (2, 2)]
LEG_GIRTH = [(0.0, 0.98, 0.95, 0.0, 0.0), (0.27, 0.95, 0.94, 0.02, 0.10), (0.83, 0.84, 0.86, 0.05, 0.04), (1.0, 0.78, 0.80, 0.06, 0.06),
             (1.09, 0.78, 0.80, 0.06, 0.08), (1.31, 0.86, 0.82, 0.04, 0.22), (1.86, 0.58, 0.52, 0.0, 0.05), (2.2, 0.58, 0.55, 0, 0)]
ARM_GIRTH = [(0.0, 1.12, 1.12, 0, 0), (0.2, 1.15, 1.15, 0, 0), (0.9, 0.98, 0.98, 0, 0), (1.0, 0.97, 0.97, 0, 0), (1.1, 1.0, 1.0, 0, 0),
             (1.4, 1.04, 1.04, 0, 0), (2.0, 0.86, 0.86, 0, 0)]
# The foot, by level (0 the sole's underside, 1 the sole's edge, 2 the ring cut_feet.py adds, 3 the ankle ring), about
# the new ankle joint, along the foot bone (forward) and across it: front reach, back reach, half width outside and
# inside, and height above the floor at the toe, the side and the heel. Units of the chibi's (before any scale).
FOOT = [  # front  back  w_out  w_in   z_front z_side z_back
    (3.40, 1.20, 0.92, 0.82, 0.00, 0.00, 0.00),
    (3.50, 1.42, 0.98, 0.90, 0.50, 0.48, 0.52),
    (2.25, 1.36, 0.86, 0.84, 1.18, 0.98, 0.96),
    (0.80, 0.70, 0.74, 0.70, 1.65, 1.88, 2.06)]
ARCH = 0.22         # how far the sole's inner middle is lifted
TOE_SQUARE = 2.5    # the toe box's outline: 2 an ellipse's tip, more a blunter, squarer toe
BALL_W = (0.92, 0.22)   # the front half's width along it: at the ankle, and the most added at the ball
HEEL_W = 0.88       # the heel's width, of the ankle's

# The head's reshape (Maru, 2026-12-08: the chibi's infant head looked out of place on this body): worked out on the
# head as it is at HEAD_SHRINK (the default, 5.3 heads) and added to the key as a fixed move, so it is exact there and
# near it (the game's head scale slider makes small changes), about the face art's eye line (export_frames.FACE_EYES
# head heights above the chin), so the eyes stay where the face art puts them.
HEAD_SHRINK = 1.2   # Maru, 2026-12-08 night: raised from 1.05
EYES = 0.31
FACE_LONG = float(os.environ.get('STYLIZED_FACE_LONG', 0.30))   # the lower face (front only) stretched down this much more
CHIN_FWD = float(os.environ.get('STYLIZED_CHIN_FWD', 0.03))   # the chin brought forward, head heights, most at the chin (less than 0: the muzzle drawn in)
SKULL_LOW = float(os.environ.get('STYLIZED_SKULL_LOW', 0.92))   # the skull above the eye line, its height times this
SKULL_BACK = float(os.environ.get('STYLIZED_SKULL_BACK', 0.90))  # the skull behind the head's middle, its depth times this

def reshape_head(X):
    lo, hi = X.min(0), X.max(0); h = hi[2] - lo[2]; cy = (lo[1] + hi[1]) / 2
    chin = X[X[:, 1] < cy, 2].min(); eye = chin + EYES * h
    q = X.copy(); dz = X[:, 2] - eye
    front = 1 - smooth(X[:, 1], cy - 0.10 * h, cy + 0.20 * h)
    low = np.clip(-dz / (eye - chin), 0, 1)
    q[:, 2] = np.where(dz < 0, eye + dz * (1 + FACE_LONG * front), eye + dz * SKULL_LOW)
    q[:, 1] -= CHIN_FWD * h * low * front
    q[:, 1] = np.where(X[:, 1] > cy, cy + (X[:, 1] - cy) * SKULL_BACK, q[:, 1])
    return q

# Or the head fitted onto another head's surface (Maru, 2026-12-08: "a more standard anime-ish style"): a VRoid base
# model's head (CC0), from ref_head.py. Our eye line and crown are held where they are (the face art's eyes and the
# hats stay put) and the reference is scaled evenly between them, so the chin lands where its proportions put it;
# then each of our vertices goes out or in from the head's middle onto its surface. The ears only ride along.
HEAD = os.environ.get('STYLIZED_HEAD', 'maru')          # 'fit', 'reshape' (the A/B reshape above), 'maru' or 'none'
# 'maru': Maru's own head edit (Models/unused/v2bodyrealheadtest.blend, a Basis edit on the full-size head, dumped to
# HEAD_EDIT): carried to the shrunk head through ShrinkHead's own transform (the best affine fit from the full head to the
# shrunk one), so the edit keeps its proportion at the head's size rather than being added whole to a head half the size.
HEAD_EDIT = os.environ.get('STYLIZED_HEAD_EDIT', 'maru_head_2026-12-08.npz')

def edit_head(s, X):
    e = np.load(os.path.join(DATA, HEAD_EDIT)); B0 = s.hd['V']
    B1 = e['B'] + (B0 - e['old'])   # the dump is in the Head object's own places, ours in the world's ('old': its Basis before the edit)
    A = np.c_[B0, np.ones(len(B0))]; M, *_ = np.linalg.lstsq(A, X, rcond=None)   # full head -> this head (shrunk, moved)
    E = np.c_[B1, np.ones(len(B1))] @ M - A @ M
    print('HEAD Maru edit: %d vertices moved, at most %.3f here (%.3f on the full head)' % ((np.linalg.norm(B1 - B0, axis=1) > 1e-4).sum(), np.linalg.norm(E, axis=1).max(), np.linalg.norm(B1 - B0, axis=1).max()))
    return X + E
HEAD_REF = os.environ.get('STYLIZED_HEAD_REF', 'ref_vroid_base_female.npz')
HEAD_FIT = float(os.environ.get('STYLIZED_HEAD_FIT', 1.0))   # how much of the way onto it

def _unused_ray_hits(o, d, P, T):
    """The nearest hit past o along each ray d on the triangles (Moller-Trumbore), or nan."""
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]; e1, e2 = b - a, c - a
    out = np.full(len(d), np.nan)
    for i, di in enumerate(d):
        pv = np.cross(di, e2); det = (e1 * pv).sum(1); ok = np.abs(det) > 1e-12; inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        tv = o[i] - a; u = (tv * pv).sum(1) * inv; qv = np.cross(tv, e1); v = (di * qv).sum(1) * inv; t = (e2 * qv).sum(1) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6)
        if hit.any(): out[i] = t[hit].min()
    return out

FIT_STEPS = 40      # shrinkwrap rounds: onto the nearest point of the reference, then relaxed toward our mesh's own local shape
FIT_RELAX = 0.5     # how far each round's relaxing goes (keeps triangles from folding where many meet, as at the mouth)
FIT_DETAIL = float(os.environ.get('STYLIZED_FIT_DETAIL', 0.3))   # how much of our mesh's own local shape the relaxing keeps
                    # (1 all: the chibi's lip shelf survives; 0 plain smoothing: the reference's shape alone)

def samples(P, T, n=7):
    """Points spread over every triangle (a barycentric grid), for nearest-point lookups."""
    w = np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)], float) / n
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    return (w[:, 0, None, None] * a + w[:, 1, None, None] * b + w[:, 2, None, None] * c).reshape(-1, 3)

def nearest(Y, S):
    d = (Y ** 2).sum(1)[:, None] + (S ** 2).sum(1)[None] - 2 * Y @ S.T
    return S[np.argmin(d, 1)]

def fit_head(s, X):
    r = np.load(os.path.join(DATA, HEAD_REF)); R = r['P']
    ears = np.linalg.norm(s.hd['key_No_Human_Ears'], axis=1) > 0.15
    skull = X[~ears]; chin = skull[:, 2].min(); top = skull[:, 2].max(); eye = chin + EYES * (top - chin); h = top - chin
    k = (top - eye) / (float(r['top']) - float(r['eye']))
    near = np.abs(skull[:, 2] - eye) < 0.08 * h; front = skull[near & (np.abs(skull[:, 0]) < 0.3), 1].min()
    rn = np.abs(R[:, 2] - float(r['eye'])) < 0.01 * (float(r['top']) - float(r['chin']))
    rfront = R[rn & (np.abs(R[:, 0]) < 0.3 * float(r['half_w'])), 1].min()
    Q = np.stack([R[:, 0] * k, front + (R[:, 1] - rfront) * k, eye + (R[:, 2] - float(r['eye'])) * k], 1)
    S = samples(Q, r['T'])
    # How much each vertex is fitted: all of it, except the lower back of the head, which stays round the neck's top
    # (the body's neck closes inside the head there).
    cy = (skull[:, 1].min() + skull[:, 1].max()) / 2
    behind = smooth(X[:, 1], cy - 0.25 * h, cy + 0.05 * h)
    w = 1 - behind * (1 - smooth(X[:, 2], eye - 0.05 * h, eye + 0.25 * h))
    w = np.where(ears, 0.0, w)
    nb = [set() for _ in X]
    for t in s.hd['T']:
        for i in t:
            nb[i].update(t)
    nb = [np.array(sorted(n - {i})) for i, n in enumerate(nb)]
    def lap(V): return np.array([V[n].mean(0) for n in nb]) - V
    L0 = lap(X); Y = X.copy()
    for _ in range(FIT_STEPS):
        Y = Y + w[:, None] * (nearest(Y, S) - Y)
        Y = Y + FIT_RELAX * w[:, None] * (lap(Y) - FIT_DETAIL * L0)
    Y = Y + w[:, None] * (nearest(Y, S) - Y) * 0.5   # most of the way back onto the surface after the last relax
    # the ears carried by their nearest fitted neighbours' moves
    M = Y - X; fitted = ~ears
    for i in np.where(ears)[0]:
        dd = np.linalg.norm(X[fitted] - X[i], axis=1); n = np.argsort(dd)[:6]; ww = 1 / (dd[n] + 1e-3)
        Y[i] = X[i] + (M[fitted][n] * ww[:, None]).sum(0) / ww.sum()
    print('HEAD fit to %s: scale %.2f, chin %.2f -> %.2f (head height %.2f -> %.2f), off the surface at most %.3f' %
          (HEAD_REF, k, chin, Y[~ears, 2].min(), h, Y[~ears, 2].max() - Y[~ears, 2].min(),
           np.linalg.norm(nearest(Y[w > 0.99], S) - Y[w > 0.99], axis=1).max()))
    return X + HEAD_FIT * (Y - X)

NECK_TOP = (20.6, 21.7, float(os.environ.get('STYLIZED_NECK_TOP', 0.70)))   # from this old height to this, the neck's girth down to this

def zmap(s, H):
    """Old height to new along the trunk: piecewise through the spine's joints, the pelvis rigid below the root."""
    names = ['spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'spine.005', 'spine.006']
    oz = [s.head[n][2] for n in names]; nz = [H[n][2] for n in names]
    def f(z):
        z = np.asarray(z, float)
        return np.where(z < oz[0], z + nz[0] - oz[0], np.where(z > oz[-1], z + nz[-1] - oz[-1], np.interp(z, oz, nz)))
    return f

def joints(s):
    o, t = s.head, s.tail; H, T = {}, {}
    def along(a, b, k, frm=None): return (H[a] if frm is None else frm) + k * (o[b] - o[a])
    # The legs from the ankle up (the ankle stays at its height), then the pelvis on top of the hips.
    for sd, x in (('L', 1), ('R', -1)):
        n = lambda b: b + '.' + sd
        H[n('foot')] = o[n('foot')].copy()
        H[n('shin')] = H[n('foot')] - LEGS['shin'] * (o[n('foot')] - o[n('shin')])
        H[n('thigh')] = H[n('shin')] - LEGS['thigh'] * (o[n('shin')] - o[n('thigh')])
        H[n('toe')] = along(n('foot'), n('toe'), LEGS['foot'])
    lift = H['thigh.L'][2] - o['thigh.L'][2]
    H['spine'] = o['spine'] + [0, 0, lift]
    chain = ['spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'spine.005', 'spine.006']
    for (a, b), k in zip(zip(chain, chain[1:]), SPINE): H[b] = along(a, b, k)
    z = zmap(s, H)
    for sd, x in (('L', 1), ('R', -1)):
        n = lambda b: b + '.' + sd
        H[n('pelvis')] = H['spine'].copy()
        H[n('shoulder')] = o[n('shoulder')] + [0, 0, float(z(o[n('shoulder')][2]) - o[n('shoulder')][2])]
        H[n('upper_arm')] = along(n('shoulder'), n('upper_arm'), ARMS['clavicle'])
        H[n('forearm')] = along(n('upper_arm'), n('forearm'), ARMS['upper_arm'])
        H[n('hand')] = along(n('forearm'), n('hand'), ARMS['forearm'])
        H['hand.%s.001' % sd] = along(n('hand'), 'hand.%s.001' % sd, ARMS['hand'])
        H['hand.%s.002' % sd] = along('hand.%s.001' % sd, 'hand.%s.002' % sd, ARMS['fingers'])
        for a in ('elbow', 'knee'):
            j, e = ('forearm', 'hand') if a == 'elbow' else ('shin', 'foot')
            for h in ('_half', '_crease'): H[n(a + h)] = H[n(j)].copy()
            H[n(a + '_ref')] = H[n(e)].copy()
    for b in list(H):   # tails: the next joint's, by place; else the old one scaled as the bone's own length
        v = t[b] - o[b]
        kid = [c for c in s.bones if c in H and c != b and not c.startswith(('elbow', 'knee')) and np.linalg.norm(o[c] - t[b]) < 0.2]
        if kid and not b.startswith(('elbow', 'knee')): T[b] = H[kid[0]] + (t[b] - o[kid[0]])
        else:
            k = 1.0 if b == 'spine.006' else LEGS['toe'] if b.startswith('toe') else ARMS['fingers'] if b.startswith('hand') else 1.15
            T[b] = H[b] + v * k
    return H, T

def trunk(s, V, H):
    """Each trunk row to its new height, its width and depth scaled about the chibi's."""
    c = np.array(CHIBI); oz = c[:, 0]; z = V[:, 2]
    w = c[:, 1] * ROW_W; nf = c[:, 2] * ROW_FRONT; nb = c[:, 3] * ROW_BACK
    wide = lerp(z, oz, w) / lerp(z, oz, c[:, 1])
    of, ob = lerp(z, oz, c[:, 2]), lerp(z, oz, c[:, 3])
    y = lerp(z, oz, nf) + (V[:, 1] - of) / (ob - of) * (lerp(z, oz, nb) - lerp(z, oz, nf))
    return np.stack([V[:, 0] * wide, y, zmap(s, H)(z)], 1)

def hand_place(s, H, p):
    h = s.head['hand.L']; u = s.tail['hand.L'] - h; u /= np.linalg.norm(u); f = p - h; al = f @ u
    return H['hand.L'] + np.outer(al * ARMS['hand'], u) + (f - np.outer(al, u)) * ARMS['hand_across']

def foot(s, H, V, sd='L'):
    """Every vertex of the left foot below the ankle ring's top, placed on a foot shape by its angle round the old
    stump and its level between the old rings (so the new vertices land between them)."""
    x = 1 if sd == 'L' else -1
    z0 = V[:, 2].min()   # the floor (the dump is in world places: the body object sits a little up)
    m = (V[:, 2] - z0 < 2.25) & (V[:, 0] * x > 0.3)
    idx = np.where(m)[0]; P = V[idx]
    cuts = json.load(open(os.path.join(DATA, 'foot_cuts.json')))   # cut_feet.py: the new vertices, by cut
    n0 = min(min(c['ring'] + c['ball']) for c in cuts.values())    # the vertices before them are the chibi's own
    orig = m & (np.arange(len(V)) < n0)
    C0 = V[orig][:, :2].mean(0)
    d = P[:, :2] - C0; th = np.arctan2(d[:, 0] * x, -d[:, 1])   # 0 forward, +pi/2 outward
    # each ring's height by angle: the chibi's own by height bands on its foot, the new one by cut_feet.py's list
    def band(lo, hi): return np.where(orig & (V[:, 2] > lo) & (V[:, 2] < hi))[0]
    def ring(ids):
        r = V[ids]; dd = r[:, :2] - C0
        a = np.arctan2(dd[:, 0] * x, -dd[:, 1]); o = np.argsort(a); a, r = a[o], r[o]
        a = np.concatenate([a - 2 * np.pi, a, a + 2 * np.pi]); r = np.concatenate([r, r, r])
        return lambda t: (np.interp(t, a, r[:, 2]), np.interp(t, a, np.linalg.norm(r[:, :2] - C0, axis=1)))
    rings = [ring(band(z0 - 0.1, z0 + 0.05)), ring(band(z0 + 0.4, z0 + 0.66)), ring(np.array(cuts[sd]['ring'])), ring(band(z0 + 1.3, z0 + 2.25))]
    zs = np.stack([r(th)[0] for r in rings], 1)
    lev = np.array([np.interp(P[i, 2], zs[i], [0, 1, 2, 3]) for i in range(len(P))])
    sole = P[:, 2] < z0 + 0.05
    rad = np.where(sole, np.linalg.norm(d, axis=1) / rings[0](th)[1], 1.0)
    F = np.array(FOOT); g = [np.interp(lev, [0, 1, 2, 3], F[:, k]) for k in range(7)]
    front, back, wo, wi, zf, zside, zb = g
    A = H['foot.' + sd]; u = H['toe.' + sd][:2] - A[:2]; u /= np.linalg.norm(u); n = np.array([u[1], -u[0]]) * -x  # n outward
    if (n @ np.array([x, 0])) < 0: n = -n
    c, sn = np.cos(th), np.sin(th)
    # The front half a rounded box (a superellipse, TOE_SQUARE) widest at the ball, the back half the heel's round,
    # narrower (HEEL_W).
    p = 2 / TOE_SQUARE; ac, asn = np.abs(c) ** p, np.abs(sn) ** p
    a = np.where(c > 0, front * ac, back * c)
    ball = BALL_W[0] + BALL_W[1] * np.sin(np.pi * np.clip(a / front * 0.85, 0, 1))
    w = np.where(sn > 0, wo, wi) * np.sign(sn) * np.where(c > 0, asn * ball, np.abs(sn) * HEEL_W)
    out = A[:2] + np.outer(a, u) + np.outer(w, n)
    mid = A[:2] + np.outer((front - back) / 2 * 0.5, u)
    out = np.where(sole[:, None], mid + rad[:, None] * (out - mid), out)
    zz = zside + (zf - zside) * np.maximum(c, 0) + (zb - zside) * np.maximum(-c, 0)
    arch = ARCH * np.clip(-sn, 0, 1) * np.clip(1 - np.abs(c - 0.15) / 0.75, 0, 1) * np.clip(1 - lev, 0, 1) * np.where(sole, rad, 1.0)
    zz = zz + arch + z0
    return idx, np.column_stack([out, zz])

def build():
    s = R.Source(); H, T = joints(s); o = s.head; V = s.V
    left = V[:, 0] >= -1e-5
    P = trunk(s, V, H)
    legs = limb(V, o, H, 'thigh.L', 'shin.L', 'foot.L', LEG_PLACES, LEG_GIRTH)
    idx, fp = foot(s, H, V)
    full = np.zeros(len(V)); full[idx] = 1 - smooth(V[idx, 2] - V[:, 2].min(), 1.9, 2.25)
    legs[idx] = legs[idx] * (1 - full[idx, None]) + fp * full[idx, None]
    arms = limb(V, o, H, 'upper_arm.L', 'forearm.L', 'hand.L', None, ARM_GIRTH)
    hands = hand_place(s, H, V); u = s.tail['hand.L'] - o['hand.L']; u /= np.linalg.norm(u)
    hw = (smooth((V - o['hand.L']) @ u, -0.10, 0.25) * (V[:, 0] > 7.0))[:, None]
    arms = arms * (1 - hw) + hands * hw
    leg = share(s, *LEG, part=LEG_PART); arm = share(s, *ARM, part=ARM_PART)
    lw, aw = smooth(leg, 0.45, 0.97)[:, None], smooth(arm, 0.05, 0.40)[:, None]
    lw[idx] = 1; aw[idx] = 0
    P = P * (1 - lw - aw) + legs * lw + arms * aw
    P = R.keep_cap(s, P)
    P[:, 0] = np.where(left & (np.abs(V[:, 0]) > 1e-4), np.maximum(P[:, 0], 0.03), P[:, 0])
    mid = np.abs(V[:, 0]) < 1e-4; P[mid, 0] = 0
    pair = np.array([np.argmin(np.linalg.norm(V * [-1, 1, 1] - v, axis=1)) for v in V])
    P = np.where((V[:, 0] < -1e-4)[:, None], P[pair] * [-1, 1, 1], P)
    H, T = R.helpers(s, H, T, P)
    T['spine.006'] = H['spine.006'] + (s.tail['spine.006'] - o['spine.006'])
    P = V + STRENGTH * (P - V)
    # The neck's closed top, which the chibi's big head hides, drawn in toward the neck's axis so it stays inside the
    # smaller head (Maru, 2026-12-08: it showed at the nape from behind).
    top = V[:, 2] > NECK_TOP[0]; ax = P[top][:, :2].mean(0)
    k = 1 - (1 - NECK_TOP[2]) * smooth(V[:, 2], NECK_TOP[0], NECK_TOP[1])
    P[:, :2] = np.where(top[:, None], ax + (P[:, :2] - ax) * k[:, None], P[:, :2])
    for n in s.bones: H[n] = o[n] + STRENGTH * (H[n] - o[n]); T[n] = s.tail[n] + STRENGTH * (T[n] - s.tail[n])
    HV = s.hd['V'] + H['spine.006'] - o['spine.006']
    X = HV + HEAD_SHRINK * s.hd['key_ShrinkHead']
    if HEAD == 'reshape': HV = HV + reshape_head(X) - X
    elif HEAD == 'fit': HV = HV + fit_head(s, X) - X
    elif HEAD == 'maru': HV = HV + edit_head(s, X) - X
    return s, H, T, P, HV, pair

if __name__ == '__main__':
    s, H, T, P, HV, pair = build()
    np.savez(os.path.join(DATA, 'stylized.npz'), P=P, HV=HV, D=P - s.V, HD=HV - s.hd['V'], pair=pair, bones=np.array(s.bones),
             heads=np.array([H[n] for n in s.bones]), tails=np.array([T[n] for n in s.bones]), scale=1.0)
    # build_blend.py's inputs: the keys (no body type corrections yet), and the half bones' places
    np.savez(os.path.join(DATA, 'stylized_keys.npz'), body__Humanoid=P - s.V, head__Humanoid=HV - s.hd['V'])
    np.savez(os.path.join(DATA, 'stylized_extra_joints.npz'), **{('%s__%s' % (n, sd)): H['%s.%s' % (j, sd)]
             for n, j in (('hip_half', 'thigh'), ('arm_half', 'upper_arm')) for sd in 'LR'})
    floor = P[:, 2].min()
    for sh in (0, 0.5, 0.8, 0.9, 1.0, 1.05, 1.1):
        hv = HV + sh * s.hd['key_ShrinkHead']; tall = max(hv[:, 2].max(), P[:, 2].max()) - floor
        print('ShrinkHead %.2f: %.2f heads (height %.2f, chibi %.2f)' % (sh, tall / np.ptp(hv[:, 2]), tall, np.ptp(np.vstack([s.V, s.hd['V']])[:, 2])))
    print('crotch', round(float(P[np.abs(P[:, 0]) < 1e-4][:, 2].min()), 2), 'legs share of height at 0.8:',
          round(float(H['thigh.L'][2] / (HV + 0.8 * s.hd['key_ShrinkHead'])[:, 2].max()), 3))
