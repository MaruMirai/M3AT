"""Garments put on the realistic body by the exporter's own rule, less its hanging and filling: each vertex takes the key's
moves of the body triangle nearest it at rest, then is put back out to its gap if that took it under the skin (write_garment's fitted).
Run in Blender:  blender -b --factory-startup --python garments.py -- <folder of .glb> <out.npz> Name ..."""
import bpy, sys, os, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
a = sys.argv[sys.argv.index('--') + 1:]; folder, out, names = a[0], a[1], a[2:]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); D = os.path.join(ROOT, 'Models/unused/realistic_6heads_data')
d = np.load(os.path.join(D, 'base.npz')); r = np.load(os.path.join(D, 'realistic.npz')); V, T, P = d['V'], d['T'], r['P']
own = np.load(os.path.join(D, 'realistic_own.npz'))
targets = {'Realistic': P, 'Fat': P + own['Fat'], 'Hulk': P + own['Hulk'], 'Female': P + d['key_Female']}
rest = [Vector(v) for v in V]; tris = [tuple(map(int, t)) for t in T]; tree = BVHTree.FromPolygons(rest, tris); J = {}
for n in names:
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    bpy.ops.import_scene.gltf(filepath=os.path.join(folder, n + '.glb'))
    bpy.context.view_layer.update()
    o = max((o for o in bpy.data.objects if o.type == 'MESH'), key=lambda o: len(o.data.vertices)); me = o.data; me.calc_loop_triangles()
    sk = me.shape_keys; co = [k.co for k in sk.reference_key.data] if sk else [v.co for v in me.vertices]
    G = [o.matrix_world @ c for c in co]; hit = [tree.find_nearest(p) for p in G]
    print('GARMENT', n, len(G), 'middle gap %.3f, most %.3f' % (np.median([h[3] for h in hit]), max(h[3] for h in hit)))
    J[n + '__rest'] = np.array([tuple(p) for p in G]); J[n + '__T'] = np.array([tuple(t.vertices) for t in me.loop_triangles])
    for key, X in targets.items():
        Y = [Vector(v) for v in X]; t2 = BVHTree.FromPolygons(Y, tris); res = []
        for p, (loc, _, ti, gap) in zip(G, hit):
            A = [rest[i] for i in tris[ti]]; B = [Y[i] for i in tris[ti]]
            q = p + barycentric_transform(loc, *A, *B) - loc
            l2, _, tj, _ = t2.find_nearest(q); x, y, z = (Y[i] for i in tris[tj]); nn = (y - x).cross(z - x).normalized()
            if nn.dot(q - l2) < 0: q = l2 + nn * gap   # only what went under the skin, as the exporter does
            res.append(tuple(q))
        J[n + '__' + key] = np.array(res)
np.savez(out, **J)
