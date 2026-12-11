"""A body key fitted to a reference character (Maru's download, 'Character Export.blend', 2026-12-09): a curvy anime
woman about 4.15 heads tall, long in the trunk, wide in the hips, with a human's arm length, no hands and stub feet,
in a T-pose. Dumped by ref_character.py.

The reference is scaled to the chibi's whole height (so the game's kept-height rule leaves it about as it is) and
stood on the chibi's floor. Then, as the stylized key is built (anim_scripts/stylized/build_key.py, with the realistic
key's tools):
  1. joints: each bone's length changed, its direction kept (the clips' turns mean the same), the lengths read off the
     reference by landmarks (floor, crotch, waist, armpit, neck base, chin; the arm's joint and its stump's end);
  2. a first shape: the trunk's rows to the reference's widths and depths at their new heights, the limbs' girths to
     the reference's along them, the hands the chibi's own (the reference has none), scaled;
  3. the trunk, legs and neck shrinkwrapped onto the reference's surface (onto the nearest point, then relaxed toward
     our mesh's own local shape, as the stylized head fit). The arms are not (the reference's are raised in a T-pose;
     their girths come from step 2), nor the hands, nor the feet (the reference's are stubs: ours are kept, scaled).
  4. the head: ShrinkHead set so the head is the reference's size, then our head fitted to its skull as the stylized
     key's VRoid fit (eye line and crown held, the face art's eyes stay put), and placed so the chin is the reference's.
Blender units and axes: z up, facing -y, the figure's left at +x. Left side worked out, then mirrored.

  python3 build_key.py     reads $CURVY_DATA/base.npz, head.npz, ref_character.npz; writes curvy.npz,
                            curvy_keys.npz and curvy_extra_joints.npz there (build_blend.py's inputs)"""
import numpy as np, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, 'Models/unused', os.environ.get('CURVY_DATA', 'curvy_2026-12-09_data'))
os.environ['REALISTIC_DATA'] = os.path.basename(DATA)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'realistic'))
import build_key as R   # noqa: E402
from build_key import smooth, limb, share, LEG, LEG_PART, ARM, ARM_PART, CHIBI   # noqa: E402

STRENGTH = float(os.environ.get('CURVY_STRENGTH', 1.0))   # how much of the whole fit the key is
HAND = (1.40, 1.12)      # the hands (the reference has none): along, across, times the chibi's; about a human's share of the new arm
FOOT = 1.0               # the feet (the reference's are stubs): ours, times this about the ankle, on top of the ankle's girth
FIT_STEPS = 40           # shrinkwrap rounds
FIT_RELAX = 0.5          # how far each round's relaxing goes
FIT_BACK = float(os.environ.get('CURVY_FIT_BACK', 0.5))   # how much of each round the reference's points pull (shrinkwrap's back)
FIT_DETAIL = float(os.environ.get('CURVY_FIT_DETAIL', 0.3))   # how much of our mesh's own local shape the relaxing keeps
HEAD_FIT = float(os.environ.get('CURVY_HEAD_FIT', 1.0))       # how much of the way onto the reference's skull
# The stylized fit held the back of the head under the ears (its neck closes inside it there); here the neck is fitted to
# the reference's own, which goes up inside its head, so the whole skull is fitted (1: held as there).
HEAD_HOLD = float(os.environ.get('CURVY_HEAD_HOLD', 0.0))
EYES = 0.31              # export_frames.FACE_EYES: the face art's eye line, head heights above the chin

# ---------------------------------------------------------------- the reference, measured
def section(P, T, z):
    """Where the triangles' edges cross the height z."""
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]; out = []
    for p, q in ((a, b), (b, c), (c, a)):
        dz = q[:, 2] - p[:, 2]; ok = np.abs(dz) > 1e-12; t = np.where(ok, (z - p[:, 2]) / np.where(ok, dz, 1), -1)
        m = ok & (t >= 0) & (t <= 1); out.append(p[m] + t[m, None] * (q[m] - p[m]))
    return np.vstack(out)

def plane_section(P, T, o, n):
    """Where the triangles' edges cross the plane through o, normal n."""
    d = (P - o) @ n; a, b, c = T[:, 0], T[:, 1], T[:, 2]; out = []
    for i, j in ((a, b), (b, c), (c, a)):
        di, dj = d[i], d[j]; m = (di * dj <= 0) & (np.abs(di - dj) > 1e-12)
        t = di[m] / (di[m] - dj[m]); out.append(P[i[m]] + t[:, None] * (P[j[m]] - P[i[m]]))
    return np.vstack(out)

class Ref:
    def __init__(self, s):
        r = np.load(os.path.join(DATA, 'ref_character.npz'))
        floor0 = r['PB'][:, 2].min(); top0 = r['PH'][:, 2].max()
        self.floor = s.V[:, 2].min(); top = s.hd['V'][:, 2].max()
        self.k = k = (top - self.floor) / (top0 - floor0)
        def place(P): return (P - [0, 0, floor0]) * k + [0, 0, self.floor]
        PB, PH = place(r['PB']), place(r['PH']); self.TB, self.TH = r['TB'], r['TH']
        self.eyes = place(r['eyes']); self.eye = float(self.eyes[:, 2].mean())
        mid = PB[np.abs(PB[:, 0]) < 1e-3 * k]
        self.crotch = mid[:, 2].min()
        # (hips: front and back at the hip joint's height, to stand the reference over our pelvis)
        hz = self.crotch + 0.12 * k
        sh = section(PB, self.TB, hz); dy = (sh[:, 1].min() + sh[:, 1].max()) / 2
        so = section(s.V, s.T, s.head['thigh.L'][2]); dy -= (so[:, 1].min() + so[:, 1].max()) / 2
        PB[:, 1] -= dy; PH[:, 1] -= dy; self.eyes[:, 1] -= dy
        self.PB, self.PH = PB, PH
        # the torso's half width by height, without the raised arms (the arm band is where the section is far wider)
        zs = np.linspace(self.crotch, PB[:, 2].max(), 120); full = np.array([np.abs(section(PB, self.TB, z)[:, 0]).max() for z in zs])
        armed = full > 2.0 * np.median(full)
        self.arm_cut = 0.28 * k   # (until arm_measures finds the arm's joint)
        self.arm_lo, self.arm_hi = zs[armed].min(), zs[armed].max()
        self.armpit = self.arm_lo
        trunk_w = lambda z: self.torso(z)[0]
        hips = zs[zs < self.armpit]; ws = np.array([trunk_w(z) for z in hips])
        top_hip = hips[np.argmax(ws * (hips < self.crotch + 0.4 * (self.armpit - self.crotch)))]
        band = (hips > top_hip) & (hips < self.armpit - 0.1 * (self.armpit - self.crotch))
        self.waist = hips[band][np.argmin(ws[band])]
        above = zs[zs > self.arm_hi]; wa = np.array([trunk_w(z) for z in above])
        self.neck_r = wa[-5:].mean(); self.neck_base = above[np.argmax(wa < 1.25 * self.neck_r)]
        ph = PH[np.abs(PH[:, 0]) < 0.03 * k]; ph = ph[ph[:, 1] < np.median(PH[:, 1])]
        self.chin = ph[np.argmin(ph[:, 2])]; self.crown = PH[:, 2].max()
        # the arm: its joint at the torso's half width just under the arm band, times the chibi's joint over its own
        self.tip = PB[:, 0].max()
        print('REF scaled x%.3f: crotch %.2f waist %.2f armpit %.2f (arm band to %.2f) neck base %.2f chin %.2f eye %.2f crown %.2f; '
              'arm tip x %.2f; %.2f heads' % (k, self.crotch, self.waist, self.armpit, self.arm_hi, self.neck_base, self.chin[2],
              self.eye, self.crown, self.tip, (self.crown - self.floor) / (self.crown - self.chin[2])))

    def torso(self, z, xmax=None):
        """Half width, front and back of the reference's trunk at height z (the raised arms cut off)."""
        p = section(self.PB, self.TB, z)
        if self.arm_lo <= z <= self.arm_hi + 0.02 * self.k or xmax is not None:
            lim = xmax if xmax is not None else self.arm_cut
            p = p[np.abs(p[:, 0]) < lim]
        return np.abs(p[:, 0]).max(), p[:, 1].min(), p[:, 1].max()

# ---------------------------------------------------------------- joints
def shoulder_top(P, T, z_joint, lim):
    """Where the trunk narrows to the neck: the first height above the arm's joint where its half width (out to lim)
    is under 0.7 of what it is at the joint. The same rule on both bodies."""
    def w(z): q = section(P, T, z); q = q[np.abs(q[:, 0]) < lim]; return np.abs(q[:, 0]).max() if len(q) else 0
    w0 = w(z_joint); zs = np.arange(z_joint, z_joint + 6, 0.02)
    return float(next(z for z in zs if w(z) < 0.7 * w0))

def landmarks(s, ref):
    """Old height to new along the trunk and legs: piecewise through the landmarks."""
    c = np.array(CHIBI)
    old_crotch = s.V[np.abs(s.V[:, 0]) < 1e-4][:, 2].min()
    old_top = shoulder_top(s.V, s.T, s.head['upper_arm.L'][2], s.head['upper_arm.L'][0] * 1.05)
    ref.shoulder_top = shoulder_top(ref.PB, ref.TB, ref.arm_z, ref.joint_x * 1.05)
    # the bust: the chibi's chest row (its own chest has no fullness to find) against the reference's most forward point
    zs = np.linspace(ref.waist, ref.armpit, 60); fr = np.array([ref.torso(z)[1] for z in zs]); ref.bust = float(zs[np.argmin(fr)])
    o = [ref.floor, old_crotch, c[4, 0], c[6, 0], old_top, c[10, 0]]      # floor, crotch, waist, chest, shoulder top, neck base
    n = [ref.floor, ref.crotch, ref.waist, ref.bust, ref.shoulder_top, ref.neck_base]
    print('LANDMARKS old', np.round(o, 2).tolist(), 'new', np.round(n, 2).tolist())
    def f(z):
        z = np.asarray(z, float); g = (n[-1] - n[-2]) / (o[-1] - o[-2])
        return np.where(z > o[-1], n[-1] + (z - o[-1]) * g, np.interp(z, o, n))
    return f

def joints(s, ref, L):
    o, t = s.head, s.tail; H, T = {}, {}
    def along(a, b, k, frm=None): return (H[a] if frm is None else frm) + k * (o[b] - o[a])
    def fz(a, b): return float((L(o[b][2]) - L(o[a][2])) / (o[b][2] - o[a][2]))
    chain = ['spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'spine.005', 'spine.006']
    H['spine'] = o['spine'] + [0, 0, float(L(o['spine'][2]) - o['spine'][2])]
    for a, b in zip(chain, chain[1:5]): H[b] = along(a, b, fz(a, b))
    # the neck's two from the neck base to the head's joint (placed by the head, later): for now as the landmarks put them
    for a, b in zip(chain[4:], chain[5:]): H[b] = along(a, b, fz(a, b))
    # The legs: lengths by the landmarks' heights, then sideways so they stand in the reference's legs.
    sd_shift = leg_shift(s, ref, L)
    for sd, x in (('L', 1), ('R', -1)):
        n = lambda b: b + '.' + sd
        H[n('thigh')] = o[n('thigh')] + [x * sd_shift, 0, float(L(o[n('thigh')][2]) - o[n('thigh')][2])]
        H[n('shin')] = along(n('thigh'), n('shin'), fz(n('thigh'), n('shin')))
        H[n('foot')] = along(n('shin'), n('foot'), fz(n('shin'), n('foot')))
        H[n('toe')] = along(n('foot'), n('toe'), FOOT * ref.ankle_girth)
        H[n('pelvis')] = H['spine'].copy()
        H[n('shoulder')] = o[n('shoulder')] + [0, 0, float(L(o[n('shoulder')][2]) - o[n('shoulder')][2])]
        H[n('upper_arm')] = along(n('shoulder'), n('upper_arm'), ref.clavicle)
        H[n('forearm')] = along(n('upper_arm'), n('forearm'), ref.arm)
        H[n('hand')] = along(n('forearm'), n('hand'), ref.arm)
        H['hand.%s.001' % sd] = along(n('hand'), 'hand.%s.001' % sd, HAND[0])
        H['hand.%s.002' % sd] = along('hand.%s.001' % sd, 'hand.%s.002' % sd, HAND[0])
        for a in ('elbow', 'knee'):
            j, e = ('forearm', 'hand') if a == 'elbow' else ('shin', 'foot')
            for h in ('_half', '_crease'): H[n(a + h)] = H[n(j)].copy()
            H[n(a + '_ref')] = H[n(e)].copy()
    tails(s, H, T)
    return H, T

def tails(s, H, T):
    o, t = s.head, s.tail
    for b in list(H):   # the next joint's, by place; else the old one scaled as the bone's own length
        v = t[b] - o[b]
        kid = [c for c in s.bones if c in H and c != b and not c.startswith(('elbow', 'knee')) and np.linalg.norm(o[c] - t[b]) < 0.2]
        if kid and not b.startswith(('elbow', 'knee')): T[b] = H[kid[0]] + (t[b] - o[kid[0]])
        else:
            k = 1.0 if b == 'spine.006' else FOOT if b.startswith('toe') else HAND[0] if b.startswith('hand') else 1.15
            T[b] = H[b] + v * k

def leg_shift(s, ref, L):
    """How far out each leg goes (x, both joints alike, so its direction is kept) to stand in the middle of the
    reference's leg at the knee and the shin's middle."""
    o = s.head; out = []
    for z0 in (0.35, 0.6):   # of the crotch's height
        z = ref.floor + z0 * (ref.crotch - ref.floor)
        p = section(ref.PB, ref.TB, z); p = p[p[:, 0] > 0]; cx = (p[:, 0].min() + p[:, 0].max()) / 2
        # where our leg's line is at that height (old line, lengths by L: the same x as the line's at the old height)
        zo = np.interp(z, [L(o['foot.L'][2]), L(o['shin.L'][2]), L(o['thigh.L'][2])], [o['foot.L'][2], o['shin.L'][2], o['thigh.L'][2]])
        lx = np.interp(zo, [o['foot.L'][2], o['shin.L'][2], o['thigh.L'][2]], [o['foot.L'][0], o['shin.L'][0], o['thigh.L'][0]])
        out.append(cx - lx)
    return float(np.mean(out))

def arm_measures(s, ref):
    """The clavicle's and the arm's length factors. The joint: the raised arm's line (its sections' middles) where it
    meets the trunk, at the trunk's half width there times the chibi's joint over its trunk's at its joint's height;
    the wrist where the stump's round end begins."""
    o = s.head
    xs = np.linspace(0.45 * ref.tip, 0.85 * ref.tip, 6)
    mids = np.array([arm_centre(ref.PB, ref.TB, x) for x in xs])
    ref.arm_z = float(np.polyval(np.polyfit(xs, mids[:, 2], 1), 0.3 * ref.tip))
    ref.arm_y = float(np.polyval(np.polyfit(xs, mids[:, 1], 1), 0.3 * ref.tip))
    def half_w(P, T, z, lim): q = section(P, T, z); q = q[np.abs(q[:, 0]) < lim]; return np.abs(q[:, 0]).max()
    k_o = o['upper_arm.L'][0] / half_w(s.V, s.T, o['upper_arm.L'][2], o['upper_arm.L'][0] * 1.05)
    w_t = half_w(ref.PB, ref.TB, ref.arm_z, 0.27 * ref.tip)
    joint_x = w_t * k_o
    ref.arm_cut = joint_x * 1.02
    clav = (joint_x - o['shoulder.L'][0]) / (o['upper_arm.L'][0] - o['shoulder.L'][0])
    r_end = arm_radius(ref.PB, ref.TB, np.array([ref.tip - 0.06 * ref.k, 0, 0]), np.array([1.0, 0, 0]))
    wrist_x = ref.tip - 0.6 * r_end
    old = np.linalg.norm(o['hand.L'] - o['upper_arm.L'])
    ux = (o['hand.L'][0] - o['upper_arm.L'][0]) / old   # the old arm's direction kept, so its x share stays
    arm = (wrist_x - joint_x) / ux / old
    ref.joint_x, ref.wrist_x = joint_x, wrist_x
    print('ARM joint x %.2f (trunk %.2f there), z %.2f; stump radius %.2f, wrist x %.2f' % (joint_x, w_t, ref.arm_z, r_end, wrist_x))
    return clav, arm

def arm_centre(P, T, x):
    p = plane_section(P, T, np.array([x, 0, 0]), np.array([1.0, 0, 0])); return p.mean(0)

def arm_radius(P, T, o, u, centred=True, within=1.6):
    """The mean distance of the section across u through o (the part near o) from its own middle."""
    p = plane_section(P, T, o, u)
    if len(p) == 0: return np.nan
    if not centred:   # (a section that may cut other parts: only the part nearest o)
        d = p - o; d = d - np.outer(d @ u, u); r = np.linalg.norm(d, axis=1); p = p[r < within]
    c = p.mean(0); d = p - c; d = d - np.outer(d @ u, u)
    return float(np.linalg.norm(d, axis=1).mean())

# ---------------------------------------------------------------- the first shape
def trunk_rows(s, ref, L):
    """Each CHIBI row's half width, front and back on the reference, at its new height."""
    rows = []
    for oz, w, f, b in CHIBI:
        nz = float(L(oz))
        if oz >= CHIBI[-1][0] - 1e-6:   # the neck's top (inside the head): the neck's own girth
            rows.append((nz, ref.neck_r, -ref.neck_r, ref.neck_r)); continue
        rows.append((nz,) + tuple(ref.torso(nz)))
    return np.array(rows)

def trunk(s, V, ref, L):
    c = np.array(CHIBI); t = trunk_rows(s, ref, L); oz = c[:, 0]; z = V[:, 2]
    wide = np.interp(z, oz, t[:, 1]) / np.interp(z, oz, c[:, 1])
    of, ob = np.interp(z, oz, c[:, 2]), np.interp(z, oz, c[:, 3]); nf, nb = np.interp(z, oz, t[:, 2]), np.interp(z, oz, t[:, 3])
    y = nf + (V[:, 1] - of) / (ob - of) * (nb - nf)
    return np.stack([V[:, 0] * wide, y, L(z)], 1)

def leg_girth(s, ref, H):
    """(place, side, deep, out shift, back shift) along the leg, from the chibi's and the reference's sections at the
    same place along the old and new legs (0 the hip joint, 1 the knee, 2 the ankle)."""
    o = s.head; rows = []
    for t in (0.3, 0.55, 0.8, 1.0, 1.25, 1.5, 1.75, 1.95):
        def at(J):
            a, j, e = J['thigh.L'], J['shin.L'], J['foot.L']
            return a + t * (j - a) if t <= 1 else j + (t - 1) * (e - j)
        def meas(P, Tr, p, lim):
            q = section(P, Tr, p[2]); q = q[(q[:, 0] > 0.05) & (np.abs(q[:, 0] - p[0]) < lim)]
            return q[:, 0].min(), q[:, 0].max(), q[:, 1].min(), q[:, 1].max()
        po, pn = at(o), at(H)
        a = meas(s.V, s.T, po, 4.0); b = meas(ref.PB, ref.TB, pn, 6.0)
        so, dn = (a[1] - a[0]) / 2, (a[3] - a[2]) / 2; sn, dd = (b[1] - b[0]) / 2, (b[3] - b[2]) / 2
        co = np.array([(a[0] + a[1]) / 2 - po[0], (a[2] + a[3]) / 2 - po[1]]); cn = np.array([(b[0] + b[1]) / 2 - pn[0], (b[2] + b[3]) / 2 - pn[1]])
        side, deep = sn / so, dd / dn
        rows.append((t, side, deep, cn[0] - co[0] * side, cn[1] - co[1] * deep))
    rows = [(0.0,) + rows[0][1:]] + rows + [(2.2,) + rows[-1][1:]]
    return rows

def arm_girth(s, ref, H):
    """(place, side, deep, 0, 0) along the arm: the reference's raised arm's sections across x against the chibi's
    across its own arm."""
    o = s.head; rows = []
    for t in (0.15, 0.4, 0.7, 1.0, 1.3, 1.6, 1.9):
        def at(J):
            a, j, e = J['upper_arm.L'], J['forearm.L'], J['hand.L']
            return a + t * (j - a) if t <= 1 else j + (t - 1) * (e - j), (j - a if t <= 1 else e - j)
        po, uo = at(o); uo = uo / np.linalg.norm(uo)
        xn = ref.joint_x + t / 2 * (ref.wrist_x - ref.joint_x)
        rn = arm_radius(ref.PB, ref.TB, np.array([xn, ref.arm_y, ref.arm_z]), np.array([1.0, 0, 0]), centred=False, within=2.2)
        ro = arm_radius(s.V, s.T, po, uo, centred=False)
        rows.append((t, rn / ro, rn / ro, 0, 0))
    rows = [(0.0,) + rows[0][1:]] + rows + [(2.2,) + rows[-1][1:]]
    return rows

def hand_place(s, H, p):
    h = s.head['hand.L']; u = s.tail['hand.L'] - h; u /= np.linalg.norm(u); f = p - h; al = f @ u
    return H['hand.L'] + np.outer(al * HAND[0], u) + (f - np.outer(al, u)) * HAND[1]

# ---------------------------------------------------------------- the shrinkwrap
def samples(P, T, n=7):
    w = np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)], float) / n
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    return (w[:, 0, None, None] * a + w[:, 1, None, None] * b + w[:, 2, None, None] * c).reshape(-1, 3)

def nearest(Y, S, chunk=200):
    out = np.empty_like(Y); s2 = (S ** 2).sum(1)
    for i in range(0, len(Y), chunk):
        y = Y[i:i + chunk]; d = (y ** 2).sum(1)[:, None] + s2[None] - 2 * y @ S.T; out[i:i + chunk] = S[np.argmin(d, 1)]
    return out

def neighbours(n, T):
    nb = [set() for _ in range(n)]
    for t in T:
        for i in t: nb[i].update(t)
    return [np.array(sorted(x - {i})) for i, x in enumerate(nb)]

def nearest_index(Y, S, chunk=2000):
    out = np.empty(len(S), int); y2 = (Y ** 2).sum(1)
    for i in range(0, len(S), chunk):
        q = S[i:i + chunk]; d = (q ** 2).sum(1)[:, None] + y2[None] - 2 * q @ Y.T; out[i:i + chunk] = np.argmin(d, 1)
    return out

def shrinkwrap(X, T, S, w, steps=FIT_STEPS, detail=FIT_DETAIL, back=0.0):
    """Onto the nearest point of S, then relaxed toward our own local shape (detail of it), each round. back: how much
    of each round is the other way round, each of S's points pulling the vertex nearest it (the mean of its pulls),
    which fills what sticks out (breasts, the seat) that nearest points alone slide off. Only vertices fitted at least
    half are pulled so, so S's parts with nothing of ours fitted to them pull nothing."""
    nb = neighbours(len(X), T)
    def lap(V): return np.array([V[n].mean(0) for n in nb]) - V
    L0 = lap(X); Y = X.copy(); fit = np.where(w > 0.5)[0]
    for _ in range(steps):
        f = nearest(Y, S) - Y
        if back > 0:
            j = fit[nearest_index(Y[fit], S)]; g = np.zeros_like(Y); c = np.zeros(len(Y))
            np.add.at(g, j, S - Y[j]); np.add.at(c, j, 1)
            has = c > 0; g[has] /= c[has, None]
            f = np.where(has[:, None], (1 - back) * f + back * g, f)
        Y = Y + w[:, None] * f
        Y = Y + FIT_RELAX * w[:, None] * (lap(Y) - detail * L0)
    return Y + w[:, None] * (nearest(Y, S) - Y) * 0.5

def body_samples(ref):
    """The reference's body surface to fit to, without the raised arms past the shoulder's joint."""
    a, b, c = ref.PB[ref.TB[:, 0]], ref.PB[ref.TB[:, 1]], ref.PB[ref.TB[:, 2]]; m = (a + b + c) / 3
    keep = ~((np.abs(m[:, 0]) > ref.joint_x * 0.95) & (m[:, 2] > ref.armpit - 0.05 * ref.k))
    return samples(ref.PB, ref.TB[keep])

# ---------------------------------------------------------------- the head
def head_shrink_for(s, ref):
    """The ShrinkHead amount that makes our skull (ears aside) the reference's height from the eye line to the crown,
    eye line at EYES (the fit then puts the chin where the reference's proportions do)."""
    ears = np.linalg.norm(s.hd['key_No_Human_Ears'], axis=1) > 0.15
    want = ref.crown - ref.eye
    def above_eye(k):
        X = s.hd['V'] + k * s.hd['key_ShrinkHead']; sk = X[~ears]; h = np.ptp(sk[:, 2]); return (1 - EYES) * h
    ks = np.linspace(0, 1.5, 301); a = np.array([above_eye(k) for k in ks])
    return float(np.interp(want, a[::-1], ks[::-1]))

def fit_head(s, X, ref):
    """As the stylized key's fit_head: the reference scaled evenly to our eye line and crown, our vertices onto it,
    the back of the head under the ears held round the neck's top, the ears carried by their neighbours."""
    ears = np.linalg.norm(s.hd['key_No_Human_Ears'], axis=1) > 0.15
    skull = X[~ears]; chin = skull[:, 2].min(); top = skull[:, 2].max(); eye = chin + EYES * (top - chin); h = top - chin
    k = (top - eye) / (ref.crown - ref.eye)
    near = np.abs(skull[:, 2] - eye) < 0.08 * h; front = skull[near & (np.abs(skull[:, 0]) < 0.3), 1].min()
    R0 = np.vstack([ref.PH, ref.eyes]); rn = np.abs(R0[:, 2] - ref.eye) < 0.03 * (ref.crown - ref.chin[2])
    rfront = R0[rn & (np.abs(R0[:, 0]) < 0.1 * ref.k), 1].min()
    def put(P): return np.stack([P[:, 0] * k, front + (P[:, 1] - rfront) * k, eye + (P[:, 2] - ref.eye) * k], 1)
    S = np.vstack([samples(put(ref.PH), ref.TH), put(ref.eyes)])
    cy = (skull[:, 1].min() + skull[:, 1].max()) / 2
    behind = smooth(X[:, 1], cy - 0.25 * h, cy + 0.05 * h)
    w = 1 - HEAD_HOLD * behind * (1 - smooth(X[:, 2], eye - 0.05 * h, eye + 0.25 * h))
    w = np.where(ears, 0.0, w)
    Y = shrinkwrap(X, s.hd['T'], S, w, detail=0.3, back=FIT_BACK)
    M = Y - X; fitted = ~ears
    for i in np.where(ears)[0]:
        dd = np.linalg.norm(X[fitted] - X[i], axis=1); n = np.argsort(dd)[:6]; ww = 1 / (dd[n] + 1e-3)
        Y[i] = X[i] + (M[fitted][n] * ww[:, None]).sum(0) / ww.sum()
    Y = X + HEAD_FIT * (Y - X)
    # where the reference's chin is against its eyes, in our place
    chin_at = put(ref.chin[None])[0]
    print('HEAD fit: reference x%.3f onto our eye line %.2f and crown %.2f; chin %.2f -> %.2f' % (k, eye, top, chin, Y[~ears, 2].min()))
    return Y, chin_at

# ---------------------------------------------------------------- all of it
def build():
    s = R.Source(); o = s.head; V = s.V
    ref = Ref(s); ref.clavicle, ref.arm = arm_measures(s, ref)
    L = landmarks(s, ref)
    ref.ankle_girth = 1.0
    H, T = joints(s, ref, L)
    lg = leg_girth(s, ref, H); ag = arm_girth(s, ref, H)
    ref.ankle_girth = float(np.interp(1.95, [r[0] for r in lg], [(r[1] + r[2]) / 2 for r in lg]))
    H, T = joints(s, ref, L)
    print('JOINTS clavicle x%.2f, arm x%.2f, leg shift %.2f, ankle girth x%.2f' % (ref.clavicle, ref.arm, leg_shift(s, ref, L), ref.ankle_girth))
    print('LEG girth', np.round(np.array(lg), 2).tolist()); print('ARM girth', np.round(np.array(ag)[:, :2], 2).tolist())
    left = V[:, 0] >= -1e-5
    P = trunk(s, V, ref, L)
    legs = limb(V, o, H, 'thigh.L', 'shin.L', 'foot.L', None, lg)
    # The foot below the ankle: ours, carried by the ankle and scaled by its girth.
    lowf = 1 - smooth(V[:, 2] - V[:, 2].min(), 1.2, 2.0)
    feet = H['foot.L'] + (V - o['foot.L']) * ref.ankle_girth * FOOT
    legs = legs * (1 - lowf[:, None]) + feet * lowf[:, None]
    arms = limb(V, o, H, 'upper_arm.L', 'forearm.L', 'hand.L', None, ag)
    hands = hand_place(s, H, V); u = s.tail['hand.L'] - o['hand.L']; u /= np.linalg.norm(u)
    hw = (smooth((V - o['hand.L']) @ u, -0.10, 0.25) * (V[:, 0] > 7.0))[:, None]
    arms = arms * (1 - hw) + hands * hw
    leg = share(s, *LEG, part=LEG_PART); arm = share(s, *ARM, part=ARM_PART)
    lw, aw = smooth(leg, 0.45, 0.97)[:, None], smooth(arm, 0.05, 0.40)[:, None]
    P = P * (1 - lw - aw) + legs * lw + arms * aw
    P = R.keep_cap(s, P)
    first = P.copy()
    # The shrinkwrap: everything but the arms, the hands and the feet; fading out over the shoulder.
    w = (1 - smooth(arm, 0.02, 0.25)) * (1 - lowf)
    w = w * (1 - smooth(np.abs(P[:, 0]), ref.joint_x * 0.75, ref.joint_x * 1.0) * smooth(P[:, 2], ref.armpit - 0.1 * ref.k, ref.armpit))
    pair = np.array([np.argmin(np.linalg.norm(V * [-1, 1, 1] - v, axis=1)) for v in V])
    w = np.where(V[:, 0] < -1e-4, w[pair], w)   # (the shares are the left bones': the right side as its mirror)
    P = np.where((V[:, 0] < -1e-4)[:, None], P[pair] * [-1, 1, 1], P)
    S = body_samples(ref)
    if os.environ.get('CURVY_DEBUG'):
        ch = np.where((V[:, 2] > 16.5) & (V[:, 2] < 19.5) & (V[:, 1] < -0.8) & (V[:, 0] > 0))[0]
        print('CHEST w', sorted([(round(float(V[i, 0]), 1), round(float(V[i, 2]), 1), round(float(w[i]), 2)) for i in ch]))
    P = shrinkwrap(P, s.T, S, w, back=FIT_BACK)
    print('FIT moved at most %.2f (mean %.2f) from the first shape; off the surface after: at most %.3f where fully fitted' %
          (np.linalg.norm(P - first, axis=1).max(), np.linalg.norm(P - first, axis=1)[w > 0.5].mean(),
           np.linalg.norm(nearest(P[w > 0.99], S) - P[w > 0.99], axis=1).max()))
    far = np.argsort(-np.linalg.norm(P - first, axis=1))[:6]
    print('FIT moved most:', [(int(i), np.round(V[i], 1).tolist(), np.round(first[i], 1).tolist(), np.round(P[i], 1).tolist()) for i in far])
    P[:, 0] = np.where(left & (np.abs(V[:, 0]) > 1e-4), np.maximum(P[:, 0], 0.03), P[:, 0])
    mid = np.abs(V[:, 0]) < 1e-4; P[mid, 0] = 0
    P = np.where((V[:, 0] < -1e-4)[:, None], P[pair] * [-1, 1, 1], P)
    # The head: its size, its shape, then where it sits (the neck's top joint moved with it).
    shrink = head_shrink_for(s, ref)
    X = s.hd['V'] + H['spine.006'] - o['spine.006'] + shrink * s.hd['key_ShrinkHead']; joints_006 = H['spine.006'].copy()
    Y, chin_at = fit_head(s, X, ref)
    move = ref.chin - chin_at; move[0] = 0
    # The neck's two bones lengthened (their directions kept) to lift the head's joint by the height asked; what is
    # left forward or back is the head's own place on its joint (the head mesh moved, not the joint).
    up = (H['spine.006'] - H['spine.004'])[2]; k = (up + move[2]) / up
    for a, b in (('spine.004', 'spine.005'), ('spine.005', 'spine.006')):
        H[b] = H[a] + (H[b] - H[a]) * k if a == 'spine.004' else H[a] + (o[b] - o[a]) * (np.linalg.norm(H['spine.005'] - H['spine.004']) / np.linalg.norm(o['spine.005'] - o['spine.004']))
    move = ref.chin - chin_at - (H['spine.006'] - joints_006); move[0] = 0
    T = {}; tails(s, H, T)
    print('HEAD at ShrinkHead %.3f; joint lifted %.2f, the head moved a further (%.2f, %.2f) on it to sit the chin on the reference\'s; neck turned %.1f degrees from its rest' %
          (shrink, (H['spine.006'] - joints_006)[2], move[1], move[2], np.degrees(np.arccos(np.clip(np.dot((H['spine.006'] - H['spine.004']) / np.linalg.norm(H['spine.006'] - H['spine.004']),
                                                                         (o['spine.006'] - o['spine.004']) / np.linalg.norm(o['spine.006'] - o['spine.004'])), -1, 1)))))
    HV = Y - shrink * s.hd['key_ShrinkHead'] + (H['spine.006'] - joints_006) + move
    H, T = R.helpers(s, H, T, P)
    T['spine.006'] = H['spine.006'] + (s.tail['spine.006'] - o['spine.006'])
    P = V + STRENGTH * (P - V); HV = s.hd['V'] + STRENGTH * (HV - s.hd['V'])
    for n in s.bones: H[n] = o[n] + STRENGTH * (H[n] - o[n]); T[n] = s.tail[n] + STRENGTH * (T[n] - s.tail[n])
    elbow = float(np.interp(1.0, [r[0] for r in ag], [r[1] for r in ag])); knee = float(np.interp(1.0, [r[0] for r in lg], [(r[1] + r[2]) / 2 for r in lg]))
    return s, H, T, P, HV, pair, shrink, elbow, knee

if __name__ == '__main__':
    s, H, T, P, HV, pair, shrink, elbow, knee = build()
    np.savez(os.path.join(DATA, 'curvy.npz'), P=P, HV=HV, D=P - s.V, HD=HV - s.hd['V'], pair=pair, bones=np.array(s.bones),
             heads=np.array([H[n] for n in s.bones]), tails=np.array([T[n] for n in s.bones]), scale=1.0, shrink=shrink, elbow=elbow, knee=knee)
    np.savez(os.path.join(DATA, 'curvy_keys.npz'), body__Curvy=P - s.V, head__Curvy=HV - s.hd['V'])
    np.savez(os.path.join(DATA, 'curvy_extra_joints.npz'), **{('%s__%s' % (n, sd)): H['%s.%s' % (j, sd)]
             for n, j in (('hip_half', 'thigh'), ('arm_half', 'upper_arm')) for sd in 'LR'})
    floor = P[:, 2].min()
    for sh in (0, 0.5, shrink, 1.0):
        hv = HV + sh * s.hd['key_ShrinkHead']; tall = max(hv[:, 2].max(), P[:, 2].max()) - floor
        print('ShrinkHead %.2f: %.2f heads (height %.2f, chibi %.2f)' % (sh, tall / np.ptp(hv[:, 2]), tall, np.ptp(np.vstack([s.V, s.hd['V']])[:, 2])))
    print('crease sizes: elbow %.2f knee %.2f' % (elbow, knee))
