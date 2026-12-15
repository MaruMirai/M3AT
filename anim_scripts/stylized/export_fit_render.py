"""blender -b --python anim_scripts/stylized/export_fit_render.py -- <out.png> <view front|side> <mixes> <folder:label> ... -- garment ...

Renders garments on the Humanoid body at rest straight from exports' files (skin.txt, garment_*.txt, game space), one
row a folder, one column a mix (e.g. 'base,Female,Hulk+Female'), the body and garments mixed as the game mixes them
(armour_fit_check.py's mixes). For comparing a key change across exports without the game (2026-12-15)."""
import sys, os
import bpy
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
cut = argv.index('--')
head, names = argv[:cut], argv[cut + 1:]
OUTP, VIEW, MIXES = head[0], head[1], head[2].split(',')
FOLDERS = [h.rsplit(':', 1) for h in head[3:]]
STYLE = 'Humanoid'
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'armour_fit_check.py')).read()
exec(src[src.index('def read(path):'):src.index('MIXES = [')])


def mixof(s):
    keys = {k: 1.0 for k in s.split('+') if k != 'base'}
    return keys


def shaped(v, keys, mix):
    out = v.copy()
    for k, a in mix.items():
        for i, d in keys.get(k, {}).items():
            out[i] += a * d
    return out


for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
mat_b = bpy.data.materials.new('b'); mat_b.diffuse_color = (0.75, 0.62, 0.55, 1)
COLOURS = [(0.35, 0.45, 0.65, 1), (0.85, 0.55, 0.2, 1), (0.3, 0.65, 0.4, 1), (0.7, 0.35, 0.6, 1)]
mats_g = []
for k, col in enumerate(COLOURS):
    m_ = bpy.data.materials.new('g%d' % k); m_.diffuse_color = col; mats_g.append(m_)
# SHOULDERS=1: frame the upper body only (game heights 0.62-1.38 cells), one row a folder
UPPER = os.environ.get('SHOULDERS', '0') == '1'
SX, SY = 0.9, (0.8 if os.environ.get('SHOULDERS', '0') == '1' else 1.5)
for r, (folder, label) in enumerate(FOLDERS):
    bv, bf, bw, bk, _, styles = read(os.path.join(folder, 'skin.txt'))
    for c, ms in enumerate(MIXES):
        mix = mixof(ms)
        m = {STYLE: 1.0, 'ShrinkHead': styles.get(STYLE, 1.0)}
        for k, a in mix.items():
            m[k] = a; m[STYLE + '_' + k] = a
        parts = [(shaped(bv, bk, m), bf, mat_b)]
        for gi_, n in enumerate(names):
            gv, gf, _, gk, _, _ = read(os.path.join(folder, 'garment_%s.txt' % n))
            parts.append((shaped(gv, gk, m), gf, mats_g[gi_ % len(mats_g)]))
        for V, F, mat in parts:
            me = bpy.data.meshes.new('m')
            # game space (+y up, the face toward +z, z mirrored by the loader) to Blender's: (x, -z, y)
            me.from_pydata([(p[0], -p[2], p[1]) for p in V], [], [tuple(t) for t in F]); me.materials.append(mat)
            ob = bpy.data.objects.new('o', me); bpy.context.scene.collection.objects.link(ob)
            ob.location = (c * SX, 0, -r * SY)
            if VIEW == 'side':
                ob.rotation_euler = (0, 0, np.pi / 2); ob.location.x = c * SX
sc = bpy.context.scene
cam = bpy.data.cameras.new('c'); cam.type = 'ORTHO'; cam.ortho_scale = SX * len(MIXES)
co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
co.location = (SX * (len(MIXES) - 1) / 2, -10, (1.0 if UPPER else 0.68) - SY * (len(FOLDERS) - 1) / 2); co.rotation_euler = (np.pi / 2, 0, 0)
cam.ortho_scale = max(SX * len(MIXES), SY * len(FOLDERS) / 0.75 * 0.75)
if UPPER:
    # clip what lies below each row's window away from the next row: drop each part's vertices under 0.6 cells
    for ob in sc.objects:
        if ob.type == 'MESH':
            r_ = round(-ob.location.z / SY)
            bm_ = ob.data
            keep = [p.index for p in bm_.polygons if min(bm_.vertices[v].co.z for v in p.vertices) > 0.6]
            import bmesh
            b = bmesh.new(); b.from_mesh(bm_)
            b.faces.ensure_lookup_table()
            bmesh.ops.delete(b, geom=[f for f in b.faces if f.index not in set(keep)], context='FACES')
            b.to_mesh(bm_); b.free()
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
sc.display.shading.show_backface_culling = False
sc.render.resolution_x = 380 * len(MIXES); sc.render.resolution_y = int(380 * len(MIXES) * SY * len(FOLDERS) / cam.ortho_scale)
sc.render.filepath = OUTP; bpy.ops.render.render(write_still=True)
print('RENDERED', OUTP)
