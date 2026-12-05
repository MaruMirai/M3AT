"""Renders garments on the body at rest, from the front, three-quarters, the side and the back, for comparing images.

    blender -b Models/v2body.blend --python anim_scripts/tailor/render.py -- <out prefix> [--px 420] [--z low high]
        <garment.glb>[=<image.png>][@r,g,b] ...  [--row] <garment ...> ...

--look <name> x y z yaw pitch size (any number of them, in place of the four views): an orthographic close-up
size units across, square, aimed at (x, y, z) from yaw degrees round (0 the front, 90 the figure's left, -90 its
right, 180 the back) and pitch degrees up (90 straight down), for looking at a detail such as where a collar runs
over the shoulder.

Each --row starts a new row of views (the first is implied). A garment's own image is used unless =image is given; @r,g,b
(0..1) is the apparel's colour, multiplied in as the game does (default a light grey-blue). Writes <prefix>_<row>.png
per row (four views side by side); tailor/sheet.py lays rows out with labels. Workbench with studio light, so fast.
"""
import bpy, sys, math, os
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
prefix = a[0]
px, zlo, zhi = 420, None, None
rows, cur = [], []
looks = []
i = 1
while i < len(a):
    if a[i] == '--look':
        looks.append((a[i + 1],) + tuple(float(v) for v in a[i + 2:i + 8])); i += 8
    elif a[i] == '--px':
        px = int(a[i + 1]); i += 2
    elif a[i] == '--z':
        zlo, zhi = float(a[i + 1]), float(a[i + 2]); i += 3
    elif a[i] == '--row':
        if cur:
            rows.append(cur)
        cur = []; i += 1
    else:
        cur.append(a[i]); i += 1
if cur:
    rows.append(cur)

for o in bpy.data.objects:
    if o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode='OBJECT')
# TAILOR_NOBODY=1: the garments alone (for lifting a decal off a garment's image); TAILOR_ALPHA=1: a transparent
# background; TAILOR_OUTLINE=0: no silhouette outline.
keep = set() if os.environ.get('TAILOR_NOBODY') == '1' else {'Body', 'Head'}
if os.environ.get('TAILOR_NOHEAD') == '1':   # TAILOR_NOHEAD=1: no head, for looking down at the shoulders
    keep.discard('Head')
for o in bpy.data.objects:
    o.hide_render = o.name not in keep and o.type == 'MESH'
for k in ('Body', 'Head'):
    if k not in keep:
        bpy.data.objects[k].hide_render = True
rig = bpy.data.objects['metarig']
rig.data.pose_position = 'REST'
for k in ('Body', 'Head'):
    o = bpy.data.objects[k]
    if o.data.shape_keys:
        for kb in o.data.shape_keys.key_blocks[1:]:
            kb.value = 0
skin = bpy.data.materials.new('skin_preview')
skin.diffuse_color = (0.93, 0.76, 0.64, 1)
for k in ('Body', 'Head'):
    o = bpy.data.objects[k]
    o.data.materials.clear()
    o.data.materials.append(skin)
    o.color = (0.93, 0.76, 0.64, 1)

sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = os.environ.get('TAILOR_LIGHT', 'STUDIO')
sh.color_type = 'TEXTURE'
sh.show_object_outline = os.environ.get('TAILOR_OUTLINE', '1') != '0'
sh.object_outline_color = (0.1, 0.1, 0.1)
sh.show_cavity = False
sc.render.resolution_x = px
sc.render.resolution_y = (px if looks else int(px * 1.5) if zlo is None else int(px * min(2.0, (zhi - zlo) / 14.0)))
sc.render.film_transparent = os.environ.get('TAILOR_ALPHA') == '1'
sc.world.color = (1, 1, 1) if sc.world else None
sc.display.render_aa = '8'
sc.view_settings.view_transform = 'Standard'

camera = bpy.data.cameras.new('c')
camera.type = 'ORTHO'
cam = bpy.data.objects.new('c', camera)
sc.collection.objects.link(cam)
sc.camera = cam


def load(spec):
    tint = (0.78, 0.82, 0.9)
    if '@' in spec:
        spec, t = spec.split('@')
        tint = tuple(float(x) for x in t.split(','))
    image = None
    if '=' in spec:
        spec, image = spec.split('=')
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=spec, disable_bone_shape=True)
    new = set(bpy.data.objects) - before
    meshes = [o for o in new if o.type == 'MESH']
    for o in new:
        if o.type == 'ARMATURE':
            o.hide_render = True
    for o in meshes:
        for m in list(o.modifiers):
            if m.type == 'ARMATURE':
                o.modifiers.remove(m)
        if o.data.shape_keys:
            for kb in o.data.shape_keys.key_blocks[1:]:
                kb.value = 0
        # The image, multiplied by the tint (the game's apparel colour), as the texture Workbench shows.
        src = None
        for mat in o.data.materials:
            if mat and mat.use_nodes:
                for nd in mat.node_tree.nodes:
                    if nd.type == 'TEX_IMAGE' and nd.image:
                        src = nd.image
        img = bpy.data.images.load(os.path.abspath(image)) if image else src
        if img is None:
            img = bpy.data.images.new('blank', 4, 4)
            img.pixels.foreach_set(np.ones(64, np.float32))
        w, h = img.size
        pix = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(pix)
        pix = pix.reshape(-1, 4)
        pix[:, :3] *= np.array(tint, np.float32)
        tinted = bpy.data.images.new(o.name + '_tinted', w, h)
        tinted.pixels.foreach_set(pix.ravel())
        mat = bpy.data.materials.new(o.name + '_preview')
        mat.use_nodes = True
        nt = mat.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = tinted
        nt.links.new(tex.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
        o.data.materials.clear()
        o.data.materials.append(mat)
    return list(new)


VIEWS = (('front', 0), ('three', 35), ('side', 90), ('back', 180))
for ri, row in enumerate(rows):
    objs = []
    for spec in row:
        objs += load(spec)
    lo, hi = (0.0, 22.5) if zlo is None else (zlo, zhi)
    mid = Vector((0, 0, (lo + hi) / 2))
    camera.ortho_scale = (hi - lo) * max(1.0, sc.render.resolution_x / sc.render.resolution_y)
    files = []
    for name, x, y, z, yaw, pitch, size in looks:
        yw, pt = math.radians(yaw), math.radians(pitch)
        d = Vector((math.sin(yw) * math.cos(pt), -math.cos(yw) * math.cos(pt), math.sin(pt)))
        target = Vector((x, y, z))
        cam.location = target + d * 60
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        camera.ortho_scale = size
        sc.render.filepath = '%s_%d_%s.png' % (prefix, ri, name)
        bpy.ops.render.render(write_still=True)
        files.append(sc.render.filepath)
    for view, angle in (() if looks else VIEWS):
        r = math.radians(angle)
        cam.location = mid + Vector((math.sin(r), -math.cos(r), 0)) * 60
        cam.rotation_euler = (math.pi / 2, 0, r)
        sc.render.filepath = '%s_%d_%s.png' % (prefix, ri, view)
        bpy.ops.render.render(write_still=True)
        files.append(sc.render.filepath)
    for o in objs:
        bpy.data.objects.remove(o)
    print('RENDERED row %d: %s' % (ri, ' '.join(files)))
