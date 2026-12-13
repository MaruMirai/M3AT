"""slider_check.py TAG...: for each slider export, compare its Face mesh with A_base: topology (triangles
per material, UVs) the same?, how many vertices move, which materials (parts) they belong to, largest move."""
import sys, numpy as np
sys.path.insert(0, "/home/t/Programs/rimworld/M3AT/anim_scripts/anime_head")
from vrm_read import VRM
E = "/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports/"
bp, bt, buv, _ = VRM(E + "A_base.vrm").mesh("Face")
part = {}
for m, t in bt.items():
    for v in np.unique(t): part.setdefault(int(v), m)
for tag in sys.argv[1:]:
    p, t, uv, _ = VRM(E + tag + ".vrm").mesh("Face")
    same = p.shape == bp.shape and t.keys() == bt.keys() and all(np.array_equal(t[k], bt[k]) for k in t) and np.allclose(uv, buv)
    d = np.linalg.norm(p - bp, axis=1); mv = np.where(d > 1e-4)[0]
    parts = {}
    for v in mv: parts[part.get(int(v), "?")] = parts.get(part.get(int(v), "?"), 0) + 1
    short = {k.split("_")[3] if k.count("_") > 3 else k: n for k, n in parts.items()}
    c = bp[mv].mean(0) if len(mv) else np.zeros(3)
    print(f"{tag}: topology {'same' if same else 'DIFFERENT'}, {len(mv)} verts move, max {d.max()*1000:.2f} mm, centre {np.round(c,3)}, parts {short}")
