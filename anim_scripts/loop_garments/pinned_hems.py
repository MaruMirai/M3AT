"""Pinned hems, prototyped in numpy (outside Blender): a garment point on a cut body edge posed as the place between its
edge's two posed ends, not by the two ends' weights blended.

Linear skinning poses a point P with weights w as sum_b w_b M_b P. A hem point at share t along body edge A-B takes
w = (1 - t) w_A + t w_B, and is posed off the posed edge (the body's skin there) by about t (1 - t) x (how much A's and
B's weights differ) x the edge's length, so it sinks in or stands off as the joint bends ("slip", loop_cut.py). Pinned,
it is posed where the skin is: sum_i s_i M_(w_i) X_i, each body vertex i under it (shares s_i, offset place X_i) posed
with its own weights. That is the usual skinning plus a correction the shader can add:

    pinned = sum_b w_b M_b P  +  sum_b R_b c_b,    c_b = sum_i s_i w_ib (X_i - P)

R_b the bone's turn (its translation cancels: the c_b add up to nothing). For a point on one edge, c_b = t (1 - t)
(w_Bb - w_Ab) (B - A): one vector, the edge times t (1 - t), and signed weights (B's minus A's). A point on a body vertex
has no correction. So a hem vertex needs one vec3 and a second, signed set of bone weights; the rest of the garment none.

    python3 pinned_hems.py <body.npz (qa_dump.py)> <folder with <garment>.places.npz (LOOP_PLACES=1 loop_cut.py)> <out.png> [garment ...]

Prints, per garment and pose, how far its hem points are under the posed skin (rig units; the cloth stands 0.1 off it
at rest), skinned as now and pinned, and pinned with the signed weights cut to the 4 largest (as a shader would carry);
draws the arm, leg and ankle bent, as now and pinned (red: what the garment covers at rest showing through)."""
import os, sys
import numpy as np
from qa_lib import *
from qa import drawn_parts

KEEP = 4   # signed weights a shader would carry


def blended(W, K):
    """Each vertex's blended skinning matrix (rows of K weighted), [v, 4, 4]."""
    s = W.sum(1, keepdims=True)
    return np.einsum('vb,bij->vij', W / np.where(s > 0, s, 1), K)


class Placed:
    """A garment from its places file, with the body's weights blended at each point, and its pin correction."""

    def __init__(self, path, body):
        d = np.load(path)
        self.name = os.path.basename(path).split('.')[0]
        self.idx, self.s = d['idx'], d['share']
        self.T = d['tris']
        N = vertex_normals(body.V, body.T)
        off = (float(d['offset']) * d['ease'])[:, None, None]
        self.X = body.V[self.idx] + N[self.idx] * off                     # [p, 3, 3]: each share's offset place
        self.P = np.einsum('pc,pcx->px', self.s, self.X)
        n_ = np.einsum('pc,pcx->px', self.s, N[self.idx])
        self.P += n_ / np.linalg.norm(n_, axis=1)[:, None] * d['extra'][:, None]
        assert np.abs(self.P - d['rest']).max() < 1e-3, 'the body is not the one it was cut on: %.4f' % np.abs(self.P - d['rest']).max()
        self.V = self.P
        Wi = body.W[self.idx]                                               # [p, 3, bones]
        self.W = np.einsum('pc,pcb->pb', self.s, Wi)
        # c_b = sum_i s_i w_ib (X_i - P)
        self.C = np.einsum('pc,pcb,pcx->pbx', self.s, Wi, self.X - self.P[:, None, :])
        self.hem = (self.s > 1e-9).sum(1) > 1
        mag = np.linalg.norm(self.C, axis=2)
        self.bones = (mag > 1e-6).sum(1)
        # the shader's form: the vector and signed weights, kept to the KEEP largest
        Ck = self.C.copy()
        for p in np.nonzero(self.bones > KEEP)[0]:
            Ck[p, np.argsort(-mag[p])[KEEP:]] = 0
        self.Ck = Ck
        self.UV = np.zeros((len(self.T), 3, 2))

    def edges(self):
        return Garment.edges(self)

    def posed(self, K, how):
        now = skin(self.P, self.W, K)
        if how == 'now':
            return now
        C = self.C if how == 'pinned' else self.Ck
        return now + np.einsum('bij,pbj->pi', K[:, :3, :3], C)

    def exact(self, body, K):
        """Each share's place posed with its own vertex's weights, then blended: what pinning should give."""
        M = blended(body.W, K)[self.idx]                                    # [p, 3, 4, 4]
        Xh = np.concatenate([self.X, np.ones(self.X.shape[:2] + (1,))], 2)
        return np.einsum('pc,pcx->px', self.s, np.einsum('pcij,pcj->pci', M, Xh)[..., :3])


def under(body, K, Q):
    """How far each point is under the posed body's skin (positive: under it)."""
    B = skin(body.V, body.W, K)
    k, d, s = nearest(Q, B, body.T)
    foot = np.einsum('pc,pcx->px', s, B[body.T[k]])
    side = ((Q - foot) * face_normals(B, body.T)[k]).sum(1)
    return np.where(side < 0, d, -d)


POSES = ('rest', 'bend:elbows 120', 'bend:arms up', 'bend:sit 90', 'bend:kneel, knees 130', 'bend:crouch',
         'bend:stride', 'walk@', 'run6@', 'hunker@', 'work_tame_kneel@', 'pool_climb@')
SHOTS = (('BasicShirt', 'bend:elbows 120', 'forearm.L', 'upper_arm.L', 3.5),
         ('BasicShirt', 'bend:arms up', 'forearm.L', 'upper_arm.L', 3.5),
         ('Shorts', 'bend:sit 90', 'shin.L', 'thigh.L', 4.0),
         ('Stockings', 'bend:sit 90', 'shin.L', 'thigh.L', 4.0),
         ('Shorts', 'bend:stride', 'shin.L', 'thigh.L', 4.0),
         ('Pants', 'bend:kneel, knees 130', 'foot.L', 'shin.L', 3.0))

if __name__ == '__main__':
    npz, folder, out = sys.argv[1:4]
    body = Body(npz)
    names = sys.argv[4:] or sorted(f.split('.')[0] for f in os.listdir(folder) if f.endswith('.places.npz'))
    gs = {n: Placed(os.path.join(folder, n + '.places.npz'), body) for n in names}
    print('%-11s %-22s %s' % ('garment', 'pose', 'hem points under the skin, most (rig units): now | pinned | pinned, 4 bones'))
    for n, g in gs.items():
        print('%-11s %d hem points of %d; signed weights per hem point: most %d, %d over %d' % (
            n, g.hem.sum(), len(g.P), g.bones.max(), (g.bones > KEEP).sum(), KEEP))
        for pn in POSES:
            i = next(k for k, x in enumerate(body.names) if x.startswith(pn))
            K = body.K[i]
            ex = g.exact(body, K)
            got = g.posed(K, 'pinned')
            assert np.abs(ex - got).max() < 1e-6, np.abs(ex - got).max()
            r = [under(body, K, g.posed(K, h))[g.hem].max() for h in ('now', 'pinned', 'kept')]
            print('            %-22s %6.2f | %6.2f | %6.2f' % (body.names[i][:22], *r))
    rows = []
    for n, pn, at, near, half in SHOTS:
        g = gs[n]
        i = next(k for k, x in enumerate(body.names) if x.startswith(pn))
        K = body.K[i]
        parts = drawn_parts(body, [g])
        (bm, bk, bc, bg), (gm, gk, gc, gg) = parts
        c = skin(np.array([body.heads[body.bi[at]]]), np.eye(len(body.deform))[[body.bi[near]]], K)[0]
        row = []
        for how in ('now', 'pinned'):
            shown = [(skin(body.V, body.W, K), body.T[bk], (225, 190, 165), (bc[bk], bg)),
                     (g.posed(K, how), g.T[gk], (120, 160, 212)),
                     (skin(body.HV, body.HW, K), body.HT, (205, 170, 148))]
            for v in ('front', 'back', 'left'):
                q = look_along(VIEWS[v]) @ c
                row.append(label(draw(shown, VIEWS[v], 300, (q[0] - half, q[0] + half, q[1] - half, q[1] + half),
                                      wire={1}), '%s %s, %s: %s' % (n, pn[5:] if pn.startswith('bend:') else pn, how, v)))
        rows.append(row)
    grid(rows).save(out)
    print('WROTE', out)
