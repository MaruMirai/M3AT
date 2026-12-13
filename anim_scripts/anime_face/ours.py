"""Our own heads (Models/unused/v2bodyHead.blend's HeadFull_reshaped, the rig's Head) as a
study object, with the face frame
FA uses (export_frames.py: eye line at FACE_EYES head heights above the chin)."""
import numpy as np, json
from types import SimpleNamespace
INV = "../../previews/anime_faces_2026-12-12/inv/"

def load(name):
    f = "ours_rig.npz" if name == "Head" else "ours_full.npz"
    d = np.load(INV + f); meta = json.loads(bytes(d["meta"]))
    t = [m for m in meta["meshes"] if m["name"] == name][0]["tag"]
    co = d[t + "__co"].copy()  # ours face -Y in Blender too
    tri = d[t + "__tri"]
    if name == "Sculpt_reshaped":
        tri = tri[co[tri][:, :, 2].min(1) > 19.9]
    h = SimpleNamespace(co=co, tri=tri, mat=np.zeros(len(tri), int), uv=d[t + "__uv"][:len(tri)], tex=[None], w=None, name=name,
                        keys={m["keys"][i]: (d[f"{t}__k{i}_i"], d[f"{t}__k{i}_d"]) for m in meta["meshes"] if m["tag"] == t for i in range(len(m["keys"]))})
    v = np.unique(tri)
    h.lo, h.hi = co[v].min(0), co[v].max(0)
    return h
