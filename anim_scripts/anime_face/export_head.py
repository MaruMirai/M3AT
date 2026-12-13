"""Blender: export an avatar's head meshes for offline study (dev_notes/anime_faces.md).

Run: blender -b --factory-startup -P export_head.py -- <model> <out.npz> [mesh names, comma separated]
Writes, per chosen mesh (default: meshes with faces on the head bone): world vertices at rest,
triangles, each triangle's material, the first UV layer per triangle corner, per-vertex weights on
Head / LeftEye / RightEye, every shape key's moved vertices (sparse), and the materials' image
files, found again by name in the model's folder when the FBX's paths don't load. Also the eye
bones' heads. The npz stays in previews/ (licensed models: study only, never shipped).
"""
import bpy, sys, os, re, json
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
pick = argv[2].split(",") if len(argv) > 2 and argv[2] else None
root = os.path.dirname(src)
while os.path.basename(os.path.dirname(root)) != "Model" and len(root) > 5:
    root = os.path.dirname(root)

bpy.ops.wm.read_factory_settings(use_empty=True)
ext = os.path.splitext(src)[1].lower()
if ext == ".fbx":
    bpy.ops.import_scene.fbx(filepath=src, use_custom_normals=True)
elif ext in (".glb", ".gltf", ".vrm"):
    bpy.ops.import_scene.gltf(filepath=src)
else:
    bpy.ops.wm.open_mainfile(filepath=src)

pngs = {}
for dp, dn, fn in os.walk(root):
    for f in fn:
        if f.lower().endswith((".png", ".tga", ".jpg")):
            pngs.setdefault(f.lower(), os.path.join(dp, f))

def image_file(img):
    p = bpy.path.abspath(img.filepath)
    if p and os.path.exists(p):
        return p
    base = os.path.basename(p.replace("\\", "/")).lower()
    return pngs.get(base, "")

def isheadgroup(n):
    return re.search(r"(^|[_.\s])head($|[_.\s])", n.lower()) is not None or n.lower() == "head"

data = {}
meta = {"meshes": [], "eyes": {}}
arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
if arm:
    for b in arm.data.bones:
        if re.fullmatch(r"(Left|Right)Eye|(Left|Right)_Eye|Head", b.name):
            meta["eyes"][b.name] = list(arm.matrix_world @ b.head_local)

for ob in bpy.data.objects:
    if ob.type != "MESH":
        continue
    me = ob.data
    gi = {g.index: g.name for g in ob.vertex_groups}
    hidx = {i for i, n in gi.items() if isheadgroup(n)}
    lidx = {i for i, n in gi.items() if re.fullmatch(r"left_?eye", n, re.I)}
    ridx = {i for i, n in gi.items() if re.fullmatch(r"right_?eye", n, re.I)}
    W = np.zeros((len(me.vertices), 3), np.float32)
    for v in me.vertices:
        for g in v.groups:
            if g.group in hidx: W[v.index, 0] += g.weight
            if g.group in lidx: W[v.index, 1] += g.weight
            if g.group in ridx: W[v.index, 2] += g.weight
    if pick:
        if ob.name not in pick:
            continue
    else:
        if (W[:, 0] > 0.5).sum() < 50:
            continue
    mw = np.array(ob.matrix_world, np.float32)
    co = np.array([v.co for v in me.vertices], np.float32)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    me.calc_loop_triangles()
    tri = np.array([t.vertices for t in me.loop_triangles], np.int32)
    tloops = np.array([t.loops for t in me.loop_triangles], np.int32)
    tmat = np.array([t.material_index for t in me.loop_triangles], np.int16)
    uv = np.zeros((len(tri), 3, 2), np.float32)
    if me.uv_layers:
        luv = np.array([d.uv for d in me.uv_layers[0].data], np.float32)
        uv = luv[tloops]
    tag = re.sub(r"[^A-Za-z0-9_]", "_", ob.name)
    data[tag + "__co"] = co
    data[tag + "__tri"] = tri
    data[tag + "__mat"] = tmat
    data[tag + "__uv"] = uv
    data[tag + "__w"] = W
    keys = []
    if me.shape_keys:
        basis = np.array([v.co for v in me.shape_keys.key_blocks[0].data], np.float32)
        for k in me.shape_keys.key_blocks[1:]:
            kc = np.array([v.co for v in k.data], np.float32)
            d = (kc - basis) @ mw[:3, :3].T
            moved = np.nonzero(np.abs(d).max(1) > 1e-6)[0]
            if len(moved) == 0:
                continue
            ki = len(keys)
            keys.append(k.name)
            data[f"{tag}__k{ki}_i"] = moved.astype(np.int32)
            data[f"{tag}__k{ki}_d"] = d[moved].astype(np.float32)
    mats = []
    for s in ob.material_slots:
        m = s.material
        imgs = []
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    links = [l.to_socket.name for l in n.outputs[0].links] + [l.to_socket.name + "(a)" for l in n.outputs[1].links]
                    imgs.append({"name": n.image.name, "file": image_file(n.image), "to": links,
                                 "packed": n.image.packed_file is not None, "size": list(n.image.size)})
        mats.append({"name": m.name if m else "", "images": imgs, "blend": getattr(m, "blend_method", "") if m else ""})
    meta["meshes"].append({"name": ob.name, "tag": tag, "keys": keys, "materials": mats})

data["meta"] = np.frombuffer(json.dumps(meta, ensure_ascii=False).encode(), np.uint8)
np.savez_compressed(out, **data)
print("WROTE", out, [m["name"] for m in meta["meshes"]])
