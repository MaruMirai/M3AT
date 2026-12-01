"""Builds the v2 body's weights from layered cuts, each a smooth ramp across a joint whose place, tilt and width are
parameters (fitted by fit.py against the game's poses):
- the trunk: spine -> spine.001 -> ... -> spine.006 by height, each cut tilted front to back;
- each arm laid over it: a membership field (harmonic over the surface: 0 on the trunk's core, 1 at the elbow) carries
  the share leaving the trunk for the shoulder bone, then for the upper arm (two cuts on that field, tilted round the arm);
  past the elbow the forearm, then the wrist cut to the hand, then the fingers (hand.001, .002) and the thumb (thumb,
  thumb.001), each on its own field or along its bone;
- each leg the same: a membership field from the trunk to the knee carries the share for the thigh (the hip cut), then
  the ankle cut to the foot and the toe cut.
The elbows' and knees' hand-tuned rings keep their weights (FROZEN). pelvis.X and the heel groups get nothing (the
clips turn the pelvis bones only in a few sat poses, from motion capture; elsewhere they follow spine). Left side built,
right side its mirror."""
import numpy as np
from nw import *

def smooth(t):
    t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)

class Builder:
    def __init__(self, b):
        self.b = b; V = b.V; self.V = V; n = len(V); D = b.deform; self.D = D
        M = V * [-1, 1, 1]
        self.mi = np.array([np.argmin(((V - m) ** 2).sum(1)) for m in M])
        assert np.abs(V[self.mi] - M).max() < 1e-4
        A = np.zeros((n, n))
        for a, c in b.E: A[a, c] = A[c, a] = 1
        self.Lap = np.diag(A.sum(1)) - A
        H = b.head; Tl = b.tail
        self.axis = {k: (Tl[k] - H[k]) / np.linalg.norm(Tl[k] - H[k]) for k in H}
        # frozen: the elbow's rings A and B, the knee's low-thigh ring, A, B and mid-shin (hand-tuned, kept)
        def along(child, lo, hi, rad):
            J = H[child]; u = self.axis[child]; s = (V - J) @ u; r = np.linalg.norm((V - J) - s[:, None] * u, axis=1)
            return (s > lo) & (s < hi) & (r < rad) & (V[:, 0] > 0.3)
        fl = along('forearm.L', -0.5, 0.5, 1.6) | along('shin.L', -1.45, 3.2, 2.2)
        self.frozen = fl | fl[self.mi]
        self.s_elbow = (V - H['forearm.L']) @ self.axis['forearm.L']
        self.s_knee = (V - H['shin.L']) @ self.axis['shin.L']
        L = V[:, 0] > 1e-4; self.Lside = L
        # membership fields, left side
        z = V[:, 2]; x = V[:, 0]
        ua = (V - H['upper_arm.L']) @ self.axis['upper_arm.L']
        self.m_arm = self.harmonic((np.abs(x) < 1.0) | (z < 14.0) | (z > 20.3) | (x < 0),
                                   (x > 0) & (self.s_elbow > -0.5) & (ua > 1.5))
        self.m_leg = self.harmonic((z > 13.6) | ((x < -0.8) & (z < 13.6)),
                                   (x > 0.3) & (z < 9.0))
        hand = (x > 0) & ((V - H['hand.L']) @ self.axis['hand.L'] > -0.6) & (self.s_elbow > 1.0)
        s_w = (V - H['hand.L']) @ self.axis['hand.L']
        thumbtip = np.zeros(len(V), bool); thumbtip[[346, 347, 349, 350, 348, 351, 352, 353, 354, 355, 356]] = True
        fingtip = hand & ((V - H['hand.L.002']) @ self.axis['hand.L.002'] > -0.05) & ~thumbtip
        wristring = (x > 0) & (s_w < 0.05) & (self.s_elbow > 1.0)
        self.m_th = self.harmonic(wristring | fingtip | (x < 0) | (self.s_elbow < 1.0), thumbtip)
        self.m_f = self.harmonic(wristring | thumbtip | (x < 0) | (self.s_elbow < 1.0), fingtip)
        self.hand = hand

    def harmonic(self, zero, one):
        n = len(self.V); fix = zero | one; val = one.astype(float)
        free = ~fix; s = val.copy()
        Lff = self.Lap[np.ix_(free, free)]; Lfc = self.Lap[np.ix_(free, fix)]
        s[free] = np.linalg.solve(Lff, -Lfc @ val[fix])
        return np.clip(s, 0, 1)

    def theta(self, bone, ref=(0, -1, 0)):
        """Angle of each vertex round a bone's axis, 0 towards ref (by default the front)."""
        u = self.axis[bone]; r = np.asarray(ref, float); r = r - (r @ u) * u; r /= np.linalg.norm(r); q = np.cross(u, r)
        D = self.V - self.b.head[bone]
        return np.arctan2(D @ q, D @ r)

    def ramp(self, s, th, p, bounded=False):
        """p: c0 c1 c2 w0 w1 w2 (the cut's place, tilted by cos and sin of the angle round; log width the same).
        bounded: s is a membership field (0 .. 1), and the ramp must be wholly 0 at 0 and 1 at 1, so it is kept
        inside 0.02 .. 0.98 (else a wide ramp leaks onto the whole body)."""
        p = list(p) + [0] * (6 - len(p))
        c = p[0] + p[1] * np.cos(th) + p[2] * np.sin(th)
        w = np.exp(p[3] + p[4] * np.cos(th) + p[5] * np.sin(th))
        if not bounded:
            return smooth((s - c) / w + 0.5)
        lo = np.clip(c - w / 2, 0.02, 0.96); hi = np.clip(c + w / 2, lo + 0.02, 0.98)
        return smooth((s - lo) / (hi - lo))

    def amp(self, th, p):
        return p[0] + p[1] * np.cos(th) + p[2] * np.sin(th)

    def weights(self, P):
        """P: {cut name: params}. Returns weights over self.D (rows sum to 1)."""
        b = self.b; V = self.V; n = len(V); bi = b.bi; H = b.head
        e = lambda name: np.eye(len(self.D))[bi[name]]
        W = np.zeros((n, len(self.D)))
        # trunk by height, tilted front to back
        th = np.arctan2(V[:, 0], -V[:, 1])
        chain = ['spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'spine.005', 'spine.006']
        f = [self.ramp(V[:, 2] - H[k][2], th, [P[k][0], P[k][1], 0, P[k][2], P[k][3], 0]) for k in chain[1:]]
        acc = np.ones(n)
        for i, k in enumerate(chain):
            nxt = f[i] if i < len(f) else np.zeros(n)
            W += (acc * (1 - nxt))[:, None] * e(k); acc = acc * nxt
        # limbs, left side fields; the right side reads its mirror's
        def side(F): return np.where(self.Lside, F, 0.0)
        def both(F_left_values):
            return np.where(self.V[:, 0] > 1e-4, F_left_values, np.where(self.V[:, 0] < -1e-4, F_left_values[self.mi], F_left_values))
        out = {}
        for s in 'LR':
            m = self.mi if s == 'R' else np.arange(n)
            g = lambda F: F[m]     # the field at this vertex, read from its left-side mirror for R
            Fs = g(self.ramp(self.m_arm, self.theta('upper_arm.L'), P['shoulder'], True))
            Fu = g(self.ramp(self.m_arm, self.theta('upper_arm.L'), P['upper_arm'], True))
            Fw = g(self.ramp((V - H['hand.L']) @ self.axis['hand.L'], self.theta('hand.L'), P['wrist']) * (self.s_elbow > 1.0))
            Ff = g(self.ramp(self.m_f, self.theta('hand.L.001'), P['fingers'], True))
            Ff2 = g(self.ramp((V - H['hand.L.002']) @ self.axis['hand.L.002'], self.theta('hand.L.002'), P['fingers2']))
            Ft = g(self.ramp(self.m_th, self.theta('thumb.L'), P['thumb'], True))
            Ft2 = g(self.ramp((V - H['thumb.L.001']) @ self.axis['thumb.L.001'], self.theta('thumb.L.001'), P['thumb2']))
            Fh = g(self.ramp(self.m_leg, self.theta('thigh.L'), P['hip'], True))
            Fa = g(self.ramp((V - H['foot.L']) @ self.axis['shin.L'], self.theta('shin.L'), P['ankle']) * (self.s_knee > 1.0))
            Ft_ = g(self.ramp((V - H['toe.L']) @ self.axis['toe.L'], self.theta('toe.L', (0, 0, 1)), P['toe']))
            se = g(self.s_elbow); sk = g(self.s_knee)
            Fs = np.where(self.V[:, 0] * (1 if s == 'L' else -1) < -1e-4, 0, Fs)
            Fh = np.where(self.V[:, 0] * (1 if s == 'L' else -1) < -0.9, 0, Fh)
            Ff = np.minimum(Ff, 1 - Ft)
            hand = (1 - Ff - Ft)[:, None] * e('hand.' + s) + (Ff * (1 - Ff2))[:, None] * e('hand.%s.001' % s) + \
                   (Ff * Ff2)[:, None] * e('hand.%s.002' % s) + (Ft * (1 - Ft2))[:, None] * e('thumb.' + s) + \
                   (Ft * Ft2)[:, None] * e('thumb.%s.001' % s)
            arm = np.where((se < 0)[:, None], e('upper_arm.' + s)[None], (1 - Fw)[:, None] * e('forearm.' + s) + Fw[:, None] * hand)
            foot = (1 - Ft_)[:, None] * e('foot.' + s) + Ft_[:, None] * e('toe.' + s)
            leg = np.where((sk < 0)[:, None], e('thigh.' + s)[None], (1 - Fa)[:, None] * e('shin.' + s) + Fa[:, None] * foot)
            out[s] = (Fs, (1 - Fu)[:, None] * e('shoulder.' + s) + Fu[:, None] * arm, Fh, leg, Fu)
        # arms over the trunk (each its own side), then legs over that (sharing the crotch)
        for s in 'LR':
            Fs, armw = out[s][:2]
            W = (1 - Fs)[:, None] * W + Fs[:, None] * armw
        FL, FR = out['L'][2], out['R'][2]; tot = FL + FR; k = np.where(tot > 1, 1 / np.maximum(tot, 1e-9), 1)
        FL, FR = FL * k, FR * k
        W = (1 - FL - FR)[:, None] * W + FL[:, None] * out['L'][3] + FR[:, None] * out['R'][3]
        # half-turn helpers (add_halfbones.py), when the rig has them: a share of the blend round the cut moves onto
        # the bone turned by half the bend, most at the cut's middle (4 F (1 - F)), by an amount that varies round it
        for s, F in (('L', FL), ('R', FR)):
            if 'hip_h' in P and 'hip_half.' + s in bi:
                m = self.mi if s == 'R' else np.arange(n)
                a = np.clip(self.amp(self.theta('thigh.L'), P['hip_h']), 0, 1)[m]
                H = a * 4 * F * (1 - F); W = (1 - H)[:, None] * W + H[:, None] * e('hip_half.' + s)
            if 'arm_h' in P and 'arm_half.' + s in bi:
                m = self.mi if s == 'R' else np.arange(n)
                a = np.clip(self.amp(self.theta('upper_arm.L'), P['arm_h']), 0, 1)[m]
                Fs, Fu = out[s][0], out[s][4]
                H = a * 4 * Fu * (1 - Fu) * Fs; W = (1 - H)[:, None] * W + H[:, None] * e('arm_half.' + s)
        W[self.frozen] = b.norm(b.W0)[self.frozen]
        W[W < 1e-4] = 0
        return W / W.sum(1, keepdims=True)

START = {   # first guesses: trunk cuts (c0, c1 tilt front/back, log w0, w1); limb cuts (c0 c1 c2, log w0 w1 w2)
    'spine.001': [0.0, 0.0, np.log(1.2), 0], 'spine.002': [0.0, 0.0, np.log(1.4), 0], 'spine.003': [0.0, 0.0, np.log(1.4), 0],
    'spine.004': [0.0, 0.0, np.log(0.8), 0], 'spine.005': [0.0, 0.0, np.log(0.6), 0], 'spine.006': [0.0, 0.0, np.log(0.6), 0],
    'shoulder': [0.25, 0, 0, np.log(0.3), 0, 0], 'upper_arm': [0.55, 0, 0, np.log(0.3), 0, 0],
    'wrist': [0.0, 0, 0, np.log(0.6), 0, 0], 'fingers': [0.5, 0, 0, np.log(0.4), 0, 0], 'fingers2': [0.0, 0, 0, np.log(0.3), 0, 0],
    'thumb': [0.35, 0, 0, np.log(0.4), 0, 0], 'thumb2': [0.0, 0, 0, np.log(0.25), 0, 0],
    'hip': [0.45, 0, 0, np.log(0.4), 0, 0], 'hip_h': [0.5, 0, 0], 'arm_h': [0.5, 0, 0], 'ankle': [0.0, 0, 0, np.log(0.7), 0, 0], 'toe': [0.0, 0, 0, np.log(0.4), 0, 0]}
