"""The realistic adult body for the v2 body, worked out as a shape key and the joints that go with it.

The head keeps the chibi's shape and size: it is only moved to the top of the new neck, and the ShrinkHead key sets its
size (Maru, 2026-12-01). The figure is then not the chibi's height at most amounts, and the game
grows or shrinks the whole figure to the chibi's height (its kept-height rule). With the whole ShrinkHead key that is HEADS heads.
Two layers: a frame (every joint at an adult's proportions of the same standing height, each bone keeping its own
direction, so the clips' turns still mean the same) and contours (the rings of the trunk, legs, arms and feet given an
adult's widths and depths, and slid along the limb to where a muscle or a joint is). No vertex is added, and the
left side is worked out and mirrored. Blender units and axes: z up, facing -y, the figure's left at +x; the tables
below are for a body about 29.7 high with a head of 4.1, and all of it is then scaled (scale_for) to what HEADS asks for.

  python build_key.py     reads realistic_6heads_data/base.npz and head.npz (dump.py, dump_head.py), writes realistic.npz"""
import numpy as np, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# The data folder (Models/unused/<name>): REALISTIC_DATA picks another, e.g. realistic_2026-12-04_data for the body as it is now.
DATA = os.path.join(ROOT, 'Models/unused', os.environ.get('REALISTIC_DATA', 'realistic_6heads_data'))
HEADS = 6.0         # how many heads tall with the whole ShrinkHead key
NECK = 1.08         # the neck's girth, of its table's: a 6 head figure's larger head wants a little more under it
RISE = 0.60         # how much higher the head's joint is than the neck's own table puts it: the chibi's head hangs lower
                    # on its joint, and would hide the neck

def lerp(x, xs, ys): return np.interp(x, xs, ys)
def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

class Source:
    def __init__(self):
        d = np.load(os.path.join(DATA, 'base.npz')); self.d = d
        self.V, self.T, self.E = d['V'], d['T'], d['E']; self.bones = [str(n) for n in d['bones']]
        self.bi = {n: i for i, n in enumerate(self.bones)}; self.parent = d['parent']; self.M = d['M']
        self.W = d['W'] / d['W'].sum(1, keepdims=True)
        self.head = {n: self.M[i][:3, 3] for i, n in enumerate(self.bones)}
        self.tail = {n: d['tail'][i] for i, n in enumerate(self.bones)}
        self.keys = {k[4:]: d[k] for k in d.files if k.startswith('key_')}
        h = np.load(os.path.join(DATA, 'head.npz')); self.hd = h
        # PLACES and NUDGES are numbered on the Dec 1 body (old_base.npz). On a body renumbered since, each goes to the
        # vertex now where it was then; one with nothing left there (the remade crotch) is dropped.
        self.renumber = None
        if os.path.exists(os.path.join(DATA, 'old_base.npz')):
            ov = np.load(os.path.join(DATA, 'old_base.npz'))['V']; self.renumber = {}
            for i in list(PLACES) + list(NUDGES):
                d = np.linalg.norm(self.V - ov[i], axis=1); j = int(np.argmin(d))
                if d[j] < 1e-3: self.renumber[i] = j

def joints(s, clavicle=3.25):
    """Each bone's new head and tail: lengths changed, directions kept."""
    o, t = s.head, s.tail; H, T = {}, {}
    def on(a, b, k): return k * (o[b] - o[a])
    H['spine'] = np.array([0, 0.64, 14.94])
    for a, b, k in (('spine', 'spine.001', 1.05), ('spine.001', 'spine.002', 1.15), ('spine.002', 'spine.003', 1.35),
                    ('spine.003', 'spine.004', 1.40), ('spine.004', 'spine.005', 1.30), ('spine.005', 'spine.006', 0.85)):
        H[b] = H[a] + on(a, b, k)
    H['spine.006'][1] = H['spine.005'][1] + 0.85 * (o['spine.006'] - o['spine.005'])[1]
    H['spine.006'][2] += RISE
    for sd, x in (('L', 1), ('R', -1)):
        m = np.array([x, 1, 1]); n = lambda b: b + '.' + sd
        H[n('pelvis')] = H['spine'].copy()
        H[n('thigh')] = np.array([1.50, 0.14, 15.36]) * m
        for a, b, L in (('thigh', 'shin', 7.20), ('shin', 'foot', 7.20), ('foot', 'toe', 2.75)):
            v = o[n(b)] - o[n(a)]; H[n(b)] = H[n(a)] + v / np.linalg.norm(v) * L
        H[n('shoulder')] = np.array([0.25, -0.80, 24.15]) * m
        for a, b, L in (('shoulder', 'upper_arm', clavicle), ('upper_arm', 'forearm', 5.35), ('forearm', 'hand', 4.40)):
            v = o[n(b)] - o[n(a)]; H[n(b)] = H[n(a)] + v / np.linalg.norm(v) * L
        for a, b in (('hand.%s', 'hand.%s.001'), ('hand.%s.001', 'hand.%s.002')):
            H[b % sd] = H[a % sd] + 1.35 * (o[b % sd] - o[a % sd])
        for a in ('elbow', 'knee'):
            j, e = ('forearm', 'hand') if a == 'elbow' else ('shin', 'foot')
            for h in ('_half', '_crease'): H[n(a + h)] = H[n(j)].copy()
            # (the reference point: where the limb's end sits with the joint straight)
            H[n(a + '_ref')] = H[n(e)].copy()
    for b in list(H):   # tails: the next joint's, or the old length scaled as the bone it is in (the rig's helpers: helpers())
        v = t[b] - o[b]
        # (the next joint by place, not by parent: the arm now hangs from the shoulder blade, between it and the shoulder)
        kid = [c for c in s.bones if c in H and c != b and not c.startswith(('elbow', 'knee')) and np.linalg.norm(o[c] - t[b]) < 0.2]
        if kid and not b.startswith(('elbow', 'knee')): T[b] = H[kid[0]] + (t[b] - o[kid[0]])
        else:
            k = 1.0 if b == 'spine.006' else 1.35 if b.startswith('hand') else 1.2
            T[b] = H[b] + v * k
    return H, T

# Rings of the trunk, old height to new, and what each is made: half width at the side, depth in front (-y) and behind (+y).
# The rows: crotch, hip joint, buttock, hip crest, waist, lower ribs, chest, pectoral line, armpit, collarbone, neck base.
#          old z   new z   half w  front  back
TRUNK = [(10.80, 13.75, 2.85, -1.75, 1.75),
         (12.60, 15.30, 2.92, -1.80, 1.98),
         (13.05, 16.05, 2.82, -1.80, 1.80),
         (14.50, 17.70, 2.50, -1.70, 1.35),
         (15.60, 19.05, 2.20, -1.68, 1.22),
         (16.60, 20.70, 2.55, -1.88, 1.42),
         (17.40, 21.90, 2.90, -2.08, 1.68),
         (18.20, 22.90, 3.10, -1.92, 1.78),
         (18.95, 23.75, 2.90, -1.15, 1.62),
         (19.50, 24.60, 1.50, -0.70, 1.28),
         (20.10, 25.55, 0.98, -0.78, 0.98),
         (21.90, 26.70, 0.98, -0.90, 0.98)]
# What the chibi's rows measure (read off its rings), so each is scaled about its own.
CHIBI = [(10.80, 3.00, -2.15, 1.28), (12.60, 2.96, -2.30, 1.85), (13.05, 2.82, -2.56, 1.88), (14.50, 2.43, -2.38, 1.42),
         (15.60, 1.87, -2.21, 0.97), (16.60, 1.99, -2.11, 1.07), (17.40, 2.30, -1.95, 1.31), (18.20, 2.45, -1.64, 1.35),
         (18.95, 2.85, -0.80, 1.29), (19.50, 1.60, -0.44, 1.17), (20.10, 0.83, -0.93, 1.17), (21.90, 1.73, -1.99, 1.84)]

# The body types the chibi's own keys don't reach on this body (stack.py): each built as the realistic body is, from its
# own trunk (half width, front, back by row) and girths (places as build's, times the realistic body's).
VARIANTS = {
    'Fat': dict(trunk=[(3.45, -2.05, 2.05), (3.75, -2.60, 2.42), (3.75, -3.05, 2.25), (3.62, -3.55, 1.90), (3.45, -3.50, 1.80), (3.45, -3.10, 1.92),
                       (3.50, -2.80, 2.02), (3.45, -2.30, 1.95), (3.05, -1.35, 1.75), (1.75, -0.85, 1.40), (0.98, -0.78, 0.98), (0.98, -0.90, 0.98)],
                leg=[(0, 1.22), (0.27, 1.22), (0.83, 1.25), (1.0, 1.24), (1.31, 1.26), (1.86, 1.18), (2.2, 1.12)], leg_out=0.12,
                arm=[(0, 1.28), (0.2, 1.34), (0.9, 1.30), (1.1, 1.28), (2.0, 1.12)], hand=1.06, foot=1.08, neck=1.22, clavicle=3.35, nudge=0.5),
    'Hulk': dict(trunk=[(2.98, -1.85, 1.85), (3.05, -1.90, 2.15), (2.98, -1.90, 1.95), (2.78, -1.82, 1.50), (2.72, -1.85, 1.40), (3.15, -2.20, 1.75),
                        (3.60, -2.60, 2.10), (3.80, -2.40, 2.18), (3.50, -1.35, 1.95), (1.95, -0.85, 1.50), (0.98, -0.78, 0.98), (0.98, -0.90, 0.98)],
                 leg=[(0, 1.12), (0.27, 1.18), (0.83, 1.16), (1.0, 1.14), (1.31, 1.26), (1.86, 1.12), (2.2, 1.1)], leg_out=0.04,
                 arm=[(0, 1.35), (0.2, 1.45), (0.9, 1.35), (1.1, 1.38), (2.0, 1.18)], hand=1.10, foot=1.06, neck=1.32, clavicle=4.0, nudge=1.8)}
# The belly of a pregnancy: how far the front goes out by height.
BELLY = [(14.9, 0.0), (16.05, 0.45), (17.7, 1.75), (19.05, 2.0), (20.7, 1.0), (21.9, 0.1), (22.4, 0.0)]

def trunk(V, variant=None):
    z = V[:, 2]; t = np.array(TRUNK)
    if variant: t[:, 2:] = variant['trunk']
    z = V[:, 2]; c = np.array(CHIBI); oz = t[:, 0]
    wide = lerp(z, oz, t[:, 2]) / lerp(z, oz, c[:, 1])
    of, ob = lerp(z, oz, c[:, 2]), lerp(z, oz, c[:, 3]); nf, nb = lerp(z, oz, t[:, 3]), lerp(z, oz, t[:, 4])
    y = nf + (V[:, 1] - of) / (ob - of) * (nb - nf)
    return np.stack([V[:, 0] * wide, y, lerp(z, oz, t[:, 1])], 1)

def limb(V, o, n, a, j, e, places, girth):
    """A limb's vertices carried from the old joints a, j, e to the new ones: places slides them along it (0 at a, 1 at j,
    2 at e, old to new) and girth gives (place, side to side scale, front to back scale, sideways shift, back shift)
    along the new one, about the bones."""
    out = np.zeros_like(V); g = np.array(girth)
    u1, u2 = o[j] - o[a], o[e] - o[j]; L1, L2 = np.linalg.norm(u1), np.linalg.norm(u2)
    t1, t2 = (V - o[a]) @ u1 / L1 ** 2, (V - o[j]) @ u2 / L2 ** 2
    mid = (u1 / L1 + u2 / L2); far = (V - o[j]) @ mid > 0   # which side of the joint's halving plane
    t = np.where(far, 1 + t2, t1)
    foot = np.where(far[:, None], o[j] + t2[:, None] * u2, o[a] + t1[:, None] * u1)
    off = V - foot; s = np.interp(t, *np.array(places).T) if places else t
    s = np.where(t < 0, t, s); s = np.where(t > 2, t, s)
    n1, n2 = n[j] - n[a], n[e] - n[j]
    at = np.where((s > 1)[:, None], n[j] + (s - 1)[:, None] * n2, n[a] + s[:, None] * n1)
    side, deep, sx, sy = [np.interp(s, g[:, 0], g[:, k]) for k in (1, 2, 3, 4)]
    out = at + np.stack([off[:, 0] * side + sx, off[:, 1] * deep + sy, off[:, 2] * (side + deep) / 2], 1)
    return out

def hand_place(s, H, p):
    """Where the hand's own scaling (longer along it, a little slimmer) puts places on the left hand."""
    h = s.head['hand.L']; u = s.tail['hand.L'] - h; u /= np.linalg.norm(u); f = p - h; al = f @ u
    return H['hand.L'] + np.outer(al * 1.35, u) + (f - np.outer(al, u)) * 0.95

def share(s, *starts, part={}):
    """How much of each vertex goes with the left bones named; part: bones (by start) that count only in part."""
    out = np.zeros(len(s.V))
    for i, n in enumerate(s.bones):
        if not (n.endswith('.L') or '.L.' in n): continue
        k = next((v for p, v in part.items() if n.startswith(p)), 1.0 if n.startswith(starts) else 0.0)
        out += k * s.W[:, i]
    return out

# The rig's helpers that skin the limbs (since Dec 2): hip_half is half thigh, the arm's twist, roll and thumb bones are arm,
# and the shoulder ring's pushes hang from the shoulder, so are only partly arm. Counted so, the shares match the Dec 1 body's.
LEG = ('thigh', 'shin', 'knee', 'foot', 'toe'); LEG_PART = {'hip_half': 0.5}
ARM = ('upper_arm', 'forearm', 'elbow', 'hand', 'thumb', 'wrist', 'fore_', 'arm_'); ARM_PART = {'arm_ring': 0.3}

def helpers(s, H, T, P):
    """The rig's other bones (the shoulder's, the arm's twist and ring, the half bones...): a point on a joint goes with
    it; a point the upper arm's length from its head (the shoulder lift's reference points) stays that far, the new
    length; a point in the hand goes as the hand; any other point keeps its place against its nearest moved ancestor,
    scaled along it as it is lengthened and across it as the flesh round it is."""
    o, t = s.head, s.tail; core = list(H)
    old = [(o[c], H[c]) for c in core] + [(t[c], T[c]) for c in core]
    def ancestor(b):
        while b not in core: b = s.bones[s.parent[s.bi[b]]]
        return b
    def across(c):
        i = s.bi[c]; w = s.W[:, i]
        if w.sum() < 2: return None
        u = (t[c] - o[c]) / np.linalg.norm(t[c] - o[c]); nu = (T[c] - H[c]) / np.linalg.norm(T[c] - H[c])
        def spread(V, h, u): d = V - h; d = d - np.outer(d @ u, u); m = np.average(d, 0, w); return w @ ((d - m) ** 2).sum(1)
        return np.sqrt(spread(P, H[c], nu) / spread(s.V, o[c], u))
    def place(p, b):
        for a, n in old:
            if np.linalg.norm(p - a) < 1e-3: return n.copy()
        sd = b[-1] if b[-2:] in ('.L', '.R') else None
        if sd:
            ua = 'upper_arm.' + sd; L0 = np.linalg.norm(o['forearm.' + sd] - o[ua]); r = p - o[ua]
            if abs(np.linalg.norm(r) - L0) < 1e-3: return H[ua] + r * (np.linalg.norm(H['forearm.' + sd] - H[ua]) / L0)
        c = ancestor(b)
        if c.startswith('hand.'):
            m = np.array([-1, 1, 1]) if sd == 'R' else np.ones(3)
            return hand_place(s, H, (p * m)[None])[0] * m
        u = (t[c] - o[c]); L0 = np.linalg.norm(u); u = u / L0; nu = T[c] - H[c]; along = np.linalg.norm(nu) / L0; nu = nu / along / L0
        ac = across(c) or along; d = p - o[c]; a = d @ u
        return H[c] + a * along * nu + (d - a * u) * ac
    def joint_at(p):
        for a, n in old:
            if np.linalg.norm(p - a) < 1e-3: return n
    for b in s.bones:
        if b in H: continue
        # The tail keeps the bone's direction (every rest direction stays, as the clips' turns are against them), at
        # the length to the joint it ends on, if it does, else its own.
        H[b] = place(o[b], b); v = t[b] - o[b]; j = joint_at(t[b])
        T[b] = H[b] + v * (np.linalg.norm(j - H[b]) / np.linalg.norm(v) if j is not None and np.linalg.norm(j - H[b]) > 1e-6 else 1.0)
    return H, T

def build(variant=None):
    v = VARIANTS[variant] if variant else {}
    s = Source(); H, T = joints(s, v.get('clavicle', 3.25)); o = s.head
    def more(table, part):   # a girth table (and its shifts) times the variant's
        g = np.array(table); k = np.array(v.get(part, [(0, 1), (2, 1)])); places = sorted(set(g[:, 0]) | set(k[:, 0]))
        rows = np.stack([np.interp(places, g[:, 0], g[:, c]) for c in range(5)], 1); rows[:, 0] = places
        f = np.interp(places, k[:, 0], k[:, 1]); rows[:, 1] *= f; rows[:, 2] *= f
        if part == 'leg': rows[:, 3] += v.get('leg_out', 0)
        return rows
    left = s.V[:, 0] >= -1e-5; V = s.V
    P = trunk(V, v)
    leg = share(s, *LEG, part=LEG_PART)
    arm = share(s, *ARM, part=ARM_PART)
    # The leg: the mid-thigh ring up a little, the ring in the shin's middle up to the calf's belly, the ankle ring to the
    # ankle's narrowest. Outside is +x, behind +y: the calf's belly is behind the bone, the thigh's front bows forward.
    legs = limb(V, o, H, 'thigh.L', 'shin.L', 'foot.L',
                [(0, 0), (0.25, 0.27), (0.81, 0.83), (1, 1), (1.10, 1.09), (1.50, 1.31), (1.86, 1.86), (2, 2)],
                more([(0.0, 1.02, 0.92, 0.0, 0.0), (0.27, 0.95, 0.90, 0.02, 0.16), (0.83, 0.84, 0.88, 0.08, 0.06), (1.0, 0.76, 0.80, 0.10, 0.10),
                 (1.09, 0.74, 0.80, 0.10, 0.12), (1.31, 0.80, 0.76, 0.06, 0.22), (1.86, 0.48, 0.46, 0.0, 0.06), (2.2, 0.48, 0.5, 0, 0)], 'leg'))
    # The foot: long and narrow, the heel behind the ankle, flat on the floor.
    f = V - o['foot.L']; feet = H['foot.L'] + np.stack([f[:, 0] * 0.70 * (1 - 0.12 * smooth(f[:, 1], 0.2, 1.1)), f[:, 1] * 1.03, f[:, 2] * 0.97], 1)
    low = 1 - smooth(V[:, 2], 0.7, 1.45)
    legs = legs * (1 - low[:, None]) + feet * low[:, None]
    # The arm: an adult's girth at the shoulder, elbow and wrist.
    arms = limb(V, o, H, 'upper_arm.L', 'forearm.L', 'hand.L', None,
                more([(0.0, 1.28, 1.28, 0, 0), (0.2, 1.32, 1.32, 0, 0), (0.9, 1.08, 1.08, 0, 0), (1.0, 1.08, 1.08, 0, 0), (1.1, 1.06, 1.06, 0, 0), (2.0, 0.92, 0.92, 0, 0)], 'arm'))
    hands = hand_place(s, H, V); hands = H['hand.L'] + (hands - H['hand.L']) * v.get('hand', 1.0); u = s.tail['hand.L'] - o['hand.L']; u /= np.linalg.norm(u)
    # By place, not by weights: this rig has no thumb bones, so the thumb's weights there say it is mostly forearm.
    hw = (smooth((V - o['hand.L']) @ u, -0.10, 0.25) * (V[:, 0] > 7.0))[:, None]
    arms = arms * (1 - hw) + hands * hw
    lw, aw = smooth(leg, 0.45, 0.97)[:, None], smooth(arm, 0.05, 0.40)[:, None]
    P = P * (1 - lw - aw) + legs * lw + arms * aw
    P = contour(s, P, H, v)
    P = keep_cap(s, P)
    P[:, 0] = np.where(left & (np.abs(V[:, 0]) > 1e-4), np.maximum(P[:, 0], 0.03), P[:, 0])   # fat thighs meet, not cross
    # mirrored from the left side exactly
    mid = np.abs(V[:, 0]) < 1e-4; P[mid, 0] = 0
    pair = np.array([np.argmin(np.linalg.norm(V * [-1, 1, 1] - v, axis=1)) for v in V])
    P = np.where((V[:, 0] < -1e-4)[:, None], P[pair] * [-1, 1, 1], P)
    H, T = helpers(s, H, T, P)   # (both sides: the rig's helpers aren't all mirror images of each other)
    # All of it to the size that makes HEADS heads, then the head put on its joint as it is.
    k = scale_for(s, H, P); P = P * k; H = {n: h * k for n, h in H.items()}; T = {n: h * k for n, h in T.items()}
    T['spine.006'] = H['spine.006'] + (s.tail['spine.006'] - o['spine.006'])
    HV = s.hd['V'] + H['spine.006'] - o['spine.006']
    return s, H, T, P, HV, pair

def scale_for(s, H, P):
    """The body's scale (about the floor) with which the figure is HEADS heads tall at the whole ShrinkHead key."""
    small = s.hd['V'] + s.hd['key_ShrinkHead']; h = np.ptp(small[:, 2]); under = s.head['spine.006'][2] - small[:, 2].min()
    return ((HEADS - 1) * h + under) / (H['spine.006'][2] - P[:, 2].min())

# Places the rows can't give, by vertex (left side or the middle line). PLACES: where it goes. NUDGES: what is added.
PLACES = {   # the neck: its base sloped up from the notch between the collarbones to the nape, then a column
    17: (0, -0.66, 24.28), 278: (0.62, -0.62, 24.34), 279: (1.22, -0.22, 24.60), 280: (1.45, 0.38, 24.74), 281: (1.12, 0.96, 24.86), 18: (0, 1.22, 24.92),
    19: (0, -0.58, 24.66), 282: (0.50, -0.50, 24.72), 284: (0.86, -0.12, 24.90), 285: (0.98, 0.32, 25.06), 286: (0.72, 0.84, 25.20), 20: (0, 1.06, 25.26),
    21: (0, -0.72, 25.52), 287: (0.50, -0.62, 25.56), 288: (0.80, -0.22, 25.72), 289: (0.84, 0.16, 25.98), 290: (0.64, 0.52, 26.22), 22: (0, 0.68, 26.30),
    291: (0.5, -0.75, 25.82), 23: (0, -0.95, 25.80), 292: (0.66, -0.3, 26.05), 293: (0.7, 0.15, 26.40), 294: (0.5, 0.36, 26.58), 24: (0, 0.48, 26.66),
    # the foot: the ankle ring tilted down over the instep, the arch raised and narrowed between the ball and the heel
    397: (2.86, -0.62, 1.52), 396: (2.36, -0.20, 1.62), 398: (3.38, -0.28, 1.60), 404: (2.36, 0.46, 1.86), 399: (3.62, 0.32, 1.84),
    403: (2.44, 1.02, 2.04), 400: (3.54, 0.92, 2.02), 402: (2.74, 1.50, 2.16), 401: (3.24, 1.46, 2.16),
    405: (2.18, -1.62, 0.66), 406: (2.82, -2.48, 0.42), 407: (3.66, -1.76, 0.54), 408: (3.74, -0.58, 0.82), 414: (2.34, -0.42, 0.98),
    409: (3.60, 0.78, 0.84), 413: (2.42, 0.90, 0.88), 410: (3.42, 1.94, 0.72), 412: (2.70, 2.04, 0.72)}
NUDGES = {   # chest muscles over a dip at the breastbone, shoulder blades beside the spine's groove, the seat
    259: (0.0, -0.06, 0.0), 260: (0.10, -0.12, 0.0), 277: (0.06, -0.10, 0.0), 8: (0, 0.07, 0), 10: (0, 0.09, 0), 275: (0.05, -0.08, 0), 274: (0, -0.02, 0),
    261: (0.08, 0.12, 0), 264: (0.10, 0.14, 0), 9: (0, -0.10, 0), 11: (0, -0.10, 0), 7: (0, -0.10, 0), 5: (0, -0.10, 0),
    265: (0, -0.08, 0.04), 12: (0, 0.10, -0.08), 266: (0.10, -0.06, 0.04),
    30: (0.16, 0.0, 0.14), 31: (0.22, 0.0, 0.18), 32: (0.16, -0.06, 0.14),
    273: (0.0, 0.22, -0.10), 272: (0.0, 0.22, -0.10), 15: (0, -0.30, 0), 363: (0, 0.06, 0.06)}

FOOT_PLACES = [i for i, p in PLACES.items() if p[2] < 3]

# The shoulder cap's top (Maru's rounding, Dec 2; left side, where they are on the chibi). Mostly blade with a fifth arm,
# they land between the trunk's and the arm's shapes, which sank them into a groove: so each keeps the chibi's own
# standing out from its neighbours instead, grown as the neighbours spread.
CAP = [(3.19, 0.39, 18.81), (3.07, 0.91, 18.70), (3.16, 0.66, 18.76), (3.17, 0.08, 18.76)]

def keep_cap(s, P):
    cap = [int(np.argmin(np.linalg.norm(s.V - c, axis=1))) for c in CAP]
    cap = [i for i, c in zip(cap, CAP) if np.linalg.norm(s.V[i] - c) < 0.02]
    if not cap: return P
    nb = {i: set() for i in cap}
    for a, b in s.E:
        if a in nb: nb[a].add(b)
        if b in nb: nb[b].add(a)
    P = P.copy()
    for _ in range(20):   # (they neighbour each other, so settled together)
        Q = P.copy()
        for i in cap:
            n = sorted(nb[i]); m0, m1 = s.V[n].mean(0), P[n].mean(0)
            g = np.sqrt(((P[n] - m1) ** 2).sum() / ((s.V[n] - m0) ** 2).sum())
            Q[i] = m1 + (s.V[i] - m0) * g
        P = Q
    return P

def contour(s, P, H, v={}):
    P = P.copy(); neck, foot = NECK * v.get('neck', 1.0), v.get('foot', 1.0)
    axis = np.array([0, 0.25]); ankle = np.array([H['foot.L'][0], H['foot.L'][1]])
    ren = s.renumber
    for i, p in PLACES.items():
        foot_place = i in FOOT_PLACES
        if ren is not None:
            if i not in ren: continue
            i = ren[i]
        p = np.array(p, float)
        if foot_place: p[:2] = ankle + (p[:2] - ankle) * (foot * (1.08 if p[2] > 1.4 and foot > 1 else 1))
        else: p[:2] = axis + (p[:2] - axis) * (1 + (neck - 1) * float(1 - smooth(p[2], 25.4, 26.5)))
        P[i] = p
    for i, p in NUDGES.items():
        if ren is not None:
            if i not in ren: continue
            i = ren[i]
        P[i] = P[i] + np.array(p) * v.get('nudge', 1.0)
    P[:, 2] += RISE * smooth(P[:, 2], 24.7, 25.8)   # the neck drawn up to the joint (the shoulders are below this)
    return P

def belly(s, P, k):
    """The realistic body's pregnancy: the front of the trunk out, the most at its middle."""
    P = P / k; out = np.interp(P[:, 2], *np.array(BELLY).T); front = smooth(-P[:, 1], -0.2, 1.7)
    trunk_w = 1 - sum(s.W[:, i] for i, n in enumerate(s.bones) if n.startswith(('upper_arm', 'forearm', 'hand', 'elbow', 'shin', 'knee', 'thumb', 'wrist', 'fore_', 'arm_')))
    D = np.zeros_like(P); D[:, 1] = -out * front * trunk_w * (1 - 0.45 * (P[:, 0] / 2.4) ** 2).clip(0, 1)
    D[:, 0] = np.sign(P[:, 0]) * 0.10 * out * front * trunk_w * np.minimum(np.abs(P[:, 0]), 1); return D * k

if __name__ == '__main__':
    s, H, T, P, HV, pair = build()
    k = H['spine'][2] / joints(s)[0]['spine'][2]
    np.savez(os.path.join(DATA, 'realistic.npz'), P=P, HV=HV, D=P - s.V, HD=HV - s.hd['V'], pair=pair, bones=np.array(s.bones),
             heads=np.array([H[n] for n in s.bones]), tails=np.array([T[n] for n in s.bones]), scale=k)
    # The body types' own: what each whole move is from the realistic body (Realistic + key + its correction gives it).
    own = {n: build(n) for n in VARIANTS}
    np.savez(os.path.join(DATA, 'realistic_own.npz'), **{n: b[3] - P for n, b in own.items()}, Pregnant=belly(s, P, k))
    extra = {}   # the undecided half bones, which sit on joints that are here already
    for n, j in (('hip_half', 'thigh'), ('arm_half', 'upper_arm')):
        for sd in 'LR': extra[n + '.' + sd] = H[j + '.' + sd]
    np.savez(os.path.join(DATA, 'realistic_extra_joints.npz'), **{n.replace('.', '__'): v for n, v in extra.items()})
    print('scaled %.4f; the body types\' scale %s' % (k, {n: round(b[1]['spine'][2] / joints(s)[0]['spine'][2], 4) for n, b in own.items()}))
    full = np.ptp(np.vstack([s.V, s.hd['V']])[:, 2])
    for sh in (0, 0.25, 0.5, 0.75, 1, 1.1, 1.2, 1.3):
        hv = HV + sh * s.hd['key_ShrinkHead']; tall = max(hv[:, 2].max(), P[:, 2].max()) - P[:, 2].min()
        print('shrink %.2f: head %.2f of %.2f, %.2f heads, kept height x%.3f' % (sh, np.ptp(hv[:, 2]), tall, tall / np.ptp(hv[:, 2]), full / tall))
