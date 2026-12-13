"""cmp.py A.vrm B.vrm: compare the Face mesh positions of two exports."""
import sys, numpy as np
sys.path.insert(0, "/home/t/Programs/rimworld/M3AT/anim_scripts/anime_head")
from vrm_read import VRM
a = VRM(sys.argv[1]).mesh("Face"); b = VRM(sys.argv[2]).mesh("Face")
if a[0].shape != b[0].shape: print("shape differs", a[0].shape, b[0].shape); sys.exit(1)
d = np.linalg.norm(a[0] - b[0], axis=1)
print(f"verts {len(d)} max {d.max():.3g} moved>1e-6 {(d>1e-6).sum()}")
