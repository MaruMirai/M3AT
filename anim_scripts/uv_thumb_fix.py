"""Option A: keep the body's own UV layout; unwrap the thumb faces (and any face whose UVs are broken) into free space,
the right thumb stacked on the left's mirror as the rest of the layout is; then seams from the UV islands.
Made 2026-12-02 for Maru's rebuilt thumb on v2body.blend (its faces had never been unwrapped). The body must be mirror
symmetric. Writes a copy; the open file is left as it was.

  blender -b <body.blend> --python anim_scripts/uv_thumb_fix.py -- <out.blend>"""
import bpy, bmesh, numpy as np, sys
from mathutils.kdtree import KDTree
out = sys.argv[sys.argv.index('--') + 1]
ob = bpy.data.objects['Body']; bpy.context.view_layer.objects.active = ob
if ob.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
me = ob.data; gs = ob.vertex_groups
co = np.array([v.co[:] for v in me.vertices])
kd = KDTree(len(co))
for i, c in enumerate(co): kd.insert(c, i)
kd.balance()
mirror = [kd.find((-c[0], c[1], c[2]))[1] for c in co]
uv = me.uv_layers.active.data
def a2(p): return 0.5 * abs(sum(p[i][0]*p[(i+1)%len(p)][1] - p[(i+1)%len(p)][0]*p[i][1] for i in range(len(p))))
ratio = []
for p in me.polygons:
    ratio.append(a2([uv[l].uv for l in p.loop_indices]) / max(p.area, 1e-9))
ratio = np.array(ratio); med = np.median(ratio)
def bone(p):
    w = {}
    for v in p.vertices:
        for g in me.vertices[v].groups:
            n = gs[g.group].name
            if not n.startswith('-'): w[n] = w.get(n, 0) + g.weight
    return max(w, key=w.get) if w else ''
left = set(); right = set()
for p in me.polygons:
    b = bone(p); broken = ratio[p.index] > 8 * med or ratio[p.index] < med / 50
    if b.startswith('thumb') or (broken and p.area > 0.02):
        (left if p.center.x > 0 else right).add(p.index)
# the right set must be the left's mirror, face for face
by_verts = {frozenset(p.vertices): p.index for p in me.polygons}
mir = {f: by_verts[frozenset(mirror[v] for v in me.polygons[f].vertices)] for f in left}
right_from_left = set(mir.values())
print('THUMB left %d, right %d, right as mirror %d, same: %s' % (len(left), len(right), len(right_from_left), right == right_from_left))
left |= {by_verts[frozenset(mirror[v] for v in me.polygons[f].vertices)] for f in right}
mir = {f: by_verts[frozenset(mirror[v] for v in me.polygons[f].vertices)] for f in left}
# unwrap the left set on its own
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_mode(type='FACE'); bpy.ops.mesh.select_all(action='DESELECT')
bpy.ops.object.mode_set(mode='OBJECT')
for p in me.polygons: p.select = p.index in left
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02, area_weight=0.0, scale_to_bounds=False)
bpy.ops.object.mode_set(mode='OBJECT')
uv = me.uv_layers.active.data
L = sorted(left)
pts = np.array([uv[l].uv[:] for f in L for l in me.polygons[f].loop_indices])
area_uv = sum(a2([uv[l].uv for l in me.polygons[f].loop_indices]) for f in L); area3 = sum(me.polygons[f].area for f in L)
s = np.sqrt(med * area3 / area_uv)          # to the body's median texel density
lo = pts.min(0); size = (pts.max(0) - lo) * s
# a free spot on the sheet: raster the other faces, slide a box of this size
N = 256; occ = np.zeros((N, N), bool)
from PIL import Image, ImageDraw
im = Image.new('L', (N, N), 0); dr = ImageDraw.Draw(im)
for p in me.polygons:
    if p.index in left or p.index in mir.values(): continue
    dr.polygon([(uv[l].uv[0]*N, uv[l].uv[1]*N) for l in p.loop_indices], fill=1, outline=1)
head = bpy.data.objects.get('Head')
if head:
    hu = head.data.uv_layers.active.data
    for p in head.data.polygons: dr.polygon([(hu[l].uv[0]*N, hu[l].uv[1]*N) for l in p.loop_indices], fill=1, outline=1)
occ = np.array(im).T > 0   # occ[x, y]
w, h = int(np.ceil(size[0]*N)) + 4, int(np.ceil(size[1]*N)) + 4
spot = None
for y in range(2, N - h - 2):
    for x in range(2, N - w - 2):
        if not occ[x:x+w, y:y+h].any(): spot = (x, y); break
    if spot: break
if spot is None: raise RuntimeError('no free spot of %dx%d texels' % (w, h))
at = np.array(spot, float) / N + 2.0 / N
for f in L:
    for l in me.polygons[f].loop_indices:
        uv[l].uv = tuple((np.array(uv[l].uv[:]) - lo) * s + at)
# the right thumb takes the left's places corner for corner (stacked, as the rest of the layout)
for f, g in mir.items():
    place = {me.loops[l].vertex_index: uv[l].uv[:] for l in me.polygons[f].loop_indices}
    for l in me.polygons[g].loop_indices:
        uv[l].uv = place[mirror[me.loops[l].vertex_index]]
print('THUMB unwrapped %d faces a side, scale %.3f, at %s, box %.3f x %.3f of the sheet' % (len(L), s, tuple(np.round(at, 3)), size[0], size[1]))
# seams from the layout itself
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
for e in bmesh.from_edit_mesh(me).edges: e.seam = False
bpy.ops.uv.seams_from_islands(mark_seams=True)
bpy.ops.object.mode_set(mode='OBJECT')
print('SEAMS', sum(e.use_seam for e in me.edges))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
print('SAVED', out)
