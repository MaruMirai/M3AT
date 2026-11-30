"""Fits a joint's rings (slide c, tilt t along the limb, kept on the original rest surface) and their lower-bone
weights against the ideal bend, over the angles the clips use. Coordinate descent; prints and saves the result."""
import numpy as np, json, sys
from jointlab import *

def ray_hit(O, D, V, T):
    """First hit along each ray (O + u D, u > 0) on triangles; returns points (nan where none)."""
    A = V[T[:, 0]]; e1 = V[T[:, 1]] - A; e2 = V[T[:, 2]] - A
    out = np.full((len(O), 3), np.nan)
    for k in range(len(O)):
        p = np.cross(D[k], e2); det = np.einsum('ij,ij->i', e1, p)
        ok = np.abs(det) > 1e-12; inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        tv = O[k] - A; u = np.einsum('ij,ij->i', tv, p) * inv
        q = np.cross(tv, e1); v = (q @ D[k]) * inv; t = np.einsum('ij,ij->i', e2, q) * inv
        hit = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 1e-6)
        if hit.any(): out[k] = O[k] + t[hit].min() * D[k]
    return out

class Fit:
    def __init__(self, j, rings, free_w, angles, rest_weight=1.0, density=150.0):
        self.j = j; self.rings = [np.array(r) for r in rings]; self.free_w = np.array(free_w)
        self.angles = angles; self.rest_weight = rest_weight
        V = j.V
        self.s0 = (V - j.J) @ j.n_cut; self.h0 = -(V - j.J) @ j.inner
        near = np.linalg.norm(V[j.T].mean(1) - j.J, axis=1) < j.zone + 1.5
        self.Tnear = j.T[near]
        ti, bary = tri_samples(V, self.Tnear, density)
        self.samples = (self.Tnear, ti, bary)
        self.Tsurf = j.T[j.in_limb(V[j.T].mean(1))]

    def place(self, params):
        """New rest positions: ring vertices slid to s0 + c + t*h on the original surface."""
        j = self.j; V = j.V.copy()
        for r, (c, t) in zip(self.rings, params):
            for i in r:
                s_new = self.s0[i] + c + t * self.h0[i]
                axis = j.dl if s_new >= 0 else j.du
                # the limb's centre line through J, then out along the vertex's own radial direction
                base = j.J + s_new * axis
                rad = (j.V[i] - j.J) - ((j.V[i] - j.J) @ j.n_cut) * j.n_cut
                rad -= (rad @ axis) * axis; rad /= np.linalg.norm(rad)
                p = ray_hit(base[None], rad[None], j.V, self.Tsurf)[0]
                if not np.isnan(p[0]): V[i] = p
        return V

    def weights(self, wl_free):
        j = self.j; W = j.W0.copy(); chain = j.chain
        for i, w in zip(self.free_w, wl_free):
            tot = W[i].sum(); c = W[i, chain].sum(); u = tot - c
            if c > 0: W[i, chain] *= w * tot / c
            else: W[i, j.li] = w * tot
            others = [k for k in range(W.shape[1]) if k not in chain]
            if u > 0: W[i, others] *= (1 - w) * tot / u
            else: W[i, j.ui] = (1 - w) * tot
        return W

    def cost(self, params, wl_free, detail=False):
        V = self.place(params); W = self.weights(wl_free)
        out = {}
        tot = 0.0
        for deg, f in self.angles.items():
            m, p90 = self.j.score(V, W, deg, self.samples); out[deg] = (m, p90); tot += f * m
        m0, _ = self.j.score(V, W, 0, self.samples); out[0] = m0
        tot += self.rest_weight * m0
        cols = getattr(self, 'columns', None)
        if cols:   # rings kept in order down each column (else faces between them turn inside out)
            sv = (V - self.j.J) @ self.j.n_cut
            for i in range(len(cols) - 1):
                gap = sv[cols[i + 1]] - sv[cols[i]]
                tot += 5.0 * np.clip(self.min_gap - gap, 0, None).sum()
        return (tot, out) if detail else tot

    def run(self, params, wl_free, bounds_c, bounds_t, iters=12):
        params = [list(p) for p in params]; wl_free = list(wl_free)
        best = self.cost(params, wl_free)
        steps_p = [[0.2, 0.15] for _ in params]; step_w = [0.15] * len(wl_free)
        for it in range(iters):
            improved = 0
            for r in range(len(params)):
                for k in range(2):
                    for sgn in (1, -1):
                        trial = [list(p) for p in params]
                        lo, hi = (bounds_c if k == 0 else bounds_t)[r]
                        trial[r][k] = float(np.clip(trial[r][k] + sgn * steps_p[r][k], lo, hi))
                        c = self.cost(trial, wl_free)
                        if c < best - 1e-6: best, params = c, trial; improved += 1; break
                    else:
                        steps_p[r][k] *= 0.6
            for i in range(len(wl_free)):
                for sgn in (1, -1):
                    trial = list(wl_free); trial[i] = float(np.clip(trial[i] + sgn * step_w[i], 0, 1))
                    c = self.cost(params, trial)
                    if c < best - 1e-6: best, wl_free = c, trial; improved += 1; break
                else:
                    step_w[i] *= 0.6
            print('  iter %d cost %.4f improved %d' % (it, best, improved), flush=True)
            if not improved and max(max(s) for s in steps_p) < 0.01 and max(step_w) < 0.01: break
        return params, wl_free, best
