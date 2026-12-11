# Renders the chest as the game shades it: area-weighted welded normals, IsoRim's model curve; plus zebra stripes.
#   blender -b <file.blend> --python shade.py -- <variant> <key> <outdir> [sculpt.blend]
import bpy, bmesh, sys, os, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]
VAR, KEY, OUT = a[0], a[1], a[2]
SCULPT = a[3] if len(a) > 3 else None
CENTRES = [72, 73, 74, 75, 211, 212, 213, 214]

def keyed(ob):
    me = ob.data
    P = np.array([v.co[:] for v in me.vertices])
    if me.shape_keys and KEY != 'Basis' and KEY in me.shape_keys.key_blocks:
        kb = me.shape_keys.key_blocks[KEY]
        P = P + (np.array([d.co[:] for d in kb.data]) - np.array([d.co[:] for d in me.shape_keys.key_blocks[0].data]))
    me.calc_loop_triangles()
    T = np.array([t.vertices[:] for t in me.loop_triangles])
    return P, T

def game_normals(P, T):
    N = np.zeros_like(P)
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    for k in range(3): np.add.at(N, T[:, k], f)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)

def pn_mid(p0, p1, n0, n1):
    # Cubic Hermite midpoint with tangents projected into each end's tangent plane (PN triangle edge).
    e = p1 - p0
    t0 = e - np.dot(e, n0) * n0; t1 = e - np.dot(e, n1) * n1
    return (p0 + p1) / 2 + (t0 - t1) / 8

body = bpy.data.objects['Body']
P, T = keyed(body)
if VAR in ('fair', 'dissolve'):
    nb = {}
    bm = bmesh.new(); bm.from_mesh(body.data); bm.verts.ensure_lookup_table()
    for c in CENTRES:
        v = bm.verts[c]
        # corners in ring order
        ring = []
        f0 = v.link_faces[0]
        faces = list(v.link_faces)
        # order corners by angle round the centre
        cs = [e.other_vert(v).index for e in v.link_edges]
        cen = P[cs].mean(0); n = game_normals(P, T)[c]
        u = P[cs[0]] - cen; u -= np.dot(u, n) * n; u /= np.linalg.norm(u); w = np.cross(n, u)
        cs.sort(key=lambda i: math.atan2(np.dot(P[i] - cen, w), np.dot(P[i] - cen, u)))
        nb[c] = cs
    N = game_normals(P, T)
    if VAR == 'fair':
        for c, cs in nb.items():
            m1 = pn_mid(P[cs[0]], P[cs[2]], N[cs[0]], N[cs[2]])
            m2 = pn_mid(P[cs[1]], P[cs[3]], N[cs[1]], N[cs[3]])
            print('FAIR', c, 'moved %.3f' % np.linalg.norm((m1 + m2) / 2 - P[c]))
            P[c] = (m1 + m2) / 2
    else:
        keep = [t for t in T.tolist() if not any(i in nb for i in t)]
        for c, cs in nb.items():
            # orientation from an old triangle with this centre
            old = [t for t in T.tolist() if c in t][0]
            n = N[c]
            best = None
            for d in (0, 1):
                a0, b0, c0, d0 = cs[d], cs[d + 1], cs[(d + 2) % 4], cs[(d + 3) % 4]
                mid = (P[a0] + P[c0]) / 2 - (P[b0] + P[d0]) / 2   # diagonal a-c above b-d: convex fold
                s = np.dot(mid, n)
                if best is None or s > best[0]: best = (s, [[a0, b0, c0], [a0, c0, d0]])
            for t in best[1]:
                tn = np.cross(P[t[1]] - P[t[0]], P[t[2]] - P[t[0]])
                if np.dot(tn, n) < 0: t = [t[0], t[2], t[1]]
                keep.append(t)
        T = np.array(keep)
N = game_normals(P, T)
if VAR in ('sculpt', 'target'):
    # nfix-style: the sculpt's normal near each vertex (area-weighted over a small disc) less the game's, at rest,
    # then added in the keyed shape, as SkinnedFigure.ShapePiece adds nfix.
    sb = bpy.data.libraries.load(SCULPT)
    with bpy.data.libraries.load(SCULPT) as (src, dst): dst.objects = ['Sculpt_reshaped']
    so = dst.objects[0]
    SP = np.array([v.co[:] for v in so.data.vertices]); so.data.calc_loop_triangles()
    ST = np.array([t.vertices[:] for t in so.data.loop_triangles])
    bvh = BVHTree.FromPolygons([Vector(p) for p in SP], ST.tolist())
    sf = np.cross(SP[ST[:, 1]] - SP[ST[:, 0]], SP[ST[:, 2]] - SP[ST[:, 0]])
    P0, T0 = keyed.__wrapped__(body) if hasattr(keyed, '__wrapped__') else (None, None)
    me = body.data
    R = np.array([v.co[:] for v in me.vertices])
    NR = game_normals(R, T)
    fix = np.zeros_like(R); dists = []
    for i, p in enumerate(R):
        hit = bvh.find_nearest_range(Vector(p), 0.35)
        hn = np.zeros(3)
        for (loc, nrm, idx, d) in hit:
            hn += sf[idx] * (1 - d / 0.35)
        near = bvh.find_nearest(Vector(p)); dists.append(near[3])
        if np.linalg.norm(hn) > 0 and np.dot(hn, NR[i]) > 0:
            fix[i] = hn / np.linalg.norm(hn) - NR[i]
    dists = np.array(dists)
    print('SCULPT dist mean %.3f p90 %.3f max %.3f' % (dists.mean(), np.percentile(dists, 90), dists.max()))
    fix *= np.clip(1 - (dists - 0.08) / 0.1, 0, 1)[:, None]   # faded out where the sculpt is another shape
    N = N + fix; N /= np.linalg.norm(N, axis=1, keepdims=True)
    if VAR == 'target':
        P, T = SP, ST; N = game_normals(SP, ST)

for o in list(bpy.data.objects):
    if o.name not in ('Head',): bpy.data.objects.remove(o)
def make(name, P, T, N=None):
    me = bpy.data.meshes.new(name); me.from_pydata(P.tolist(), [], T.tolist()); me.update()
    me.shade_smooth()
    if N is None: N = game_normals(P, T)
    me.normals_split_custom_set_from_vertices([Vector(n) for n in N])
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob
head = bpy.data.objects['Head']
HP, HT = keyed(head)
HP = np.array([(head.matrix_world @ Vector(p))[:] for p in HP])
bpy.data.objects.remove(head)
mb = make('B', P, T, N); mh = make('H', HP, HT) if VAR != 'target' else mb

sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE'
sc.render.resolution_x = sc.render.resolution_y = 520
sc.view_settings.view_transform = 'Standard'
sc.world = bpy.data.worlds.new('w'); sc.world.color = (0.35, 0.36, 0.38)
def mat(kind, L):
    m = bpy.data.materials.new(kind); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    g = nt.nodes.new('ShaderNodeNewGeometry'); dp = nt.nodes.new('ShaderNodeVectorMath'); dp.operation = 'DOT_PRODUCT'
    dp.inputs[1].default_value = L
    nt.links.new(g.outputs['Normal'], dp.inputs[0])
    em = nt.nodes.new('ShaderNodeEmission'); out = nt.nodes.new('ShaderNodeOutputMaterial')
    if kind in ('game', 'lambert', 'facet'):
        m1 = nt.nodes.new('ShaderNodeMath'); m1.operation = 'DIVIDE'; m1.inputs[1].default_value = max(0.2, L[2]) if kind in ('game', 'facet') else 1.0; m1.use_clamp = True
        nt.links.new(dp.outputs['Value'], m1.inputs[0])
        m2 = nt.nodes.new('ShaderNodeMath'); m2.operation = 'MULTIPLY_ADD'; m2.inputs[1].default_value = {'game': 0.5, 'lambert': 0.8, 'facet': 0.65}[kind]; m2.inputs[2].default_value = {'game': 0.5, 'lambert': 0.2, 'facet': 0.35}[kind]
        nt.links.new(m1.outputs[0], m2.inputs[0])
        rgb = nt.nodes.new('ShaderNodeMix'); rgb.data_type = 'RGBA'; rgb.blend_type = 'MULTIPLY'; rgb.inputs['Factor'].default_value = 1
        rgb.inputs['A'].default_value = (0.42, 0.52, 0.68, 1) if kind == 'facet' else (0.95, 0.75, 0.62, 1)
        cm = nt.nodes.new('ShaderNodeCombineColor')
        for k in range(3): nt.links.new(m2.outputs[0], cm.inputs[k])
        nt.links.new(cm.outputs[0], rgb.inputs['B'])
        nt.links.new(rgb.outputs['Result'], em.inputs['Color'])
    else:   # zebra: stripes of the light's angle, any kink in the normals bends them
        m1 = nt.nodes.new('ShaderNodeMath'); m1.operation = 'MULTIPLY'; m1.inputs[1].default_value = 9
        nt.links.new(dp.outputs['Value'], m1.inputs[0])
        m2 = nt.nodes.new('ShaderNodeMath'); m2.operation = 'PINGPONG'; m2.inputs[1].default_value = 1
        nt.links.new(m1.outputs[0], m2.inputs[0])
        m3 = nt.nodes.new('ShaderNodeMath'); m3.operation = 'GREATER_THAN'; m3.inputs[1].default_value = 0.5
        nt.links.new(m2.outputs[0], m3.inputs[0])
        m4 = nt.nodes.new('ShaderNodeMath'); m4.operation = 'MULTIPLY_ADD'; m4.inputs[1].default_value = 0.75; m4.inputs[2].default_value = 0.15
        nt.links.new(m3.outputs[0], m4.inputs[0])
        cm = nt.nodes.new('ShaderNodeCombineColor')
        for k in range(3): nt.links.new(m4.outputs[0], cm.inputs[k])
        nt.links.new(cm.outputs[0], em.inputs['Color'])
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    return m
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 6.4
sc.render.resolution_x = sc.render.resolution_y = 600
target = Vector((0, float(os.environ.get('TARGET_Y', -1.0)), float(os.environ.get('TARGET_Z', 16.4))))
KINDS = os.environ.get('KINDS', 'game,lambert,zebra,wire').split(',')
VIEWS_SEAT = {'back': (0, 1, 0.15), 'q34bL': (-0.7, 0.7, 0.2), 'sideL': (-1, 0.1, 0.1), 'q34bR': (0.7, 0.7, 0.2), 'highback': (0, 1, 0.9), 'lowback': (0, 1, -0.45), 'q34fL': (-0.7, -0.7, 0.2)}
VIEWS = {'high': (0, -1, 1.0), 'front': (0, -1, 0.15), 'q34L': (-0.7, -0.7, 0.3), 'sideL': (-1, -0.2, 0.15),
         'q34R': (0.7, -0.7, 0.3), 'sideR': (1, -0.2, 0.15), 'below': (0, -1, -0.55)}
if os.environ.get('VIEWSET') == 'seat': VIEWS = VIEWS_SEAT
os.makedirs(OUT, exist_ok=True)
# The wireframe: a copy of the body (and head) turned into thin struts along every edge, drawn dark over the shading.
wm = bpy.data.materials.new('wire'); wm.use_nodes = True; wnt = wm.node_tree; wnt.nodes.clear()
we = wnt.nodes.new('ShaderNodeEmission'); we.inputs['Color'].default_value = (0.08, 0.05, 0.04, 1)
wo = wnt.nodes.new('ShaderNodeOutputMaterial'); wnt.links.new(we.outputs[0], wo.inputs['Surface'])
wires = []
flat = bpy.data.objects.new('B_flat', bpy.data.meshes.new('B_flat')); sc.collection.objects.link(flat)
flat.data.from_pydata(P.tolist(), [], T.tolist()); flat.data.update(); flat.data.shade_flat(); flat.hide_render = True
for src in ({mb, mh} if mh is not mb else {mb}):
    w = bpy.data.objects.new(src.name + '_wire', src.data.copy()); sc.collection.objects.link(w)
    w.data.materials.clear(); w.data.materials.append(wm)
    mod = w.modifiers.new('wf', 'WIREFRAME'); mod.thickness = 0.022; mod.use_even_offset = True; mod.offset = 0.0
    w.hide_render = True; wires.append(w)
for vn, d in VIEWS.items():
    dv = Vector(d).normalized()
    cam.location = target + dv * 30
    cam.rotation_euler = (-dv).to_track_quat('-Z', 'Y').to_euler()
    q = cam.rotation_euler.to_quaternion()
    right, up = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0))
    Lv = (-0.75 * right + 0.5 * up + 0.45 * dv).normalized()   # raking from the camera's upper left, every view alike
    for kind in KINDS:
        for w in wires: w.hide_render = kind != 'wire'
        flat.hide_render = kind != 'facet'; mb.hide_render = kind == 'facet'
        m = mat('lambert' if kind == 'wire' else kind, Lv[:])
        if kind == 'facet': flat.data.materials.clear(); flat.data.materials.append(m)
        for ob in (mb, mh): ob.data.materials.clear(); ob.data.materials.append(m)
        sc.render.filepath = os.path.join(OUT, '%s_%s_%s_%s.png' % (VAR, KEY, kind, vn))
        bpy.ops.render.render(write_still=True)
