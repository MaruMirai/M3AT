"""Makes a .blend to pose garments in with each way of weighting their hem points (hem_weights.py) side by side, pinned
included, all on the one rig and following the Body's shape key sliders.

  blender -b <loop_cut.py --blend's .blend> --python make_hem_blend.py -- <cut folder> <weights folder> <out.blend> garment ...

A collection for each way ("1 blended" ... "5 pinned"), each with the garments: turn one on at a time in the outliner.
Pinned can't be done by an Armature modifier, so each pinned garment is made from two hidden copies (collection "pinned
parts (leave hidden)"), one with each hem point at its body edge's first end and one at its second, each skinned as
usual; Geometry Nodes mix the two posed copies by each point's share of the way along, which is what the game's shader
would work out. Before saving, every garment is posed and checked against the sums in numpy."""
import bpy, colorsys, os, sys
import numpy as np
from mathutils import Matrix, Quaternion, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

cut, weights, out = (os.path.abspath(a) for a in sys.argv[sys.argv.index('--') + 1:][:3])
names = sys.argv[sys.argv.index('--') + 4:]
common.object_mode()
body = common.Body()
rig, me = body.rig, body.me
deform = [b.name for b in rig.data.bones if b.use_deform]
BW = np.zeros((len(me.vertices), len(deform)))
for i in range(len(me.vertices)):
    for b, w in body.weights(i).items():
        BW[i, deform.index(b)] = w
V = np.array([tuple(c) for c in body.co])
T = np.array(body.tris)
M3 = body.M.to_3x3()
ref = me.shape_keys.reference_key
keys = {k.name: np.array([tuple(M3 @ (a.co - b.co)) for a, b in zip(k.data, ref.data)])
        for k in me.shape_keys.key_blocks if k != ref}
for k in me.shape_keys.key_blocks:
    k.value = 1.0 if k == ref else 0.0


def normals(P):
    n = np.zeros_like(P)
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    for k in range(3):
        np.add.at(n, T[:, k], f)
    return n / (np.linalg.norm(n, axis=1)[:, None] + 1e-12)


class Places:
    def __init__(self, name):
        d = np.load(os.path.join(cut, name + '.places.npz'))
        self.idx, self.s, self.tris = d['idx'], d['share'], d['tris']
        self.off, self.extra = float(d['offset']) * d['ease'], d['extra']
        self.hem = (self.s > 1e-9).sum(1) > 1
        assert ((self.s > 1e-9).sum(1) <= 2).all(), name + ' has points on no edge'
        # A whole vertex's second end is itself.
        self.ends = self.idx[:, :2].copy()
        self.ends[~self.hem, 1] = self.ends[~self.hem, 0]
        self.t = np.where(self.hem, self.s[:, 1], 0.0)

    def at(self, key=None):
        """Each point's two ends' places, lifted as the point is, and the point's own."""
        P = V + keys[key] if key else V
        N = normals(P)
        A, B = (P[self.ends[:, c]] + N[self.ends[:, c]] * self.off[:, None] for c in (0, 1))
        n = N[self.ends[:, 0]] * (1 - self.t)[:, None] + N[self.ends[:, 1]] * self.t[:, None]
        n = n / np.linalg.norm(n, axis=1)[:, None] * self.extra[:, None]
        A, B = A + n, B + n
        return A, B, A * (1 - self.t)[:, None] + B * self.t[:, None]


def make(name, places, tris, W, collection, colour):
    """A mesh on the rig: places(key) gives its vertices (world), W its weights, its keys following the Body's."""
    Mi = body.M.inverted()
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(Mi @ Vector(p)) for p in places(None)], [], [tuple(int(x) for x in t) for t in tris])
    for p in mesh.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, mesh)
    collection.objects.link(o)
    o.parent = rig
    o.matrix_world = body.M.copy()
    o.color = colour
    for b in np.nonzero(W.max(0) > 1e-6)[0]:
        g = o.vertex_groups.new(name=deform[b])
        for i in np.nonzero(W[:, b] > 1e-6)[0]:
            g.add([int(i)], float(W[i, b]), 'REPLACE')
    o.shape_key_add(name='Basis', from_mix=False)
    for k in keys:
        sk = o.shape_key_add(name=k, from_mix=False)
        for i, p in enumerate(places(k)):
            sk.data[i].co = Mi @ Vector(p)
        d = sk.driver_add('value').driver
        d.type = 'AVERAGE'
        var = d.variables.new()
        var.type = 'SINGLE_PROP'
        var.targets[0].id_type = 'KEY'
        var.targets[0].id = me.shape_keys
        var.targets[0].data_path = 'key_blocks["%s"].value' % k
    o.modifiers.new('Armature', 'ARMATURE').object = rig
    return o


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def mix_nodes(a, b):
    """Geometry Nodes: each point where a's and b's posed points of its number are, mixed by its own pin_share."""
    t = bpy.data.node_groups.new('Pinned ' + a.name, 'GeometryNodeTree')
    t.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    t.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    n, link = t.nodes, t.links.new
    i, o = n.new('NodeGroupInput'), n.new('NodeGroupOutput')
    index, move = n.new('GeometryNodeInputIndex'), n.new('GeometryNodeSetPosition')
    position = n.new('GeometryNodeInputPosition')
    share = n.new('GeometryNodeInputNamedAttribute')
    share.data_type = 'FLOAT'
    share.inputs['Name'].default_value = 'pin_share'
    mix = n.new('ShaderNodeMix')
    mix.data_type = 'VECTOR'
    ins = [s for s in mix.inputs if s.type == 'VECTOR' and s.enabled]
    factor = next(s for s in mix.inputs if s.type == 'VALUE' and s.enabled)
    for k, ob in enumerate((a, b)):
        info, sample = n.new('GeometryNodeObjectInfo'), n.new('GeometryNodeSampleIndex')
        info.transform_space = 'RELATIVE'
        info.inputs['Object'].default_value = ob
        sample.data_type, sample.domain = 'FLOAT_VECTOR', 'POINT'
        link(info.outputs['Geometry'], sample.inputs['Geometry'])
        link(position.outputs['Position'], next(s for s in sample.inputs if s.name == 'Value' and s.enabled))
        link(index.outputs['Index'], sample.inputs['Index'])
        link(next(s for s in sample.outputs if s.enabled), ins[k])
    link(next(s for s in share.outputs if s.name == 'Attribute' and s.enabled), factor)
    link(next(s for s in mix.outputs if s.type == 'VECTOR' and s.enabled), move.inputs['Position'])
    link(i.outputs[0], move.inputs['Geometry'])
    link(move.outputs['Geometry'], o.inputs[0])
    return t


for o in list(bpy.data.objects):   # the cutter's own copies
    if 'from_loops' in o:
        bpy.data.objects.remove(o)
WAYS = ('1 blended', '2 cut-off end', '3 one bone', '4 fitted', '5 pinned')
cols = {w: collection(w) for w in WAYS}
parts = collection('pinned parts (leave hidden)')
made = []   # (object, places, way, weights)
for k, n in enumerate(names):
    p = Places(n)
    d = np.load(os.path.join(weights, n + '.hemw.npz'))
    assert [str(x) for x in d['deform']] == deform, 'the weights are for another rig'
    blended = BW[p.ends[:, 0]] * (1 - p.t)[:, None] + BW[p.ends[:, 1]] * p.t[:, None]
    inside = set(p.ends[~p.hem, 0].tolist())
    off = blended.copy()
    for i in np.nonzero(p.hem)[0]:
        a, b = p.ends[i]
        if (a in inside) != (b in inside):
            off[i] = BW[b if a in inside else a]
    colour = colorsys.hsv_to_rgb(0.58 + k * 0.137, 0.5, 0.9) + (1.0,)
    for way, W in zip(WAYS, (blended, off, d['single'], d['fitted'], blended)):
        o = make('%s %s' % (n, way[2:]), lambda key, p=p: p.at(key)[2], p.tris, W, cols[way], colour)
        if way == '5 pinned':
            ghosts = [make('%s pin %s' % (n, 'AB'[c]), lambda key, p=p, c=c: p.at(key)[c], p.tris, BW[p.ends[:, c]], parts, colour)
                      for c in (0, 1)]
            at = o.data.attributes.new('pin_share', 'FLOAT', 'POINT')
            at.data.foreach_set('value', p.t.astype(np.float32))
            o.modifiers.remove(o.modifiers['Armature'])
            o.modifiers.new('Pinned', 'NODES').node_group = mix_nodes(*ghosts)
        made.append((o, p, way, W))

# Posed and checked against the sums.
driven = {pb.name for pb in rig.pose.bones if pb.constraints}
for fc in (rig.animation_data.drivers if rig.animation_data else []):
    if fc.data_path.startswith('pose.bones["'):
        driven.add(fc.data_path.split('"')[1])
for pb in rig.pose.bones:
    if pb.name not in driven:
        pb.matrix_basis = Matrix.Identity(4)


def turn(bone, axis, degrees):
    pb = rig.pose.bones[bone]
    pb.rotation_mode = 'QUATERNION'
    R = pb.bone.matrix_local.to_3x3().inverted()
    pb.rotation_quaternion = Quaternion(R @ Vector(axis), np.radians(degrees))


def check(label, key):
    if key:
        me.shape_keys.key_blocks[key].value = 1.0
        me.shape_keys.update_tag()
    rig.update_tag()
    for _ in range(4):
        bpy.context.view_layer.update()
    K = np.array([np.array(rig.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted()) for n in deform])
    worst = {w: 0.0 for w in WAYS}

    def lbs(P, W):
        return np.einsum('vb,bij,vj->vi', W, K[:, :3, :], np.concatenate([P, np.ones((len(P), 1))], 1))
    dg = bpy.context.evaluated_depsgraph_get()
    for o, p, way, W in made:
        A, B, P = p.at(key)
        want = lbs(A, BW[p.ends[:, 0]]) * (1 - p.t)[:, None] + lbs(B, BW[p.ends[:, 1]]) * p.t[:, None] \
            if way == '5 pinned' else lbs(P, W / W.sum(1, keepdims=True))
        ev = o.evaluated_get(dg)
        m = ev.to_mesh()
        got = np.array([tuple(ev.matrix_world @ v.co) for v in m.vertices])
        ev.to_mesh_clear()
        worst[way] = max(worst[way], float(np.abs(got - want).max()))
    print('POSED %-22s %s' % (label, ', '.join('%s %.6f' % x for x in worst.items())))
    if key:
        me.shape_keys.key_blocks[key].value = 0.0


check('rest', None)
turn('forearm.L', (0, 0, 1), -120)
turn('thigh.L', (1, 0, 0), -90)
turn('shin.L', (1, 0, 0), 90)
turn('arm_aim.L' if 'arm_aim.L' in rig.pose.bones else 'upper_arm.L', (0, 0, 1), -40)
check('bent', None)
check('bent, Hulk', 'Hulk')
for pb in rig.pose.bones:
    if pb.name not in driven:
        pb.matrix_basis = Matrix.Identity(4)
for _ in range(3):
    bpy.context.view_layer.update()

body.obj.color = (0.88, 0.74, 0.65, 1.0)
layer = bpy.context.view_layer.layer_collection.children
for w in WAYS:
    layer[w].hide_viewport = w != '4 fitted'
layer['pinned parts (leave hidden)'].hide_viewport = True
for o, p, way, W in made:
    o.hide_set(False)
for o in bpy.data.objects:
    if o.name.split(' ')[0] in names[1:] and ' pin ' not in o.name:
        o.hide_set(True)   # only the first garment shown; the others by their eyes in the outliner (not hide_viewport,
                           # whose switch the outliner doesn't show by default: Maru saw them greyed with no way back)
for screen in bpy.data.screens:
    for area in screen.areas:
        for space in area.spaces:
            if space.type == 'VIEW_3D':
                space.shading.color_type = 'OBJECT'
bpy.context.view_layer.objects.active = rig
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
print('SAVED %s: %d garments, %d ways' % (out, len(names), len(WAYS)))
