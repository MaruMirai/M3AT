"""lin_check.py: for each linearity export (lin_log.csv), its move per unit against the main export's move
per unit (slider_basis.npz): the projection ratio (1 = same size) and the relative residual (0 = same shape)."""
import sys, csv, numpy as np
sys.path.insert(0, "/home/t/Programs/rimworld/M3AT/anim_scripts/anime_head")
from vrm_read import VRM
E = "/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports/"
b = VRM(E + "A_base.vrm").mesh("Face")[0]
log = {r[1]: r for r in csv.reader(open(E + "sliders_log.csv"))}
for r in csv.reader(open(E + "lin_log.csv")):
    i, tag, v0, v, lab, main = r; v0, v = float(v0), float(v)
    m = log[main]; mv = (VRM(E + main + ".vrm").mesh("Face")[0] - b) / (float(m[3]) - float(m[2]))
    lv = (VRM(E + tag + ".vrm").mesh("Face")[0] - b) / (v - v0)
    k = (lv * mv).sum() / (mv * mv).sum(); res = np.linalg.norm(lv - k * mv) / np.linalg.norm(mv)
    print(f"{tag:45s} {v0:+.3f} -> {v:+.3f} (main to {float(m[3]):+.3f}): size ratio {k:.3f}, shape residual {res:.3f}")
