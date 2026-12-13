"""Blender: cut an eye hole each side of one of our heads, for the 3D face prototype
(dev_notes/anime_faces.md, "3D faces"). The hole is a generous ellipse in front projection
(wider and taller than any opening a pawn gets), at FA's eye places (eye line FACE_EYES head
heights over the chin, IPD 0.357 head heights). The cut is a boolean difference with an
elliptic prism; the faces the prism adds (the pocket's walls) are deleted, leaving the hole open.

Run: blender -b <file.blend> -P cut_eye_holes.py -- <object> <out.npz> [hole_w hole_h K]
Writes the holed head as export_head.py does, plus the frame (eye centres, IPD).
"""
import bpy, bmesh, sys, json
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
name, out = argv[0], argv[1]
HW = float(argv[2]) if len(argv) > 2 else 0.64   # hole width, IPD
HH = float(argv[3]) if len(argv) > 3 else 0.50   # hole height, IPD
K = int(argv[4]) if len(argv) > 4 else 16

src = bpy.data.objects[name]
ob = src.copy(); ob.data = src.data.copy(); bpy.context.scene.collection.objects.link(ob)
ob.modifiers.clear(); ob.parent = None; ob.matrix_world = src.matrix_world.copy()
if ob.data.shape_keys:
    ob.shape_key_clear()
me = ob.data
mw = np.array(ob.matrix_world)
co = np.array([mw[:3, :3] @ np.array(v.co) + mw[:3, 3] for v in me.vertices])
c = (co.min(0) + co.max(0)) / 2
front = co[(np.abs(co[:, 0]) < 0.3) & (co[:, 1] < c[1])]
chin = float(front[:, 2].min()); top = float(co[:, 2].max()); H = top - chin
eye_z = chin + 0.31 * H; ipd = 61 / 512 * 3.0 * H
print("FRAME chin", chin, "H", H, "eye_z", eye_z, "ipd", ipd)

# the cutters: elliptic prisms along y, from well in front to a third of the head deep
cutters = []
for side in (-1, 1):
    bm = bmesh.new()
    y0, y1 = co[:, 1].min() - 0.5 * ipd, co[:, 1].min() + 0.9 * ipd
    ring0, ring1 = [], []
    for k in range(K):
        a = 2 * np.pi * k / K
        x = side * ipd / 2 + HW / 2 * ipd * np.cos(a); z = eye_z + HH / 2 * ipd * np.sin(a)
        ring0.append(bm.verts.new((x, y0, z))); ring1.append(bm.verts.new((x, y1, z)))
    for k in range(K):
        bm.faces.new((ring0[k], ring0[(k + 1) % K], ring1[(k + 1) % K], ring1[k]))
    bm.faces.new(ring0[::-1]); bm.faces.new(ring1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    cm = bpy.data.meshes.new("cutter"); bm.to_mesh(cm)
    cut = bpy.data.objects.new("cutter", cm); bpy.context.scene.collection.objects.link(cut)
    mat = bpy.data.materials.new("CUT"); cm.materials.append(mat)
    cutters.append(cut)

# the head in world space, one material slot to tell its faces from the cutter's
me.transform(ob.matrix_world); ob.matrix_world.identity()
me.materials.clear(); me.materials.append(bpy.data.materials.new("SKIN"))
for cut in cutters:
    m = ob.modifiers.new("cut", "BOOLEAN"); m.operation = "DIFFERENCE"; m.solver = "EXACT"; m.object = cut
    m.material_mode = "TRANSFER"
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)
bm = bmesh.new(); bm.from_mesh(me)
skin_i = [i for i, s in enumerate(me.materials) if s and s.name.startswith("SKIN")][0]
dead = [f for f in bm.faces if f.material_index != skin_i]
bmesh.ops.delete(bm, geom=dead, context="FACES")
bmesh.ops.triangulate(bm, faces=bm.faces)
bm.verts.ensure_lookup_table()
V = np.array([v.co[:] for v in bm.verts], np.float32)
T = np.array([[v.index for v in f.verts] for f in bm.faces], np.int32)
# carry the original vertices' head weight? Not needed: the prototype poses nothing.
meta = {"frame": {"chin": chin, "H": H, "eye_z": eye_z, "ipd": ipd, "eyes": [[-ipd / 2, 0, eye_z], [ipd / 2, 0, eye_z]]},
        "hole": {"w": HW, "h": HH, "K": K}}
np.savez_compressed(out, co=V, tri=T, meta=np.frombuffer(json.dumps(meta).encode(), np.uint8))
print("WROTE", out, len(V), "verts", len(T), "tris")
