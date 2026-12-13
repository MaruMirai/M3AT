"""Wireframe views of a generated head's OBJ (gen_head.py), by the study renderer."""
import sys, numpy as np
sys.path.insert(0, "../anime_face")
import study
from types import SimpleNamespace
D = "../../previews/anime_faces_2026-12-12/heads/"
tag = sys.argv[1]
V, F, obj = [], [], []
cur = None
for line in open(D + tag + ".obj"):
    if line.startswith("o "): cur = line.split()[1]
    elif line.startswith("v "): V.append([float(x) for x in line.split()[1:4]])
    elif line.startswith("f "):
        idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
        for k in range(1, len(idx) - 1): F.append((idx[0], idx[k], idx[k + 1])); obj.append(cur)
co = np.array(V); tri = np.array(F); obj = np.array(obj)
pal = {"skin": (0.95, 0.85, 0.78)}
col = lambda t: pal.get(obj[t], (0.5, 0.6, 0.95) if "iris" in obj[t] else (1, 1, 1) if "white" in obj[t] or "hl" in obj[t] else (0.2, 0.2, 0.2))
h = SimpleNamespace(co=co, tri=tri, mat=np.zeros(len(tri), int), uv=np.zeros((len(tri), 3, 2)), tex=[None])
c = np.array([0, 0.1, 0.25]); span = 3.3
ims = [study.render(h, co, y, p, 420, c, span, flat=col, wire=(60, 50, 50), shade=0.4) for y, p in ((0, 0), (0, 35), (35, 15), (90, 0))]
study.sheet(ims, 4, [f"{tag} wire"] * 4).save(D + f"wire_{tag}.png")
