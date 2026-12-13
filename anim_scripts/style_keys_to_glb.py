# Writes a body style's keys (Humanoid and its corrections, Humanoid_Hulk...) from an export's garment files into the
# garments' own .glb files as shape keys, so each garment carries its own, to look at and edit in Blender; the export
# then takes a garment's own key over any it would fit (dev_notes/body_v2.md, Body styles, "Hard body armour's style keys").
#   blender -b --factory-startup --python anim_scripts/style_keys_to_glb.py -- <export folder> <garment .glb> ... [--style Humanoid] [--check]
# The export folder is one written with M3AT_STYLE_FIT=1 (export_v2.sh), whose garment_<Name>.txt hold the fitted keys.
# Each .glb is read, given the keys (a key by that name already there is replaced), and written back over itself with its
# armature and weights if it has them; it is read again after and checked (same vertices in the same places, same
# weights, the keys' moves as in the export). --check only reports. Back the files up first (they are in git).
import bpy, math, os, sys
from mathutils import Vector
from mathutils.kdtree import KDTree

SCALE = 23.6143   # rig units per cell (the figure's height, export_frames.FIGURE_HEIGHT over the rig's): game = (-x, z, -y) / SCALE
NEAR = 0.002      # rig units: a .glb vertex and a garment file's vertex this close are the same one

args = sys.argv[sys.argv.index('--') + 1:]
style = 'Humanoid'
if '--style' in args:
    style = args[args.index('--style') + 1]
    del args[args.index('--style'):args.index('--style') + 2]
check = '--check' in args
args = [a for a in args if a != '--check']
folder, glbs = args[0], args[1:]

def to_rig(x, y, z):
    return Vector((-SCALE * x, -SCALE * z, SCALE * y))

def read_garment(path):
    verts, keys, cur = [], {}, None
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == 'v':
            verts.append(to_rig(*map(float, p[1:4])))
        elif p[0] == 'key':
            cur = p[1]
            keys[cur] = {}
        elif p[0] == 'd' and cur:
            keys[cur][int(p[1])] = to_rig(*map(float, p[2:5]))
        else:
            cur = None
    return verts, keys

def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=True)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    if len(meshes) != 1:
        raise SystemExit('%s: %d meshes, one expected' % (path, len(meshes)))
    return meshes[0]

def state(o):
    """Each vertex's place (world), weights and shape keys' moves, to compare before and after."""
    m = o.matrix_world
    places = [m @ v.co for v in o.data.vertices]
    names = [g.name for g in o.vertex_groups]
    weights = [sorted((names[x.group], round(x.weight, 4)) for x in v.groups if x.weight > 0) for v in o.data.vertices]
    keys = {}
    if o.data.shape_keys:
        ref = o.data.shape_keys.reference_key
        m3 = m.to_3x3()
        for k in o.data.shape_keys.key_blocks:
            if k != ref:
                keys[k.name] = [m3 @ (k.data[i].co - ref.data[i].co) for i in range(len(o.data.vertices))]
    image = None
    for mat in o.data.materials:
        for n in (mat.node_tree.nodes if mat and mat.node_tree else []):
            if n.type == 'TEX_IMAGE' and n.image:
                image = tuple(n.image.size)
    props = {k: str(o[k]) for k in o.keys() if not k.startswith('_')}   # (custom properties: tint_mask, from_loops...)
    return places, weights, keys, image, props

failed = False
for path in glbs:
    name = os.path.splitext(os.path.basename(path))[0]
    name = name[:1].upper() + name[1:]   # as export_frames.import_garments names a one-mesh file's garment
    src = os.path.join(folder, 'garment_%s.txt' % name)
    if not os.path.exists(src):
        print('SKIP %s: no %s' % (path, src))
        continue
    g_verts, g_keys = read_garment(src)
    wanted = [k for k in g_keys if k == style or k.startswith(style + '_')]
    o = load(path)
    before = state(o)
    tree = KDTree(len(g_verts))
    for i, p in enumerate(g_verts):
        tree.insert(p, i)
    tree.balance()
    match, worst = [], 0.0
    for p in before[0]:
        _, j, dist = tree.find(p)
        match.append(j)
        worst = max(worst, dist)
    if worst > NEAR:
        print('FAIL %s: a vertex is %.4f from the export\'s nearest (another shape or scale?)' % (path, worst))
        failed = True
        continue
    print('MATCH %s: %d vertices onto %s (%d), within %.5f; keys %s' % (path, len(match), os.path.basename(src), len(g_verts), worst, ', '.join(wanted)))
    if check:
        continue
    m3i = o.matrix_world.to_3x3().inverted()
    if not o.data.shape_keys:
        o.shape_key_add(name='Basis', from_mix=False)
    blocks = o.data.shape_keys.key_blocks
    for k in wanted:
        if k in blocks:
            o.shape_key_remove(blocks[k])
        kb = o.shape_key_add(name=k, from_mix=False)
        ref = o.data.shape_keys.reference_key
        for i, j in enumerate(match):
            kb.data[i].co = ref.data[i].co + m3i @ g_keys[k].get(j, Vector())
        kb.value = 0.0
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_morph=True, export_morph_normal=False,
                              export_skins=True, export_all_influences=True, export_extras=True, export_apply=False, use_selection=False)
    # (export_all_influences: paint_cloth.py writes every bone influence, and the 4 kept by default changed the weights;
    # export_extras: the object's custom properties, tint_mask and from_loops, were dropped without it)
    o = load(path)
    after = state(o)
    moved = max((a - b).length for a, b in zip(after[0], before[0])) if len(after[0]) == len(before[0]) else float('inf')
    same_w = after[1] == before[1]
    key_err = 0.0
    for k in wanted:
        got = after[2].get(k)
        if got is None:
            key_err = float('inf')
            break
        key_err = max(key_err, max((got[i] - g_keys[k].get(j, Vector())).length for i, j in enumerate(match)))
    others = all(k in after[2] for k in before[2])
    ok = moved < 1e-4 and same_w and key_err < 1e-3 and others and after[3] == before[3] and after[4] == before[4]
    print('%s %s: vertices %d -> %d, moved at most %.6f, weights %s, keys within %.6f, image %s -> %s, properties %s'
          % ('WROTE' if ok else 'FAIL', path, len(before[0]), len(after[0]), moved, 'same' if same_w else 'CHANGED',
             key_err, before[3], after[3], 'same' if after[4] == before[4] else '%s -> %s' % (before[4], after[4])))
    failed = failed or not ok
if failed:
    raise SystemExit(1)
