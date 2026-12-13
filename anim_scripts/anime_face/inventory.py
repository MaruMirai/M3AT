"""Blender: import one FBX/VRM/blend and write a JSON inventory of its head and face.

Run: blender -b --factory-startup -P inventory.py -- <model file> <out.json>
What it records, per mesh: vertex/face counts, materials (with their image names), shape key
names, how many vertices the head bone (and the eye bones) carry, the bounds of those, and per
material how many faces sit on the head. Per armature: bones whose names suggest head, eyes,
jaw, tongue, lids, brows. Used to study how anime avatars build their faces
(dev_notes/anime_faces.md); nothing from these models is shipped.
"""
import bpy, sys, json, re, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
ext = os.path.splitext(src)[1].lower()
if ext == ".fbx":
    bpy.ops.import_scene.fbx(filepath=src, use_custom_normals=True)
elif ext in (".glb", ".gltf", ".vrm"):
    bpy.ops.import_scene.gltf(filepath=src)
elif ext == ".blend":
    bpy.ops.wm.open_mainfile(filepath=src)

HEADISH = re.compile(r"head|eye|jaw|tongue|lid|brow|face|ear|mouth|teeth|cheek|nose|lash", re.I)

def bone_is_head(name):
    n = name.lower()
    return n.endswith("head") or n in ("head", "j_bip_c_head") or re.search(r"(^|[_.\s])head($|[_.\s])", n) is not None

result = {"file": src, "armatures": [], "meshes": []}
for ob in bpy.data.objects:
    if ob.type == "ARMATURE":
        bones = [b.name for b in ob.data.bones]
        hb = [b for b in ob.data.bones if HEADISH.search(b.name)]
        result["armatures"].append({
            "name": ob.name, "bones": len(bones),
            "headish": [{"name": b.name, "parent": b.parent.name if b.parent else None,
                          "head": [round(v, 4) for v in (ob.matrix_world @ b.head_local)],
                          "tail": [round(v, 4) for v in (ob.matrix_world @ b.tail_local)]} for b in hb]})

for ob in bpy.data.objects:
    if ob.type != "MESH":
        continue
    me = ob.data
    mw = ob.matrix_world
    groups = {g.index: g.name for g in ob.vertex_groups}
    head_idx = {i for i, n in groups.items() if bone_is_head(n)}
    eye_idx = {i for i, n in groups.items() if re.search(r"eye", n, re.I)}
    head_v = []
    eye_v = []
    for v in me.vertices:
        hw = sum(g.weight for g in v.groups if g.group in head_idx)
        ew = sum(g.weight for g in v.groups if g.group in eye_idx)
        if hw > 0.5:
            head_v.append(v.index)
        if ew > 0.5:
            eye_v.append(v.index)
    hs = set(head_v)
    mats = []
    for i, slot in enumerate(ob.material_slots):
        m = slot.material
        imgs = []
        if m and m.use_nodes:
            imgs = sorted({n.image.name for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image})
        faces = [p for p in me.polygons if p.material_index == i]
        on_head = sum(1 for p in faces if all(vi in hs for vi in p.vertices))
        tris = sum(len(p.vertices) - 2 for p in faces)
        mats.append({"name": m.name if m else None, "images": imgs, "faces": len(faces), "tris": tris, "faces_on_head": on_head})

    def bounds(ix):
        if not ix:
            return None
        ps = [mw @ me.vertices[i].co for i in ix]
        lo = [min(p[k] for p in ps) for k in range(3)]
        hi = [max(p[k] for p in ps) for k in range(3)]
        return [[round(x, 4) for x in lo], [round(x, 4) for x in hi]]

    keys = [k.name for k in me.shape_keys.key_blocks] if me.shape_keys else []
    result["meshes"].append({
        "name": ob.name, "verts": len(me.vertices), "faces": len(me.polygons),
        "tris": sum(len(p.vertices) - 2 for p in me.polygons),
        "uv_layers": [u.name for u in me.uv_layers],
        "vertex_groups_headish": [n for n in groups.values() if HEADISH.search(n)],
        "head_verts": len(head_v), "head_bounds": bounds(head_v),
        "eye_verts": len(eye_v), "eye_bounds": bounds(eye_v),
        "materials": mats, "shape_keys": keys,
        "custom_normals": me.has_custom_normals if hasattr(me, "has_custom_normals") else None,
    })

json.dump(result, open(out, "w"), indent=1, ensure_ascii=False)
print("WROTE", out)
