"""A joint-limits pass over clip poses (prototype, numpy; to become a pass the game runs on every clip it loads, before
any reach or grip and before the v2 rig, so modders' clips get it too). Poses are clips.npz's: each clip bone's world turn
from rest, Blender space and units (cache_clips.py / devlog/cache_anim.py). Bone places come from the rig's rest heads,
each bone's head carried by its nearest clip ancestor, as the game and the v2 rig place them.

Per arm, each frame:
  1. the collar: the shoulder's turn against the chest (spine.003) eased past COLLAR_SOFT toward COLLAR_MAX degrees;
  2. the arm re-solved (two bones, rest lengths) so the wrist stays where the clip put it, the shoulder's joint having moved;
  3. the elbow's swivel about the shoulder-to-wrist line chosen to keep the forearm's roll (the hand turned about the
     forearm, against the elbow's bend plane, 0 as at rest) within ROLL_MAX and the wrist's bend within BEND_MAX, as near
     the clip's own elbow as it can (SWIVEL_COST a radian squared);
  4. what bend the swivel can't take out eased toward BEND_MAX by turning the hand (fingers carried with it).
measure() gives the same quantities for any poses, for the before and after numbers."""
import json, numpy as np

COLLAR_SOFT, COLLAR_MAX = 18.0, 30.0       # (the first, total-angle soft cap; replaced by COLLAR_LIMITS)
# The clip's collar turn, hard-capped per way: anim_scripts/collar_cap.py (walk.apply_pose runs it on every clip now).
import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from collar_cap import COLLAR_LIMITS, COLLAR_EASE, collar_cap   # (one copy, shared with walk.apply_pose)
ROLL_CENTRE = -36.0                        # degrees: the forearm's roll in the idle (a hand hanging at rest, thumb forward)
ROLL_MAX = 90.0                            # degrees each way from that (pronation and supination about 80-90 from neutral)
BEND_MAX = 75.0                            # degrees of wrist bend (flexion about 80, extension about 70)
SWIVEL_COST = 2.0                          # weight on moving the elbow off the clip's, per radian squared
SWIVEL_RANGE = 110.0                       # degrees either way searched
MIN_BEND = 25.0                            # elbow bend (degrees) under which the bend plane is too loose to steer by

def load_rest(path):
    d = json.load(open(path)); return {n: dict(head=np.array(b['head']), tail=np.array(b['tail']), parent=b['parent']) for n, b in d.items()}

class Rig:
    def __init__(self, rest, bones):
        self.bones = list(bones); self.bi = {n: i for i, n in enumerate(self.bones)}; self.h = np.array([rest[n]['head'] for n in self.bones])
        self.par = []
        for n in self.bones:
            p = rest[n]['parent']
            while p and p not in self.bi: p = rest[p]['parent']
            self.par.append(self.bi[p] if p else -1)
        self.dir = {n: (rest[n]['tail'] - rest[n]['head']) / np.linalg.norm(rest[n]['tail'] - rest[n]['head']) for n in self.bones}
    def heads(self, R):
        """World heads [frames, bones, 3] for turns R [frames, bones, 3, 3] (the root's head at rest)."""
        P = np.zeros(R.shape[:2] + (3,))
        for b, p in enumerate(self.par):
            P[:, b] = self.h[b] if p < 0 else P[:, p] + np.einsum('fij,j->fi', R[:, p], self.h[b] - self.h[p])
        return P

def unit(v): return v / np.linalg.norm(v, axis=-1, keepdims=True)
def axang(ax, a):
    ax = unit(ax); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K
def swing(u, v):
    """The least turn taking unit u to unit v."""
    c = np.clip(u @ v, -1, 1); ax = np.cross(u, v); s = np.linalg.norm(ax)
    if s < 1e-9: return np.eye(3) if c > 0 else axang(np.cross(u, [1, 0, 0]) if abs(u[0]) < 0.9 else np.cross(u, [0, 1, 0]), np.pi)
    return axang(ax / s, np.arctan2(s, c))
def angle(M): return np.degrees(np.arccos(np.clip((np.trace(M) - 1) / 2, -1, 1)))
def slerp_turn(M, t):
    """M's turn scaled by t (same axis)."""
    a = np.arccos(np.clip((np.trace(M) - 1) / 2, -1, 1))
    if a < 1e-6: return np.eye(3)
    ax = np.array([M[2, 1] - M[1, 2], M[0, 2] - M[2, 0], M[1, 0] - M[0, 1]])
    if np.linalg.norm(ax) < 1e-6: w, V = np.linalg.eigh((M + M.T) / 2); ax = V[:, -1]
    return axang(ax, a * t)
def soft(x, s, m):
    """x unchanged up to s, then eased toward m (never past it)."""
    return x if x <= s else s + (m - s) * np.tanh((x - s) / (m - s))

class Arm:
    """One side's arm measures on a rig: rest directions and the rest bend plane."""
    def __init__(self, rig, s):
        self.s = s; self.rig = rig; b = rig.bi
        self.ch, self.sh, self.ua, self.fa, self.hd = b['spine.003'], b['shoulder.' + s], b['upper_arm.' + s], b['forearm.' + s], b['hand.' + s]
        self.fingers = [b[n] for n in rig.bones if n.startswith(('hand.' + s + '.', 'thumb.' + s))]
        h = rig.h; self.a = np.linalg.norm(h[self.fa] - h[self.ua]); self.b = np.linalg.norm(h[self.hd] - h[self.fa])
        self.du0 = unit(h[self.fa] - h[self.ua]); self.df0 = unit(h[self.hd] - h[self.fa]); self.dh0 = rig.dir['hand.' + s]
        self.n0 = unit(np.cross(self.du0, self.df0))   # the rest bend plane's normal (the rest elbow is a little bent)
    def roll_bend(self, Ru, Rf, Rh):
        """The forearm's roll (degrees, signed so + is the same way on both sides) and the wrist's bend, for one pose; and
        the elbow's bend. The roll: the hand's own copy of the rest bend normal against the elbow's bend normal now, about
        the forearm's line."""
        du = Ru @ self.du0; df = Rf @ self.df0; eb = np.degrees(np.arccos(np.clip(du @ df, -1, 1)))
        nb = np.cross(du, df); nb = nb / np.linalg.norm(nb) if np.linalg.norm(nb) > 1e-6 else Ru @ self.n0
        if eb < MIN_BEND: nb = unit(nb * (eb / MIN_BEND) + (Ru @ self.n0) * (1 - eb / MIN_BEND))   # the upper arm's own way, straight
        nh = Rh @ self.n0
        p = nb - (nb @ df) * df; q = nh - (nh @ df) * df
        roll = np.degrees(np.arctan2(np.cross(p, q) @ df, p @ q)) * (1 if self.s == 'L' else -1)
        bend = np.degrees(np.arccos(np.clip((Rh @ self.dh0) @ df, -1, 1))) - np.degrees(np.arccos(np.clip(self.dh0 @ self.df0, -1, 1)))
        return roll, abs(bend), eb

def measure(rig, R):
    """Per frame and side: collar turn, forearm roll, wrist bend, elbow bend."""
    out = {}
    for s in 'LR':
        A = Arm(rig, s); col, rol, ben, elb = [], [], [], []
        for r in R:
            col.append(angle(r[A.ch].T @ r[A.sh])); ro, be, eb = A.roll_bend(r[A.ua], r[A.fa], r[A.hd]); rol.append(ro); ben.append(be); elb.append(eb)
        out[s] = dict(collar=np.array(col), roll=np.array(rol), bend=np.array(ben), elbow=np.array(elb))
    return out

def wrap(a): return (a + 180) % 360 - 180

CLEAR = 2.7              # the elbow kept this far (units) from the trunk's line (spine to spine.004), or costed
SWIVEL_STEP = 2.5        # degrees between the swivels tried
SWIVEL_EASE = 20.0       # weight on the swivel's change from one frame to the next, per radian squared

def limit(rig, R, clips=None, collar=True, swivel=False, bend=True):   # swivel tried and dropped (see the notes)
    """The pass, on turns R [frames, bones, 3, 3] (clips: each frame's clip number, so the swivel is chosen smoothly along
    each clip, by dynamic programming over SWIVEL_STEP steps); returns new turns and each side's swivel (degrees)."""
    R = R.copy(); N = len(R); clips = np.zeros(N, int) if clips is None else np.asarray(clips)
    grid = np.radians(np.arange(-SWIVEL_RANGE, SWIVEL_RANGE + 1e-6, SWIVEL_STEP)); sw = {}
    for s in 'LR':
        A = Arm(rig, s); P = rig.heads(R); sw[s] = np.zeros(N); C = np.zeros((N, len(grid))); setup = [None] * N
        for f in range(N):
            r = R[f]; Ps = P[f]; W = Ps[A.hd]; E0 = Ps[A.fa]
            # 1. the collar, hard-capped per way; where the clip reached the hand only by turning it further, the hand moves
            #    to the nearest place the arm reaches
            if collar: r[A.sh] = r[A.ch] @ collar_cap(r[A.ch].T @ r[A.sh], rig.dir['shoulder.' + s], s)
            J = Ps[A.sh] + r[A.sh] @ (rig.h[A.ua] - rig.h[A.sh])
            # 2. the arm to the wrist: the elbow on a circle about the shoulder-to-wrist line, 0 = nearest the clip's
            d = W - J; L = np.linalg.norm(d); u = d / L; Lc = min(L, (A.a + A.b) * 0.9999)
            x = (A.a ** 2 - A.b ** 2 + Lc ** 2) / (2 * Lc); rad = np.sqrt(max(A.a ** 2 - x ** 2, 0))
            v0 = E0 - J; v0 = v0 - (v0 @ u) * u
            v0 = unit(v0) if np.linalg.norm(v0) > 1e-6 else unit(np.cross(u, r[A.ua] @ A.n0))
            Ru0, Rf0 = r[A.ua].copy(), r[A.fa].copy()
            def pose(phi, J=J, u=u, x=x, rad=rad, v0=v0, Lc=Lc, Ru0=Ru0, Rf0=Rf0):
                E = J + x * u + rad * (axang(u, phi) @ v0); Wc = J + Lc * u
                return swing(unit(Ru0 @ A.du0), unit(E - J)) @ Ru0, swing(unit(Rf0 @ A.df0), unit(Wc - E)) @ Rf0
            pose.J = J; setup[f] = pose
            # 3. the cost of each swivel: roll and bend past their ranges, and the elbow off the clip's
        sp, top = rig.bi['spine'], rig.bi['spine.004']
        def fcost(f, phi):
            Ru, Rf = setup[f](phi); ro, be, eb = A.roll_bend(Ru, Rf, R[f][A.hd])
            a0, a1 = P[f][sp], P[f][top]; E = setup[f].J + Ru @ (rig.h[A.fa] - rig.h[A.ua])
            t = np.clip((E - a0) @ (a1 - a0) / ((a1 - a0) @ (a1 - a0)), 0, 1); dist = np.linalg.norm(E - (a0 + t * (a1 - a0)))
            def clear(phi0):
                Ru0, _ = setup[f](phi0); E0 = setup[f].J + Ru0 @ (rig.h[A.fa] - rig.h[A.ua])
                t0 = np.clip((E0 - a0) @ (a1 - a0) / ((a1 - a0) @ (a1 - a0)), 0, 1); return np.linalg.norm(E0 - (a0 + t0 * (a1 - a0)))
            inside = max(0, min(CLEAR, clear(0.0)) - dist) / 0.4   # only nearer than the clip's own elbow is costed
            return (inside ** 2 + 
                    (max(0, abs(wrap(ro - ROLL_CENTRE)) - ROLL_MAX) / 30) ** 2 * min(1, max(0, (eb - MIN_BEND) / 20))) \
                + (max(0, be - BEND_MAX) / 30) ** 2 + SWIVEL_COST * phi ** 2
        if swivel:   # only clips with a frame out of range at the clip's own elbow are searched
            need = set(int(clips[f]) for f in range(N) if fcost(f, 0.0) > 1e-9)
            for f in range(N):
                if clips[f] in need: C[f] = [fcost(f, phi) for phi in grid]
                else: C[f] = SWIVEL_COST * grid ** 2
        # the swivels along each clip: least total cost with the change from frame to frame costed
        pick = np.full(N, len(grid) // 2)
        if swivel:
            T = SWIVEL_EASE * (grid[:, None] - grid[None, :]) ** 2
            for c in np.unique(clips):
                fs = np.where(clips == c)[0]; acc = C[fs[0]].copy(); back = []
                for f in fs[1:]:
                    tot = acc[:, None] + T; b = tot.argmin(0); back.append(b); acc = tot[b, np.arange(len(grid))] + C[f]
                k = int(acc.argmin()); ks = [k]
                for b in reversed(back): k = int(b[k]); ks.append(k)
                pick[fs] = ks[::-1]
        for f in range(N):
            r = R[f]; r[A.ua], r[A.fa] = setup[f](grid[pick[f]]); sw[s][f] = np.degrees(grid[pick[f]])
            # 4. what wrist bend is left, eased toward BEND_MAX by turning the hand toward the forearm's line
            if bend:
                df = r[A.fa] @ A.df0; dh = r[A.hd] @ A.dh0; rest_off = np.degrees(np.arccos(np.clip(A.dh0 @ A.df0, -1, 1)))
                be = np.degrees(np.arccos(np.clip(dh @ df, -1, 1))) - rest_off
                if be > BEND_MAX - 15:
                    want = soft(be, BEND_MAX - 15, BEND_MAX); ax = np.cross(dh, df)
                    if np.linalg.norm(ax) > 1e-6:
                        T4 = axang(ax, np.radians(be - want)); r[A.hd] = T4 @ r[A.hd]
                        for k in A.fingers: r[k] = T4 @ r[k]
    return R, sw
