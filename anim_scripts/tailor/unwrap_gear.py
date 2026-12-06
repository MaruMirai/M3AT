"""Gives garments that the tailor can't paint as they are (no UVs, or a tiny palette strip) UVs of their own and a
starting image, into a copy: Models/garments is never touched.

    blender -b Models/v2body.blend --python anim_scripts/tailor/unwrap_gear.py -- <out folder> <garment.glb> [...]

The starting image holds each face's colour as the palette strip had it (so the coloured parts stay, and a design can
tell leather from steel by it), or the tailor's plain cloth grey (0.9) where the garment had no image, which also gets
the custom property tint: without an image it was drawn in the apparel's colour, made from stuff or not, and must go on
being. tailor.py --colour multiplies the painted tones into it. Glass (VISOR materials) is left as it was.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

SIZE = 1024
BASE = 0.90          # cloth.BASE
GROW = 8             # texels each colour is carried past its island

a = sys.argv[sys.argv.index('--') + 1:]
out_dir, files = a[0], a[1:]
os.makedirs(out_dir, exist_ok=True)


def pixels(image):
    w, h = image.size
    px = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(px)
    return px.reshape(h, w, 4)


def source_of(mat):
    """The material's Base Color: its image's pixels, or its plain colour."""
    if mat and mat.use_nodes:
        for nd in mat.node_tree.nodes:
            if nd.type == 'TEX_IMAGE' and nd.image:
                return pixels(nd.image), None
        for nd in mat.node_tree.nodes:
            if nd.type == 'BSDF_PRINCIPLED':
                c = np.array(nd.inputs['Base Color'].default_value[:3])
                return None, np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
    return None, np.full(3, BASE)


for path in files:
    name = os.path.splitext(os.path.basename(path))[0]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=True)
    new = set(bpy.data.objects) - before
    meshes = [o for o in new if o.type == 'MESH' and not o.name.startswith('Icosphere')]
    arms = [o for o in new if o.type == 'ARMATURE']
    if len(meshes) != 1:
        sys.exit('unwrap_gear.py: %s has %d meshes' % (name, len(meshes)))
    g = meshes[0]
    me = g.data
    had_uv = len(me.uv_layers) > 0 and any(m and m.use_nodes and any(n.type == 'TEX_IMAGE' and n.image for n in m.node_tree.nodes)
                                           for m in me.materials)
    glass = {i for i, m in enumerate(me.materials) if m and m.name.lower().split('.')[0] == 'visor'}
    sources = [source_of(m) for m in me.materials] or [(None, np.full(3, BASE))]

    # Each face's colour, read before anything is welded or unwrapped.
    attr = me.attributes.new('tailor_colour', 'FLOAT_VECTOR', 'FACE')
    old = me.uv_layers.active.data if had_uv else None
    for poly in me.polygons:
        img, flat = sources[min(poly.material_index, len(sources) - 1)]
        if not had_uv:
            col = np.full(3, BASE)
        elif img is None:
            col = flat
        else:
            uv = np.mean([tuple(old[l].uv) for l in poly.loop_indices], axis=0)
            h, w = img.shape[:2]
            col = img[int((uv[1] % 1.0) * h) % h, int((uv[0] % 1.0) * w) % w, :3]
        attr.data[poly.index].vector = tuple(float(v) for v in col)

    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(me)
    bm.free()
    me.update()
    bpy.ops.object.select_all(action='DESELECT')
    g.select_set(True)
    bpy.context.view_layer.objects.active = g
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name='UVMap')
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.012, area_weight=0.0, correct_aspect=False,
                             scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT')

    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data
    colours = me.attributes['tailor_colour'].data
    img = np.zeros((SIZE, SIZE, 3), np.float32)   # rows up, as Blender stores them
    have = np.zeros((SIZE, SIZE), bool)
    for t in me.loop_triangles:
        if t.material_index in glass:
            continue
        q = np.array([tuple(uvl[l].uv) for l in t.loops]) * SIZE
        lo = np.clip(np.floor(q.min(0)).astype(int) - 1, 0, SIZE - 1)
        hi = np.clip(np.ceil(q.max(0)).astype(int) + 1, 0, SIZE)
        xs, ys = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
        pts = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], 1)
        m = np.array([q[1] - q[0], q[2] - q[0]]).T
        if abs(np.linalg.det(m)) < 1e-9:
            continue
        w12 = np.linalg.solve(m, (pts - q[0]).T).T
        inside = (w12 >= -0.001).all(1) & (w12.sum(1) <= 1.001)
        x, y = xs.ravel()[inside], ys.ravel()[inside]
        img[y, x] = colours[t.polygon_index].vector
        have[y, x] = True
    for _ in range(GROW):
        acc = np.zeros_like(img)
        cnt = np.zeros((SIZE, SIZE), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = np.roll(np.roll(have, dy, 0), dx, 1) & (cnt == 0)   # one neighbour's colour, never a mix
            acc[n] = np.roll(np.roll(img, dy, 0), dx, 1)[n]
            cnt[n] = 1
        new_px = ~have & (cnt > 0)
        img[new_px] = acc[new_px]
        have |= new_px
    img[~have] = BASE
    me.attributes.remove(me.attributes['tailor_colour'])

    image = bpy.data.images.new(g.name + '_tailor', SIZE, SIZE, alpha=False)
    rgba = np.ones((SIZE, SIZE, 4), np.float32)
    rgba[..., :3] = img
    image.pixels.foreach_set(rgba.ravel())
    image.pack()
    mat = bpy.data.materials.new(g.name + '_tailor')
    mat.use_nodes = True
    tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
    tex.image = image
    mat.node_tree.links.new(tex.outputs['Color'], mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
    # The painted material first (the tailor reads the first), the glass after it.
    keep = [me.materials[i] for i in sorted(glass)]
    index = [1 + sorted(glass).index(p.material_index) if p.material_index in glass else 0 for p in me.polygons]
    me.materials.clear()
    me.materials.append(mat)
    for m in keep:
        me.materials.append(m)
    me.polygons.foreach_set('material_index', index)
    if not had_uv:
        g['tint'] = True
    bpy.ops.object.select_all(action='DESELECT')
    g.select_set(True)
    skinned = bool(arms) and any(m.type == 'ARMATURE' for m in g.modifiers)
    for arm in arms:
        arm.select_set(skinned)
    bpy.context.view_layer.objects.active = g
    keys = me.shape_keys is not None and len(me.shape_keys.key_blocks) > 1
    bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, name + '.glb'), use_selection=True, export_format='GLB',
                              export_extras=True, export_skins=skinned, export_morph=keys, export_morph_normal=False,
                              export_animations=False, export_apply=False)
    print('UNWRAP %s: %s, skinned %s, keys %s' % (name, 'palette colours' if had_uv else 'no image before', skinned, keys))
    for o in new:
        if o.name in bpy.data.objects:
            bpy.data.objects.remove(o)
