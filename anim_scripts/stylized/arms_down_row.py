"""(2026-12-15, shoulder trials; scratch tool kept for re-use: COLS is the mix list.) One row of figures with the arms lowered until they just touch the body's sides. Per mix: the rig's bones moved to
the mix as the game moves them (the style's own joint moves, every other key by export_rig's anchor), the keys set,
the upper arms turned down about the forward axis by bisection until the arm's nearest point is GAP from the trunk.
argv: out.png chibi|hum"""
import bpy, numpy as np, sys, json
from mathutils import Matrix, Vector
argv = sys.argv[sys.argv.index('--') + 1:]; OUTP = argv[0]; CHIBI = argv[1] == 'chibi'
COLS = [('Female', {'Female': 1}), ('Thin F', {'Thin': 1, 'Female': 1}), ('Fat F', {'Fat': 1, 'Female': 1}),
        ('Hulk F', {'Hulk': 1, 'Female': 1}), ('Pregnant', {'Female': 1, 'Pregnant': 1}), ('Male (ref)', {'Male': 1})]
GAP = 0.04
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
sc = bpy.context.scene
body, head, rig = bpy.data.objects['Body'], bpy.data.objects['Head'], bpy.data.objects['metarig']
kbs = body.data.shape_keys.key_blocks; hkb = head.data.shape_keys.key_blocks
M = np.array(body.matrix_world)
B = np.array([tuple(p.co) for p in kbs[0].data]); BW = B @ M[:3, :3].T + M[:3, 3]
D = {kb.name: (np.array([tuple(p.co) for p in kb.data]) - B) @ M[:3, :3].T for kb in kbs}
style = json.loads(bpy.data.texts['M3AT body styles (json)'].as_string())['Humanoid']['moves']
gi = {g.index: g.name for g in body.vertex_groups}
deform = set(b.name for b in rig.data.bones if b.use_deform)
armw = np.zeros(len(B)); tot = np.zeros(len(B))
for v in body.data.vertices:
    for g in v.groups:
        n = gi[g.group]
        if n in deform:
            tot[v.index] += g.weight
            if n.startswith(('upper_arm', 'forearm', 'hand', 'thumb', 'arm_', 'fore_', 'wrist', 'elbow')): armw[v.index] += g.weight
armw /= np.maximum(tot, 1e-9)
ARM = armw > 0.9; TRUNK = (armw < 0.05) & (BW[:, 2] > 9)

def anchor_w(p):
    d = np.linalg.norm(BW - p, axis=1); near = np.argsort(d)[:16]
    w0 = 1.0 / (d[near] ** 2 + 1e-6); w0 /= w0.sum()
    cs = np.c_[BW[near], np.ones(16)]
    try:
        w = w0 + cs @ np.linalg.solve(cs.T @ cs, np.r_[p, 1.0] - cs.T @ w0)
        if abs(w.sum() - 1) < 1e-6 and np.abs(w).max() < 3: return near, w
    except np.linalg.LinAlgError: pass
    return near, w0

bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
for e in rig.data.edit_bones: e.use_connect = False
rest = {e.name: (e.head.copy(), e.tail.copy(), e.roll) for e in rig.data.edit_bones}
bpy.ops.object.mode_set(mode='OBJECT')
anchors = {n: anchor_w(np.array(h)) for n, (h, t, r) in rest.items()}

def place(keys):
    mv = {}
    for n in rest:
        m = np.zeros(3)
        for k, val in keys.items():
            if k == 'Humanoid':
                m += val * np.array(style[n]) if n in style else 0
            else:
                near, w = anchors[n]; m += val * (D[k][near] * w[:, None]).sum(0)
        mv[n] = Vector(m)
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
    for e in rig.data.edit_bones:
        h, t, r = rest[e.name]; e.head = h + mv[e.name]; e.tail = t + mv[e.name]; e.roll = r
    bpy.ops.object.mode_set(mode='OBJECT')

def turn(angle):
    for s, sg in (('L', 1), ('R', -1)):
        pb = rig.pose.bones['arm_aim.' + s]; pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = (1, 0, 0, 0)
        bpy.context.view_layer.update()
        h = rig.matrix_world @ pb.head
        R = Matrix.Translation(h) @ Matrix.Rotation(sg * angle, 4, 'Y') @ Matrix.Translation(-h)
        pb.matrix = rig.matrix_world.inverted() @ R @ rig.matrix_world @ pb.matrix
    bpy.context.view_layer.update()

def evaluated(o):
    dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); me = e.to_mesh()
    V = np.array([tuple(e.matrix_world @ v.co) for v in me.vertices]); e.to_mesh_clear(); return V

LEFT = BW[:, 0] > 0
# only the arm from the elbow out counts as touching: a fleshy upper arm (Fat, Hulk) already presses the chest by the
# armpit at rest. Along the upper arm from the shoulder joint (rest), past 2.2 of its 3.08.
_ua = np.array(rig.data.bones['upper_arm.L'].head_local); _fa = np.array(rig.data.bones['forearm.L'].head_local)
_dir = (_fa - _ua) / np.linalg.norm(_fa - _ua)
ARM = ARM & (((np.c_[np.abs(BW[:, 0]), BW[:, 1:]] - _ua) @ _dir) > 2.2)

def gap(V):
    """how far the left arm's innermost point is outside the trunk's side at its own height and depth (negative: inside)"""
    A = V[ARM & LEFT]; T = V[TRUNK & LEFT & (BW[:, 2] > 9)]
    best = 9.0
    for p in A:
        s = (np.abs(T[:, 2] - p[2]) < 0.35) & (np.abs(T[:, 1] - p[1]) < 1.2)
        if s.any():
            best = min(best, p[0] - T[s, 0].max())
    return best

for ob in sc.objects: ob.hide_render = True
SX = 13
for c, (t, keys) in enumerate(COLS):
    mix = dict(keys)
    if not CHIBI:
        mix['Humanoid'] = 1
        for k in keys:
            if 'Humanoid_' + k in kbs: mix['Humanoid_' + k] = 1
    for kb in kbs: kb.value = mix.get(kb.name, 0.0)
    for kb in hkb: kb.value = 0.0
    if not CHIBI: hkb['Humanoid'].value = 1; hkb['ShrinkHead'].value = 1
    place(mix)
    lo, hi = 0.0, np.radians(80)
    for _ in range(14):
        mid = (lo + hi) / 2; turn(mid)
        if gap(evaluated(body)) > GAP: lo = mid
        else: hi = mid
    turn(lo); print('POSE %-10s down %.1f deg, gap %.3f' % (t, np.degrees(lo), gap(evaluated(body))))
    for src in (body, head):
        dg = bpy.context.evaluated_depsgraph_get(); e = src.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(e); ob = bpy.data.objects.new(t + src.name, me); sc.collection.objects.link(ob)
        ob.matrix_world = src.matrix_world.copy(); ob.location.x += (c + 1) * SX; ob.hide_render = False
cam = bpy.data.cameras.new('c'); cam.type = 'ORTHO'; cam.ortho_scale = SX * len(COLS)
co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
co.location = (SX + SX * (len(COLS) - 1) / 2, -80, 14.8); co.rotation_euler = (np.pi / 2, 0, 0)
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'
sc.render.resolution_x = 300 * len(COLS); sc.render.resolution_y = int(300 * len(COLS) * 32 / cam.ortho_scale)
sc.render.filepath = OUTP; bpy.ops.render.render(write_still=True)
