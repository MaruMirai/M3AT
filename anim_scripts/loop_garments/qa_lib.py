"""What the garment QA shares: garments read from their .glb, skinned and shaped with the body, what the game would draw
of each layer, and a z-buffer renderer. Inner loops in qa_fast.c, built with gcc into a temporary folder when needed.
Rig units, Blender's axes (the figure faces -y, its left at +x)."""
import ctypes, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from glb_edit import Prim, read_glb, to_blender, world_matrix

HIDE_REACH, HIDE_LOOK = 0.04, 0.25          # cells: export_frames.py's hidden_under
GARMENT_INSIDE, GARMENT_LOOK = 0.04, 0.2    # cells: SkinnedFigure.cs's UnderOf


def _library():
    src = os.path.join(HERE, 'qa_fast.c')
    lib = os.path.join(tempfile.gettempdir(), 'm3at_qa_fast_%d_%d.so' % (os.getuid(), int(os.path.getmtime(src))))
    if not os.path.exists(lib):
        tmp = lib + '.%d' % os.getpid()
        subprocess.check_call(['gcc', '-O3', '-ffast-math', '-shared', '-fPIC', src, '-o', tmp, '-lm'])
        os.replace(tmp, lib)
    return ctypes.CDLL(lib)


LIB = _library()
_p = lambda a: a.ctypes.data_as(ctypes.c_void_p)
_d = lambda a: np.ascontiguousarray(a, dtype=np.float64)
_i = lambda a: np.ascontiguousarray(a, dtype=np.int32)


def raster(P, T, W, H):
    P, T = _d(P), _i(T)
    fid = np.empty((H, W), np.int32)
    z, u, v = (np.zeros((H, W), np.float32) for _ in range(3))
    LIB.raster(_p(P), _p(T), len(T), W, H, _p(fid), _p(z), _p(u), _p(v))
    return fid, z, u, v


def rays(O, D, length, V, T):
    O, D, V, T = _d(O), _d(D), _d(V), _i(T)
    n = len(O)
    L = _d(np.broadcast_to(length, n))
    hit, s = np.full(n, -1, np.int32), np.zeros(n)
    LIB.rays(_p(O), _p(D), _p(L), n, _p(V), _p(T), len(T), _p(hit), _p(s))
    return hit, s


def nearest(Q, V, T):
    Q, V, T = _d(Q), _d(V), _i(T)
    n = len(Q)
    tri, d, u, v = np.zeros(n, np.int32), np.zeros(n), np.zeros(n), np.zeros(n)
    LIB.nearest(_p(Q), n, _p(V), _p(T), len(T), _p(tri), _p(d), _p(u), _p(v))
    return tri, d, np.stack([1 - u - v, u, v], 1)


def face_normals(V, T, unit=True):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12) if unit else n


def vertex_normals(V, T):
    n = np.zeros_like(V)
    f = face_normals(V, T, False)
    for k in range(3):
        np.add.at(n, T[:, k], f)
    return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)


class Body:
    def __init__(self, path):
        d = np.load(path)
        self.V, self.T, self.UV, self.W = d['V'], d['T'].astype(int), d['UV'], d['W']
        self.deform, self.K, self.names = [str(x) for x in d['deform']], d['K'], [str(x) for x in d['names']]
        self.HV, self.HT, self.cell = d['HV'], d['HT'].astype(int), float(d['cell'])
        self.keys = {k[4:]: d[k] for k in d.files if k.startswith('key_')}
        self.heads = d['heads']
        self.bi = {n: i for i, n in enumerate(self.deform)}
        self.name = 'body'
        self.HW = np.zeros((len(self.HV), len(self.deform)))
        self.HW[:, self.bi['spine.006']] = 1.0


KEEP_WEIGHTS = {'Duster', 'TribalA', 'Parka', 'Cape', 'Robe', 'RobeRoyal', 'Burka', 'LabCoat'}   # export_frames.py's, and...
KEEP_PREFIX = ('Skirt', 'Dress', 'SleevelessDress')                                                # ...its SKIRTS and DRESSES
# export_frames.py's part_weights garments among the body-faced ones: the vertices with weights of their own keep them,
# the rest take the body's; and those that set parts_hide False, whose own-weighted parts (the loincloth's flaps, hung
# clear of the thighs) hide no skin.
PART_WEIGHTS = {'Loincloth'}
PARTS_HIDE_NOT = {'Loincloth'}
ALWAYS_FITTED = {'thin', 'fat', 'hulk'}
HANG_BONES, HANG_NOT = ('thigh', 'shin', 'foot', 'toe'), ('shoulder', 'upper_arm', 'forearm', 'hand')
HANG_FROM, HANG_FULL, HANG_PASSES, HANG_KEEP = 0.02, 0.05, 30, 0.03   # cells
FILL_SHARE, FILL_PASSES, FILL_WAY_PASSES = 0.5, 8, 4


def unit(a):
    return a / (np.linalg.norm(a, axis=-1)[..., None] + 1e-12)


def game_fit(g, body):
    """Gives the garment what export_frames.py would write for it on this body (write_garment, ported): the body's
    weights at the nearest place under each vertex (unless it keeps its own), and each body key fitted from the body
    (followed, smoothed where it hangs clear over the legs, pushed out of the reshaped skin, its dents filled) unless it
    has its own of one not in ALWAYS_FITTED. g.own_W and g.own_keys keep what the file had."""
    g.own_W, g.own_keys = g.W, g.keys
    keeps = (g.name in KEEP_WEIGHTS or g.name.startswith(KEEP_PREFIX)
             or bool(getattr(g, 'extras', {}).get('own_weights')))   # (as export_frames.py reads the property too)
    k, gap, s = nearest(g.V, body.V, body.T)
    tri = body.T[k]
    under = np.einsum('vc,vcb->vb', s, body.W[tri])
    if g.name in PART_WEIGHTS and g.skinned:
        own = g.W.sum(1) > 0
        g.W = np.where(own[:, None], g.W / np.maximum(g.W.sum(1, keepdims=True), 1e-9), under)
        if g.name in PARTS_HIDE_NOT:
            g.hide_T = g.T[~own[g.T].all(1)]
    elif not (keeps and g.skinned):
        g.W = under
    else:   # body_cut_weights: what lies on the skin takes the body's, the rest (the skirt) keeps its own
        steps = np.bincount((gap / body.cell / 0.0005).astype(int))
        on = gap / body.cell <= (steps.argmax() + 0.5) * 0.0005 * 1.25
        g.W = np.where(on[:, None], under, g.W)
    n_body = vertex_normals(body.V, body.T)
    out = unit(np.einsum('vc,vcx->vx', s, n_body[tri]))
    foot = np.einsum('vc,vcx->vx', s, body.V[tri])
    buried = (gap > 0.005 * body.cell) & (((g.V - foot) * face_normals(body.V, body.T)[k]).sum(1) < 0)
    legs = [i for i, n in enumerate(body.deform) if n.startswith(HANG_BONES)]
    arms = [i for i, n in enumerate(body.deform) if n.startswith(HANG_NOT)]
    t = np.clip((gap / body.cell - HANG_FROM) / (HANG_FULL - HANG_FROM), 0, 1)
    hang = t * t * (3 - 2 * t) * under[:, legs].sum(1)
    w = g.W / np.maximum(g.W.sum(1, keepdims=True), 1e-9)
    hang = hang * np.maximum(0, 1 - 2 * w[:, arms].sum(1))
    N = np.zeros((len(g.V), len(g.V)))
    for a, b in g.edges():
        N[a, b] = N[b, a] = 1
    has = N.sum(1) > 0
    N /= np.maximum(N.sum(1, keepdims=True), 1)
    for _ in range(FILL_WAY_PASSES):
        # (the neighbours' sum, as the exporter's filled() has it)
        out = unit(out + N @ out * (N > 0).sum(1)[:, None])
    keys = {}
    for name, delta in body.keys.items():
        mine = g.own_keys.get(name)
        if mine is not None and name.lower() not in ALWAYS_FITTED and np.linalg.norm(mine, axis=1).max() > 1e-6:
            keys[name] = mine
            continue
        f = np.einsum('vc,vcx->vx', s, delta[tri])
        for _ in range(HANG_PASSES if hang.max() > 0 else 0):
            f = np.where(has[:, None], f + (N @ f - f) * hang[:, None], f)
        followed = f.copy()
        BV = body.V + delta
        q = g.V + f
        k2, _, s2 = nearest(q, BV, body.T)
        loc, n2 = np.einsum('vc,vcx->vx', s2, BV[body.T[k2]]), face_normals(BV, body.T)[k2]
        least = np.where(hang > 0, np.minimum(gap, HANG_KEEP * body.cell), 0.0)
        push = (((q - loc) * n2).sum(1) < least) & ~buried
        f[push] = (loc + n2 * np.where(least == 0, gap, least)[:, None] - g.V)[push]
        for _ in range(FILL_PASSES):
            behind = ((N @ f - f) * out).sum(1)
            f = f + out * (np.where(has, np.maximum(behind, 0), 0) * FILL_SHARE)[:, None]
        f[buried] = followed[buried]
        keys[name] = f
    g.keys = keys
    return g


class Garment:
    """One .glb, welded by place (so a UV seam isn't an edge)."""

    def __init__(self, path, body, name=None):
        self.name = name or os.path.splitext(os.path.basename(path))[0]
        j, b = read_glb(path)
        mi = next(nd['mesh'] for nd in j['nodes'] if 'mesh' in nd)
        self.extras = next((nd.get('extras', {}) for nd in j['nodes'] if nd.get('mesh') == mi), {})
        M = world_matrix(j, mi)
        place, T, UV, W, keys, norm = [], [], [], [], {}, []
        self.images, self.influences = len(j.get('images', [])), 0
        joints = [j['nodes'][n]['name'] for n in j['skins'][0]['joints']] if j.get('skins') else []
        n0 = 0
        for prim in j['meshes'][mi]['primitives']:
            pr = Prim(j, b, mi, prim)
            at = to_blender(pr.attrs['POSITION'] @ M[:3, :3].T + M[:3, 3])
            place.append(at)
            T.append(pr.tri + n0)
            UV.append(pr.attrs.get('TEXCOORD_0', np.zeros((len(at), 2))))
            w = np.zeros((len(at), len(body.deform)))
            for s in pr.joint_sets:
                J, X = pr.attrs[s].astype(int), pr.attrs[s.replace('JOINTS', 'WEIGHTS')]
                self.influences = max(self.influences, 4 * (int(s.split('_')[1]) + 1))
                for c in range(4):
                    for r in range(len(at)):
                        if X[r, c] > 0 and joints[J[r, c]] in body.bi:
                            w[r, body.bi[joints[J[r, c]]]] += X[r, c]
            W.append(w)
            for nm, t in zip(pr.names, pr.targets):
                keys.setdefault(nm, []).append(to_blender(t['POSITION'] @ M[:3, :3].T))
            n0 += len(at)
        place, T, W = np.concatenate(place), np.concatenate(T), np.concatenate(W)
        self.file_vertices = len(place)
        index, first, rep = {}, [], np.zeros(len(place), int)
        for r, p in enumerate(place):
            k = tuple(np.round(p * 2500).astype(int))
            if k not in index:
                index[k] = len(first)
                first.append(r)
            rep[r] = index[k]
        self.V, self.W = place[first], W[first]
        self.UV = np.concatenate(UV)[T]
        self.T = rep[T]
        ok = (self.T[:, 0] != self.T[:, 1]) & (self.T[:, 1] != self.T[:, 2]) & (self.T[:, 0] != self.T[:, 2])
        self.flat = int((~ok).sum())
        self.T, self.UV = self.T[ok], self.UV[ok]
        self.keys = {k: np.concatenate(v)[first] for k, v in keys.items() if sum(map(len, v)) == len(place)}
        self.skinned = bool(joints)
        self.measured = self.W.sum(1)

    def edges(self):
        count = {}
        for t in self.T:
            for a, b in ((0, 1), (1, 2), (2, 0)):
                e = (min(t[a], t[b]), max(t[a], t[b]))
                count[e] = count.get(e, 0) + 1
        return count

    def rims(self):
        """The open edges' rings, each as its vertices in order (open chains too)."""
        adj = {}
        for (a, b), c in self.edges().items():
            if c == 1:
                adj.setdefault(a, []).append(b)
                adj.setdefault(b, []).append(a)
        seen, out = set(), []
        for s in adj:
            if s in seen:
                continue
            ring, prev, cur = [s], None, s
            seen.add(s)
            while True:
                nx = [x for x in adj[cur] if x != prev and x not in seen]
                if not nx:
                    break
                prev, cur = cur, nx[0]
                seen.add(cur)
                ring.append(cur)
            out.append(ring)
        return out


def skin(V, W, K):
    """V posed by the skinning matrices K (bones x 4 x 4), linear blending, weights normalised."""
    s = W.sum(1, keepdims=True)
    Wn = W / np.where(s > 0, s, 1)
    Vh = np.concatenate([V, np.ones((len(V), 1))], 1)
    X = np.einsum('bij,vj->vbi', K[:, :3, :], Vh)
    return np.einsum('vbi,vb->vi', X, Wn) + (1 - Wn.sum(1))[:, None] * V


def shaped(mesh, key, amount=1.0):
    return mesh.V + amount * mesh.keys[key] if key and key in mesh.keys else mesh.V


def covered(P, N, V, T, cell, inside=HIDE_REACH, look=HIDE_LOOK, near=True):
    """Which points P (normals N) lie under the mesh V, T, as the exporter (near) or UnderOf (not near) tests them."""
    hit, _ = rays(P - N * inside * cell, N, (inside + look) * cell, V, T)
    out = hit >= 0
    if near:
        _, d, _ = nearest(P, V, T)
        out &= d <= inside * cell
    return out


def hidden(mesh, over, cell, body=False):
    """The mesh's triangles the game leaves out under the garment over, at rest in the base shape."""
    N = vertex_normals(mesh.V, mesh.T)
    OT = getattr(over, 'hide_T', over.T)   # (export_frames.py's parts_hide)
    cv = covered(mesh.V, N, over.V, OT, cell) if body else \
        covered(mesh.V, N, over.V, OT, cell, GARMENT_INSIDE, GARMENT_LOOK, False)
    if not body:   # OnVertex
        d = np.linalg.norm(mesh.V[:, None] - over.V[None], axis=2).min(1)
        cv |= d < 1e-4 * cell
    all3 = cv[mesh.T].all(1)
    mid, nm = mesh.V[mesh.T].mean(1), N[mesh.T].sum(1)
    nm /= np.linalg.norm(nm, axis=1)[:, None] + 1e-12
    m = covered(mid, nm, over.V, OT, cell) if body else \
        covered(mid, nm, over.V, OT, cell, GARMENT_INSIDE, GARMENT_LOOK, False)
    return all3 & m


CELLS = 10   # a triangle's side is cut into this many for the covered map


def cell_points(mesh):
    u, v = [(a.ravel() + 1 / 3) / CELLS for a in np.meshgrid(np.arange(CELLS), np.arange(CELLS), indexing='ij')]
    inside = u + v <= 1.0
    u, v = u[inside], v[inside]
    B = np.stack([1 - u - v, u, v], 1)
    N = vertex_normals(mesh.V, mesh.T)
    P = np.einsum('cb,tbx->tcx', B, mesh.V[mesh.T])
    NN = np.einsum('cb,tbx->tcx', B, N[mesh.T])
    NN /= np.linalg.norm(NN, axis=2)[..., None] + 1e-12
    grid = np.full((CELLS + 1, CELLS + 1), 0)
    grid[(u * CELLS).astype(int), (v * CELLS).astype(int)] = np.arange(len(u))
    return P, NN, grid


def covered_map(mesh, over, cell, margin, body=False):
    """Per triangle and cell, whether the mesh there is under the garment over at rest and further than margin (rig
    units) inside its open edges: showing there, it has come through."""
    P, N, grid = cell_points(mesh)
    s = P.shape[:2]
    P, N = P.reshape(-1, 3), N.reshape(-1, 3)
    inside, look = (HIDE_REACH, HIDE_LOOK) if body else (GARMENT_INSIDE, GARMENT_LOOK)
    c = covered(P, N, over.V, over.T, cell, inside, look, body)
    rim = np.array([(a, b, b) for (a, b), n in over.edges().items() if n == 1], int)
    if len(rim):
        idx = np.nonzero(c)[0]
        # distance to the open edges, as thin triangles
        A, B = over.V[rim[:, 0]], over.V[rim[:, 1]]
        AB = B - A
        L2 = (AB ** 2).sum(1) + 1e-12
        far = np.ones(len(idx), bool)
        for k in range(len(rim)):
            t = np.clip(((P[idx] - A[k]) @ AB[k]) / L2[k], 0, 1)
            d = np.linalg.norm(P[idx] - A[k] - t[:, None] * AB[k], axis=1)
            far &= d > margin
        c[idx] = far
    return c.reshape(s), grid


def look_along(way):
    """Rotation: rows are the screen's right, up and towards the viewer, looking along way."""
    f = np.asarray(way, float)
    f /= np.linalg.norm(f)
    up = np.array([0, 0, 1.0]) if abs(f[2]) < 0.95 else np.array([0, 1.0, 0])
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    return np.stack([r, np.cross(r, f), -f])


VIEWS = {'front': (0, 1, 0), 'back': (0, -1, 0), 'left': (-1, 0, 0), 'right': (1, 0, 0), 'top': (0, 0.05, -1),
         'fl': (-1, 1, -0.6), 'fr': (1, 1, -0.6), 'bl': (-1, -1, -0.6), 'br': (1, -1, -0.6),
         'game front': (0, 1, -0.9), 'game back': (0, -1, -0.9), 'low front': (0, 1, 0.5), 'low back': (0, -1, 0.5)}
# 'left' looks at the figure's left side (from +x), 'fl' at its front left from above.

def to_screen(P, R, box, px):
    Q = P @ R.T
    return np.stack([(Q[:, 0] - box[0]) * px, (box[3] - Q[:, 1]) * px, Q[:, 2]], 1)


def draw(parts, way, size=300, box=None, wire=False, light=(0.35, 0.55, 0.75), bg=(74, 78, 84), smooth=True, pad=0.4):
    """A picture of parts, each (V, T, colour or per-triangle colours), or with a fourth, (its triangles' covered map,
    the map's grid) from covered_map: those places are drawn red, so only skin or cloth that has come through is.
    wire: True, or the parts' numbers to wire."""
    maps = [p[3] if len(p) > 3 else None for p in parts]
    parts = [p[:3] for p in parts]
    R = look_along(way)
    if box is None:
        Q = np.concatenate([V for V, _, _ in parts]) @ R.T
        lo, hi = Q.min(0) - pad, Q.max(0) + pad
        box = (lo[0], hi[0], lo[1], hi[1])
    px = size * 2 / (box[3] - box[1 + 1])   # drawn at twice the size, then halved
    w, h = int((box[1] - box[0]) * px), int((box[3] - box[2]) * px)
    VV, TT, CC, NN, n0, owner = [], [], [], [], 0, []
    for k, (V, T, c) in enumerate(parts):
        VV.append(V)
        TT.append(T + n0)
        CC.append(np.broadcast_to(np.asarray(c, float), (len(T), 3)))
        NN.append(vertex_normals(V, T))
        owner.append(np.full(len(T), k))
        n0 += len(V)
    V, T, C, N, owner = map(np.concatenate, (VV, TT, CC, NN, owner))
    S = to_screen(V, R, box, px)
    fid, z, u, v = raster(S, T, w, h)
    img = np.empty((h, w, 3))
    img[:] = bg
    m = fid >= 0
    f = fid[m]
    B = np.stack([1 - u[m] - v[m], u[m], v[m]], 1)
    n = np.einsum('pk,pkx->px', B, N[T[f]]) if smooth else face_normals(V, T)[f]
    n = n @ R.T
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
    base = C[f].copy()
    start = np.concatenate([[0], np.cumsum([len(t) for _, t, _ in parts])])
    uu, vv = u[m], v[m]
    for k, mp in enumerate(maps):
        if mp is not None and mp[0] is not None:
            mine = owner[f] == k
            cell_ = mp[1][np.minimum((uu[mine] * CELLS).astype(int), CELLS), np.minimum((vv[mine] * CELLS).astype(int), CELLS)]
            hit = mp[0][f[mine] - start[k], cell_]
            idx = np.nonzero(mine)[0][hit]
            base[idx] = (230, 60, 50)
    front = (face_normals(V, T)[f] @ R.T)[:, 2] > 0
    n = np.where(front[:, None], n, -n)
    lt = np.array(light) / np.linalg.norm(light)
    sh = 0.42 + 0.58 * np.clip(n @ lt, 0, 1)
    col = base * sh[:, None]
    col[~front] = col[~front] * 0.55 + np.array([20, 25, 60]) * 0.45   # the inside, bluer and darker
    img[m] = col
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    if wire is not False:
        d = ImageDraw.Draw(im)
        done = set()
        for k in np.unique(f):
            if wire is not True and owner[k] not in wire:
                continue
            for a, b in ((0, 1), (1, 2), (2, 0)):
                e = (min(T[k, a], T[k, b]), max(T[k, a], T[k, b]))
                if e in done:
                    continue
                done.add(e)
                A, Bq = S[e[0]], S[e[1]]
                steps = max(2, int(np.hypot(*(Bq - A)[:2]) / 6))
                pts = A + np.linspace(0, 1, steps + 1)[:, None] * (Bq - A)
                for p, q in zip(pts, pts[1:]):
                    mx, my = int((p[0] + q[0]) / 2), int((p[1] + q[1]) / 2)
                    if 0 <= mx < w and 0 <= my < h and (p[2] + q[2]) / 2 >= z[my, mx] - 0.06:
                        d.line([p[0], p[1], q[0], q[1]], fill=(25, 25, 30), width=1)
    return im.resize((max(1, w // 2), max(1, h // 2)), Image.LANCZOS)


def label(im, text, h=16):
    out = Image.new('RGB', (im.width, im.height + h), 'white')
    out.paste(im, (0, h))
    ImageDraw.Draw(out).text((3, 2), text, fill=(0, 0, 0))
    return out


def grid(rows, gap=4):
    w = max(sum(i.width + gap for i in r) for r in rows)
    out = Image.new('RGB', (w, sum(max(i.height for i in r) + gap for r in rows)), 'white')
    y = 0
    for r in rows:
        x = 0
        for i in r:
            out.paste(i, (x, y))
            x += i.width + gap
        y += max(i.height for i in r) + gap
    return out


# ------------------------------------------------------------------------------------------------------- pinned hems
PINS = os.environ.get('QA_PINS', '1') != '0'   # QA_PINS=0: hems posed by their blended weights, as before pinning


def pin(g, body):
    """Pins g's hem points to the body edges they lie on, as the game does (Source/PinnedHems.cs; find_pins.py's rule,
    run on the garment as game_fit leaves it): each such point is then posed as the place between its edge's two posed
    ends, not by their weights blended, so a hem cut across a long triangle no longer sinks into a bent joint. Sets
    g.pins (found) and g.posed(K, key, amount), which qa.py and qa_poses.py use. Returns g."""
    import find_pins
    g.pins = []
    if not PINS:
        return g
    c = body.cell
    if not hasattr(body, '_pin_data'):
        BN = find_pins.normals(body.V / c, body.T)
        E = np.array(sorted({(min(t[a], t[b]), max(t[a], t[b])) for t in body.T.tolist()
                             for a, b in ((0, 1), (1, 2), (2, 0))}))
        bw = [{int(b): float(x) for b, x in zip(np.nonzero(r)[0], r[np.nonzero(r)[0]])} for r in body.W]
        body._pin_data = (BN, E, bw)
    BN, E, bw = body._pin_data
    Wn = g.W / np.maximum(g.W.sum(1, keepdims=True), 1e-12)
    w = [{int(b): float(x) for b, x in zip(np.nonzero(r)[0], r[np.nonzero(r)[0]])} for r in Wn]
    # (low footwear, under_legwear in the game's file, is pinned inside too: creased under the trousers' cuff)
    found, _ = find_pins.pins_of(g.V / c, w, g.T, body.V / c, bw, BN, E, g.name in ('Shoes', 'Socks', 'Sandals'))
    g.pins = [(i, a, b, t, gap * c) for i, a, b, t, gap, _slip, _place in found]
    if not g.pins:
        return g
    idx = np.array([p[0] for p in g.pins])
    A = np.array([p[1] for p in g.pins])
    B = np.array([p[2] for p in g.pins])
    t = np.array([p[3] for p in g.pins])[:, None]
    gap = np.array([p[4] for p in g.pins])[:, None]

    def posed(K, key=None, amount=1.0):
        P = shaped(g, key, amount)
        out = skin(P, g.W, K)
        BV = body.V + amount * body.keys[key] if key and key in body.keys else body.V
        N = vertex_normals(BV, body.T)
        XA, XB = BV[A] + N[A] * gap, BV[B] + N[B] * gap     # the edge's ends, pushed out by the hem's gap
        ends = (1 - t) * skin(XA, body.W[A], K) + t * skin(XB, body.W[B], K)
        # The point's own skinning of the same place taken off, so what the garment adds (a lift) rides on top.
        out[idx] += ends - skin((1 - t) * XA + t * XB, g.W[idx], K)
        return out
    g.posed = posed
    return g
