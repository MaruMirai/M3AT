# Turns the front torso's cells (the X cells over the chest, the diagonal-split
# squares of the waist below) into 2x2 grids: a new point halfway along each cell
# side and one in each cell's middle (the chest's X centres already are), so a
# horizontal line and a vertical one run through every cell. Neighbouring
# triangles that share a split side are split in two, so nothing cracks.
#
#   blender -b Models/v2body.blend --python anim_scripts/chest_grid.py -- <out.blend> [spokes|diamond] [--flat] [--chest]
#
# --chest: only the chest's X cells (the top two rows, 2x4 cells over both sides); the waist is left as it is.
#
# spokes: each small square's diagonal runs to the cell's middle (the old X kept,
# at half size). diamond: each small square's diagonal joins the two side
# midpoints, so the middle holds only the plus.
# New points sit on a smooth surface through their ends (the PN-triangle
# midpoint, worked out in every shape key from that key's own normals), so the
# chest's curve is kept and not flattened; --flat puts them on the straight
# line instead. Weights, UVs and key places are blended from the ends. Existing
# vertex numbers are unchanged; the new ones come after them.
import bpy, bmesh, sys
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = argv[0]
MODE = 'diamond' if 'diamond' in argv else 'spokes'
FLAT = '--flat' in argv
CHEST = '--chest' in argv

# The cell corners, left half (-x), rows from z 18.2 (below the collar bones)
# down to z 13.3 (the hips' top), columns from the middle outward; the right
# half is found by mirroring. Rows 0-1 are the chest's poked cells.
LEFT = [[10, 60, 61], [8, 57, 58], [6, 51, 52], [4, 45, 46], [2, 39, 40], [0, 33, 34]]

ob = bpy.data.objects['Body']
me = ob.data
bm = bmesh.new()
bm.from_mesh(me)
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
V0 = list(bm.verts)  # the original vertices by number (bm.verts' table goes stale as points are added)
co = np.array([v.co[:] for v in bm.verts])

def mirror(v):
    t = co[v] * [-1, 1, 1]
    d = np.linalg.norm(co - t, axis=1)
    assert d.min() < 1e-4, v
    return int(d.argmin())

RIGHT = [[mirror(v) for v in row] for row in LEFT]
cells = []
for grid in (LEFT, RIGHT):
    for r in range(2 if CHEST else len(grid) - 1):
        for c in range(len(grid[r]) - 1):
            cells.append([grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]])

shape_layers = list(bm.verts.layers.shape.values())
shape_names = list(bm.verts.layers.shape.keys())
deform = bm.verts.layers.deform.active
uvl = bm.loops.layers.uv.active

# Every key's places and smooth normals, for the PN midpoints.
tris = [[v.index for v in f.verts] for f in bm.faces]
def normals(P):
    N = np.zeros_like(P)
    for t in tris:
        n = np.cross(P[t[1]] - P[t[0]], P[t[2]] - P[t[0]])
        for i in t:
            N[i] += n
    return N / np.maximum(np.linalg.norm(N, axis=1)[:, None], 1e-12)
places = {'co': co}
for name, lay in zip(shape_names, shape_layers):
    places[name] = np.array([v[lay][:] for v in bm.verts])
norms = {k: normals(P) for k, P in places.items()}

def mid_place(P, N, a, b):
    m = (P[a] + P[b]) / 2
    if FLAT:
        return m
    e = P[b] - P[a]
    return m - (np.dot(e, N[a]) * N[a] + np.dot(-e, N[b]) * N[b]) / 8

# Faces of each cell: those whose vertices are all its corners or its middle.
by_vert = {}
for f in bm.faces:
    for v in f.verts:
        by_vert.setdefault(v.index, []).append(f)
cell_faces, cell_mid = [], []
for cell in cells:
    s = set(cell)
    cand = {f for v in cell for f in by_vert[v]}
    mids = set()
    for f in cand:
        out = [v.index for v in f.verts if v.index not in s]
        if len(out) == 1:
            mids.add(out[0])
    mid = None
    for m in mids:
        if sum(1 for f in by_vert[m] if all(v.index in s or v.index == m for v in f.verts)) == 4:
            mid = m
    keep = s | ({mid} if mid is not None else set())
    fs = [f for f in cand if all(v.index in keep for v in f.verts)]
    assert len(fs) == (4 if mid is not None else 2), (cell, len(fs), mid)
    cell_faces.append(fs)
    cell_mid.append(mid)

# Order each cell's corners the way its faces wind.
for i, cell in enumerate(cells):
    f = cell_faces[i][0]
    n = np.array(f.normal[:])
    a, b, c = (co[v] for v in cell[:3])
    if np.dot(np.cross(b - a, c - a), n) < 0:
        cells[i] = cell[::-1]

def uv_of(face, v):
    for l in face.loops:
        if l.vert.index == v:
            return l[uvl].uv.copy()
    raise KeyError(v)

def blend_deform(target, sources):
    acc = {}
    for v, w in sources:
        for g, x in V0[v][deform].items():
            acc[g] = acc.get(g, 0) + w * x
    dv = target[deform]
    for g, x in acc.items():
        if x > 1e-6:
            dv[g] = x

new_mid = {}  # (a, b) sorted -> BMVert
bulge = []
def edge_mid(a, b):
    k = (min(a, b), max(a, b))
    if k in new_mid:
        return new_mid[k]
    v = bm.verts.new(mid_place(co, norms['co'], a, b))
    for name, lay in zip(shape_names, shape_layers):
        v[lay] = mid_place(places[name], norms[name], a, b)
    blend_deform(v, [(a, .5), (b, .5)])
    bulge.append(np.linalg.norm(np.array(v.co[:]) - (co[a] + co[b]) / 2))
    new_mid[k] = v
    return v

def centre(cell):
    # Coons blend: the four side midpoints' mean, less the corners' mean / 2.
    mids = [edge_mid(cell[j], cell[(j + 1) % 4]) for j in range(4)]
    def at(P_of_mid, P):
        return sum(P_of_mid(m) for m in mids) / 2 - sum(P[c] for c in cell) / 4
    v = bm.verts.new(at(lambda m: np.array(m.co[:]), co))
    for name, lay in zip(shape_names, shape_layers):
        v[lay] = at(lambda m: np.array(m[lay][:]), places[name])
    blend_deform(v, [(c, .25) for c in cell])
    return v

# Build every cell's midpoints first, so the neighbours can be split.
for cell in cells:
    for j in range(4):
        edge_mid(cell[j], cell[(j + 1) % 4])

region = {f for fs in cell_faces for f in fs}
new_faces = []
def add(vs, like, uvs):
    f = bm.faces.new(vs)
    f.smooth, f.material_index = like
    for l, uv in zip(f.loops, uvs):
        l[uvl].uv = uv
    new_faces.append(f)
    return f

seams = {}
for e in bm.edges:
    seams[frozenset(v.index for v in e.verts)] = e.seam

# Neighbours: any face outside the cells holding a split side.
split = 0
for f in list(bm.faces):
    if f in region:
        continue
    vs = [v.index for v in f.verts]
    assert sum((min(vs[j], vs[(j + 1) % 3]), max(vs[j], vs[(j + 1) % 3])) in new_mid for j in range(3)) <= 1, vs
    for j in range(3):
        a, b, c = vs[j], vs[(j + 1) % 3], vs[(j + 2) % 3]
        k = (min(a, b), max(a, b))
        if k in new_mid:
            m = new_mid[k]
            ua, ub, uc = uv_of(f, a), uv_of(f, b), uv_of(f, c)
            um = (ua + ub) / 2
            V = V0
            like = (f.smooth, f.material_index)
            add([V[a], m, V[c]], like, [ua, um, uc])
            add([m, V[b], V[c]], like, [um, ub, uc])
            bm.faces.remove(f)
            split += 1
            break

for cell, fs, mid in zip(cells, cell_faces, cell_mid):
    like = (fs[0].smooth, fs[0].material_index)
    uvc = [uv_of(next(f for f in fs if cell[j] in [v.index for v in f.verts]), cell[j]) for j in range(4)]
    if mid is not None:
        O = V0[mid]
        uvo = uv_of(fs[0], mid)
    else:
        O = centre(cell)
        uvo = sum(uvc, uvc[0] * 0) / 4
    M = [edge_mid(cell[j], cell[(j + 1) % 4]) for j in range(4)]
    uvm = [(uvc[j] + uvc[(j + 1) % 4]) / 2 for j in range(4)]
    C = [V0[v] for v in cell]
    for f in fs:
        bm.faces.remove(f)
    for j in range(4):
        p = (j - 1) % 4  # the side before corner j
        if MODE == 'spokes':
            add([O, C[j], M[j]], like, [uvo, uvc[j], uvm[j]])
            add([O, M[j], C[(j + 1) % 4]], like, [uvo, uvm[j], uvc[(j + 1) % 4]])
        else:
            add([C[j], M[j], M[p]], like, [uvc[j], uvm[j], uvm[p]])
            add([M[j], O, M[p]], like, [uvm[j], uvo, uvm[p]])

# Halves of a seamed side stay seamed; old diagonals left without faces go.
for (a, b), m in new_mid.items():
    if seams.get(frozenset((a, b))):
        for e in m.link_edges:
            if e.other_vert(m).index in (a, b):
                e.seam = True
loose = [e for e in bm.edges if not e.link_faces]
for e in loose:
    bm.edges.remove(e)

nv, nf = len(me.vertices), len(me.polygons)
bm.normal_update()
bm.to_mesh(me)
me.update()
print('CHESTGRID mode %s flat %s chest %s: vertices %d -> %d, triangles %d -> %d, cells %d, neighbours split %d, loose edges removed %d, most bulge off the straight line %.4f'
      % (MODE, FLAT, CHEST, nv, len(me.vertices), nf, len(me.polygons), len(cells), split, len(loose), max(bulge)))
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
