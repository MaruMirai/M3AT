# collar_check.py's test in poses: rigcheck reference.py's matrices (every deforming bone, helpers as Blender's rig
# poses them), the neck's line posed with spine.005 and spine.006. Prints how often and how far skin is outside the
# collar, by vertex, for each garment file given (base shape).
#   blender -b --python anim_scripts/parka_cuff/collar_posed.py -- <chibi folder> <rigposes.txt> <garment file> ...
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import hide_edges as H
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]
C, posefile = a[0], a[1]
garments = a[2:a.index('--render')] if '--render' in a else a[2:]
names = [l.split()[1] for l in open(os.path.join(C, 'anim.txt')) if l.startswith('bone ')]
heads = np.array([[float(x) for x in l.split()[2:5]] for l in open(os.path.join(C, 'anim.txt')) if l.startswith('bone ')])
nb = len(names)
labels, mats, cur = [], [], None
for l in open(posefile):
    if l.startswith('pose '):
        if '#strained' in l: cur = None; continue
        cur = np.zeros((nb + 1, 3, 4)); cur[nb, :, :3] = np.eye(3); mats.append(cur); labels.append(l.split()[1])
    elif l.startswith('out ') and cur is not None:
        p = l.split(); cur[int(p[1])] = np.array([float(x) for x in p[2:]]).reshape(3, 4)
M = np.array(mats)
body = H.read_piece(os.path.join(C, 'skin.txt')); tris = np.array(body[1])
bw = H.weight_matrix(len(body[0]), body[2], nb)
bp = H.posed(bw, body[0], M)
i5, i6 = names.index('spine.005'), names.index('spine.006')
h5 = np.einsum('fij,j->fi', M[:, i5, :, :3], heads[i5]) + M[:, i5, :, 3]
h6 = np.einsum('fij,j->fi', M[:, i6, :, :3], heads[i6]) + M[:, i6, :, 3]
for path in garments:
    g = H.read_piece(path); gt = [tuple(int(x) for x in t) for t in g[1]]
    gl = open(path).read().split('\n')
    hidden = {int(x) for l in gl if l.startswith('hide ') for x in l.split()[1:]}
    drawn = sorted({int(v) for i in range(len(tris)) if i not in hidden for v in tris[i]})
    top = g[0][:, 1].max()
    cand = [v for v in drawn if heads[i5][1] - 0.12 < body[0][v][1] < top + 0.02]
    gw = H.weight_matrix(len(g[0]), g[2], nb)
    gp = H.posed(gw, g[0], M)
    worst = {}; poses_out = 0
    for f in range(len(M)):
        tree = BVHTree.FromPolygons(gp[f].tolist(), gt)
        ax = (h6[f] - h5[f]) / np.linalg.norm(h6[f] - h5[f])
        any_out = False
        for v in cand:
            p = bp[f][v]; o = h5[f] + ((p - h5[f]) @ ax) * ax
            d = p - o; L = np.linalg.norm(d)
            hit = tree.ray_cast(Vector(o), Vector(d / L), L)
            if hit[0] is not None and L - hit[3] > 0.002:
                any_out = True
                w = worst.setdefault(v, [0, 0.0, ''])
                w[0] += 1
                if L - hit[3] > w[1]: w[1], w[2] = L - hit[3], labels[f]
        poses_out += any_out
    print('== %s: skin outside the collar (>0.002) in %d of %d poses' % (os.path.basename(path), poses_out, len(M)))
    for v, (n, d, lab) in sorted(worst.items(), key=lambda t: -t[1][0])[:14]:
        print('   v%-4d %-12s y %.3f  in %4d poses, most %.3f (%s)' % (v, names[int(np.argmax(bw[v]))], body[0][v][1], n, d, lab))
# --render prefix label ...: those poses rendered (the last garment file), the skin outside the collar red.
if '--render' in sys.argv:
    import bpy
    r = sys.argv[sys.argv.index('--render') + 1:]
    prefix, want = r[0], r[1:]
    for lab in want:
        f = labels.index(lab)
        tree = BVHTree.FromPolygons(gp[f].tolist(), gt)
        ax = (h6[f] - h5[f]) / np.linalg.norm(h6[f] - h5[f])
        bad = set()
        for v in cand:
            p = bp[f][v]; o = h5[f] + ((p - h5[f]) @ ax) * ax; d = p - o; L = np.linalg.norm(d)
            hit = tree.ray_cast(Vector(o), Vector(d / L), L)
            if hit[0] is not None and L - hit[3] > 0.002: bad.add(v)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        drawn_t = [i for i in range(len(tris)) if i not in hidden]
        def mk(name, v, ff, mats):
            me = bpy.data.meshes.new(name); me.from_pydata([(p[0], -p[2], p[1]) for p in v], [], [list(map(int, t)) for t in ff]); me.update()
            for col in mats:
                m = bpy.data.materials.new(name); m.diffuse_color = col + (1,); me.materials.append(m)
            o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return me
        bme = mk('body', bp[f], [tris[i] for i in drawn_t], [(0.95, 0.75, 0.6), (1, 0, 0)])
        for k, i in enumerate(drawn_t):
            if any(int(v) in bad for v in tris[i]): bme.polygons[k].material_index = 1
        mk('coat', gp[f], gt, [(0.2, 0.55, 0.3)])
        sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.color_type = 'MATERIAL'
        sc.render.resolution_x = sc.render.resolution_y = 500
        cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
        cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.4
        c = (h5[f] + h6[f]) / 2; t = Vector((c[0], -c[2], c[1]))
        for k2, d in enumerate((Vector((0, -1, 0.3)), Vector((1, -0.4, 0.2)), Vector((-1, -0.4, 0.2)))):
            d.normalize(); cam.location = t - d * 3; cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = '%s_%s_%d.png' % (prefix, lab.replace('~', '-').replace('@', '_'), k2); bpy.ops.render.render(write_still=True)
