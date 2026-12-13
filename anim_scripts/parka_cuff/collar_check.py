# Throat and nape skin outside the Parka's collar, per body shape at rest: a ray from the neck's line (spine.005's head to
# spine.006's, anim.txt's rest heads) out to each drawn skin point (garment hide/opens lines) meets the collar first.
# Nearest-triangle tests (measure.py) can't tell inside from out at the collar's roll. Prints each such point; with
# --render <prefix> also renders it with those triangles red.
#   blender -b --python anim_scripts/parka_cuff/collar_check.py -- <chibi folder> <garment file> [--render prefix]
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import hide_edges as H
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]
C, gpath = a[0], a[1]
SHAPES = ['base', 'Male', 'Female', 'Hulk', 'Fat', 'Thin', 'Pregnant']
def keys(path):
    out, cur = {}, None
    for l in open(path):
        w = l.split()
        if not w: continue
        if w[0] == 'key': cur = out.setdefault(w[1], {})
        elif w[0] == 'd' and cur is not None: cur[int(w[1])] = np.array([float(x) for x in w[2:5]])
        elif w[0] != 'd': cur = None
    return out
body = H.read_piece(os.path.join(C, 'skin.txt')); g = H.read_piece(gpath)
bk, gk = keys(os.path.join(C, 'skin.txt')), keys(gpath)
names = [l.split()[1] for l in open(os.path.join(C, 'anim.txt')) if l.startswith('bone ')]
heads = np.array([[float(x) for x in l.split()[2:5]] for l in open(os.path.join(C, 'anim.txt')) if l.startswith('bone ')])
n0, n1 = heads[names.index('spine.005')], heads[names.index('spine.006')]
gl = open(gpath).read().split('\n')
hidden = {int(x) for l in gl if l.startswith('hide ') for x in l.split()[1:]}
tris = np.array(body[1]); gt = [tuple(int(x) for x in t) for t in g[1]]
drawn_t = [i for i in range(len(tris)) if i not in hidden]
drawn = sorted({int(v) for i in drawn_t for v in tris[i]})
top = g[0][:, 1].max()
cand = [v for v in drawn if n0[1] - 0.12 < body[0][v][1] < top + 0.02]
ax = (n1 - n0) / np.linalg.norm(n1 - n0)
result = {}
for s in SHAPES:
    bv = body[0].copy(); gv = g[0].copy()
    if s != 'base':
        for i, d in bk.get(s, {}).items(): bv[i] += d
        for i, d in gk.get(s, {}).items(): gv[i] += d
    tree = BVHTree.FromPolygons(gv.tolist(), gt)
    out = {}
    for v in cand:
        p = bv[v]; o = n0 + ((p - n0) @ ax) * ax
        d = p - o; L = np.linalg.norm(d)
        if L < 1e-6: continue
        hit = tree.ray_cast(Vector(o), Vector(d / L), L)
        if hit[0] is not None:
            out[v] = L - hit[3]   # how far past the collar
    result[s] = out
    print('%-8s outside the collar: %s' % (s, ' '.join('v%d %.3f' % (v, x) for v, x in sorted(out.items(), key=lambda t: -t[1])) or 'none'))
if '--render' in a:
    import bpy
    prefix = a[a.index('--render') + 1]
    bad = set(result['base'])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    def mk(name, v, f, mats):
        me = bpy.data.meshes.new(name); me.from_pydata([(p[0], -p[2], p[1]) for p in v], [], [list(map(int, t)) for t in f]); me.update()
        for col in mats:
            m = bpy.data.materials.new(name); m.diffuse_color = col + (1,); me.materials.append(m)
        o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o, me
    _, bme = mk('body', body[0], [tris[i] for i in drawn_t], [(0.95, 0.75, 0.6), (1, 0, 0)])
    for k, i in enumerate(drawn_t):
        if any(int(v) in bad for v in tris[i]): bme.polygons[k].material_index = 1
    mk('coat', g[0], gt, [(0.2, 0.55, 0.3)])
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.color_type = 'MATERIAL'
    sc.render.resolution_x = sc.render.resolution_y = 600
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.26
    t = Vector(((n0[0] + n1[0]) / 2, -(n0[2] + n1[2]) / 2, (n0[1] + n1[1]) / 2))
    for label, d in (('front_low', Vector((0, -1, 0.5))), ('back_low', Vector((0, 1, 0.5))), ('side_low', Vector((1, 0, 0.5))), ('front', Vector((0, -1, -0.1)))):
        d.normalize(); cam.location = t - d * 3; cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = '%s_%s.png' % (prefix, label); bpy.ops.render.render(write_still=True)
