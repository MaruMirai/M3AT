"""A garment read for painting: its rest mesh in Blender's world space (the rig's units), its UVs, its bone weights,
its open edges (welded by place), and every texel of its image placed on it (rest place, smooth normal, weights).

No Blender needed (glb_edit reads the file); the rig's bones come from dump_rig.py's npz.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import glb_edit as G

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RIG_NPZ = os.path.join(ROOT, 'Models', 'unused', 'tailor', 'rig.npz')


class Rig:
    def __init__(self, path=RIG_NPZ):
        d = np.load(path)
        self.names = [str(n) for n in d['names']]
        self.index = {n: i for i, n in enumerate(self.names)}
        self.heads, self.tails, self.frames = d['heads'], d['tails'], d['frames']
        self.cell = float(d['cell'])
        self.loops = {str(n): d['loop_' + str(n)] for n in d['loop_names']}
        self.body_co, self.body_tris, self.body_w = d['co'], d['tris'], d['weights']

    def head(self, b):
        return self.heads[self.index[b]]

    def tail(self, b):
        return self.tails[self.index[b]]

    def at(self, b, share):
        """A point on a bone's line, share of the way from head to tail."""
        return self.head(b) + (self.tail(b) - self.head(b)) * share


class Garment:
    def __init__(self, path):
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        j, binary = G.read_glb(path)
        self.j = j
        stem = self.name.lower()
        nodes = [nd for nd in j['nodes'] if 'mesh' in nd]
        nd = next((n for n in nodes if n.get('name', '').lower() == stem), None) or nodes[0]
        self.extras = nd.get('extras', {})
        prim = j['meshes'][nd['mesh']]['primitives'][0]
        P = G.Prim(j, binary, nd['mesh'], prim)
        M = G.world_matrix(j, nd['mesh'])
        pos = P.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3]
        self.pos = G.to_blender(pos)
        self.tri = P.tri
        self.uv = P.attrs['TEXCOORD_0'].astype(np.float64)
        # Bone weights by name.
        self.joint_names = []
        if 'skin' in nd:
            skin = j['skins'][nd['skin']]
            self.joint_names = [j['nodes'][k].get('name', '') for k in skin['joints']]
        self.weights = {}
        for js in P.joint_sets:
            ws = 'WEIGHTS' + js[6:]
            J, W = P.attrs[js], P.attrs[ws]
            for v in range(len(J)):
                for k in range(J.shape[1]):
                    if W[v, k] > 0:
                        self.weights.setdefault(self.joint_names[J[v, k]], np.zeros(len(self.pos)))[v] += W[v, k]
        self.normals = self.vertex_normals()
        self.open_loops = self.find_open_loops()

    def welded(self):
        """Each vertex's welded index (vertices at one place, split along UV seams, made one)."""
        key = np.round(self.pos / 1e-4).astype(np.int64)
        _, inv = np.unique(key, axis=0, return_inverse=True)
        return inv.ravel()

    def vertex_normals(self):
        w = self.welded()
        n = np.zeros((w.max() + 1, 3))
        a, b, c = (self.pos[self.tri[:, k]] for k in range(3))
        f = np.cross(b - a, c - a)
        for k in range(3):
            np.add.at(n, w[self.tri[:, k]], f)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        return n[w]

    def find_open_loops(self):
        """The welded mesh's open edges, walked into loops: each a closed (or open) polyline of points."""
        w = self.welded()
        t = w[self.tri]
        edges = {}
        for a, b, c in t:
            for x, y in ((a, b), (b, c), (c, a)):
                k = (min(x, y), max(x, y))
                edges[k] = edges.get(k, 0) + 1
        open_e = [k for k, n in edges.items() if n == 1]
        place = np.zeros((w.max() + 1, 3))
        place[w] = self.pos
        nb = {}
        for a, b in open_e:
            nb.setdefault(a, []).append(b)
            nb.setdefault(b, []).append(a)
        seen = set()
        loops = []
        for start in nb:
            if start in seen:
                continue
            chain = [start]
            seen.add(start)
            cur = start
            while True:
                nxt = [x for x in nb[cur] if x not in seen]
                if not nxt:
                    break
                cur = nxt[0]
                seen.add(cur)
                chain.append(cur)
            pts = place[chain]
            if len(chain) > 2 and np.linalg.norm(pts[0] - pts[-1]) < 3 * np.median(np.linalg.norm(np.diff(pts, axis=0), axis=1)):
                pts = np.vstack([pts, pts[:1]])
            loops.append(pts)
        return loops

    def texels(self, size):
        """Every texel the garment's triangles cover in a size-square image: its pixel (row, column), rest place,
        smooth normal, triangle and barycentric weights. Texels are taken a little past each triangle so the edges of
        an island are covered."""
        rows, cols, P, N, T, B = [], [], [], [], [], []
        for ti, (i0, i1, i2) in enumerate(self.tri):
            q = self.uv[[i0, i1, i2]] * size
            lo = np.floor(q.min(0) - 1).astype(int)
            hi = np.ceil(q.max(0) + 1).astype(int)
            xs, ys = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
            pts = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], 1)
            m = np.array([[q[1, 0] - q[0, 0], q[2, 0] - q[0, 0]], [q[1, 1] - q[0, 1], q[2, 1] - q[0, 1]]])
            if abs(np.linalg.det(m)) < 1e-9:
                continue
            w12 = np.linalg.solve(m, (pts - q[0]).T).T
            w = np.column_stack([1 - w12.sum(1), w12])
            # A little past the edge, measured in texels: the bary slack scaled by the triangle's size in the image.
            span = max(np.ptp(q[:, 0]), np.ptp(q[:, 1]), 1.0)
            inside = (w >= -1.2 / span).all(1)
            xi, yi = xs.ravel()[inside], ys.ravel()[inside]
            ok = (xi >= 0) & (xi < size) & (yi >= 0) & (yi < size)
            if not ok.any():
                continue
            ww = np.clip(w[inside][ok], 0, None)
            ww /= ww.sum(1, keepdims=True)
            rows.append(yi[ok]); cols.append(xi[ok])
            P.append(ww @ self.pos[[i0, i1, i2]])
            n = ww @ self.normals[[i0, i1, i2]]
            N.append(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9))
            T.append(np.full(ok.sum(), ti)); B.append(ww)
        rows, cols = np.concatenate(rows), np.concatenate(cols)
        P, N, T, B = np.concatenate(P), np.concatenate(N), np.concatenate(T), np.concatenate(B)
        # A texel covered by two triangles (near shared edges): keep the one it is most inside.
        inner = B.min(1)
        order = np.lexsort((-inner, rows * size + cols))
        key = (rows * size + cols)[order]
        first = np.ones(len(key), bool)
        first[1:] = key[1:] != key[:-1]
        k = order[first]
        return Texels(self, size, rows[k], cols[k], P[k], N[k], T[k], B[k])


class Texels:
    def __init__(self, g, size, rows, cols, p, n, tri, bary):
        self.g, self.size, self.rows, self.cols, self.p, self.n, self.tri, self.bary = g, size, rows, cols, p, n, tri, bary
        self._w = {}
        # Rig units one texel spans, the median over triangles.
        a, b = g.pos[g.tri[:, 0]], g.pos[g.tri[:, 1]]
        ua, ub = g.uv[g.tri[:, 0]], g.uv[g.tri[:, 1]]
        d3 = np.linalg.norm(b - a, axis=1)
        d2 = np.linalg.norm(ub - ua, axis=1) * size
        ok = d2 > 1e-6
        self.unit = float(np.median(d3[ok] / d2[ok]))

    def __len__(self):
        return len(self.p)

    def weight(self, bone):
        """The texels' weight on a bone (bary-mixed from the corners), 0 where the garment has none."""
        if bone not in self._w:
            v = self.g.weights.get(bone)
            self._w[bone] = np.zeros(len(self)) if v is None else (self.bary * v[self.g.tri[self.tri]]).sum(1)
        return self._w[bone]

    def weight_of(self, test):
        """The summed weight on every bone whose name passes test."""
        out = np.zeros(len(self))
        for b in self.g.weights:
            if test(b):
                out += self.weight(b)
        return out
