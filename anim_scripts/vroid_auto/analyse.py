"""analyse.py: the slider exports as data. For each slider in sliders_log.csv: the Face mesh's move per
unit of slider ((export - A_base) / (after - before)), vertices moved (> 0.1 mm), by part, the largest
move and where. Writes exports/slider_basis.npz (names, base positions, moves per unit) and
exports/slider_table.tsv. Then, if sample_*.vrm exist, fits each sample's skin by the basis (after
aligning for head position and size) and prints the residual."""
import sys, os, csv, glob, numpy as np
sys.path.insert(0, "/home/t/Programs/rimworld/M3AT/anim_scripts/anime_head")
from vrm_read import VRM
E = "/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports/"
bp, bt, buv, _ = VRM(E + "A_base.vrm").mesh("Face")
part = np.full(len(bp), "", dtype=object)
for m, t in bt.items(): part[np.unique(t)] = m.split("_")[3]
def region(c, parts):
    top = max(parts, key=parts.get) if parts else ""
    if top in ("EyeWhite", "EyeIris", "EyeHighlight", "FaceEyeline"): return "eyes"
    if top == "FaceBrow": return "brows"
    if top == "FaceMouth": return "mouth"
    return "skin"
rows = list(csv.reader(open(E + "sliders_log.csv")))
names, moves, table = [], [], []
for r in rows:
    tag, v0, v1, lab = r[1], float(r[2]), float(r[3]), r[5]
    f = E + tag + ".vrm"
    if not os.path.exists(f): continue
    p, t, uv, _ = VRM(f).mesh("Face")
    if p.shape != bp.shape or any(not np.array_equal(t[k], bt[k]) for k in bt):
        print("TOPOLOGY DIFFERS", tag); continue
    d = (p - bp) / (v1 - v0); n = np.linalg.norm(d, axis=1)
    mv = n * abs(v1 - v0) > 1e-4
    parts = {}
    for m in part[mv]: parts[m] = parts.get(m, 0) + 1
    i = int(n.argmax()); c = bp[mv].mean(0) if mv.any() else bp.mean(0)
    names.append(lab); moves.append(d)
    table.append((tag, lab, v0, v1, int(mv.sum()), n.max() * 1000, part[i], *np.round(bp[i], 3),
                  ", ".join(f"{k} {v}" for k, v in sorted(parts.items(), key=lambda x: -x[1]))))
with open(E + "slider_table.tsv", "w") as f:
    f.write("tag\tlabel\tbefore\tafter\tverts_moved\tmax_mm_per_unit\tmax_part\tmax_x\tmax_y\tmax_z\tparts\n")
    for t in table: f.write("\t".join(str(round(x, 3)) if isinstance(x, float) else str(x) for x in t) + "\n")
np.savez_compressed(E + "slider_basis.npz", names=np.array(names), base=bp, moves=np.array(moves), part=part.astype(str))
print(len(names), "sliders in the basis")
for t in table: print(f"{t[1]:32s} {t[4]:5d} verts  max {t[5]:6.2f} mm/unit  at {t[6]:12s} y {t[8]:.3f}  [{t[10]}]")
# samples: fit their skin by the basis
samples = sorted(glob.glob(E + "sample_*.vrm"))
if samples and moves:
    M = np.array(moves); skin = part == "Face"
    A = M[:, skin].reshape(len(M), -1).T
    for s in samples:
        p, t, uv, _ = VRM(s).mesh("Face")
        if p.shape != bp.shape: print(os.path.basename(s), "vertex count differs", p.shape); continue
        q = p[skin]; b = bp[skin]
        # align: scale and translation (head height and size differ between bodies)
        qc, bc = q - q.mean(0), b - b.mean(0); sc = np.sqrt((bc ** 2).sum() / (qc ** 2).sum())
        q2 = qc * sc + b.mean(0)
        r0 = q2 - b
        w, *_ = np.linalg.lstsq(A, r0.ravel(), rcond=None)
        res = r0.ravel() - A @ w
        rn0 = np.linalg.norm(r0, axis=1); rn = np.linalg.norm(res.reshape(-1, 3), axis=1)
        top = np.argsort(-np.abs(w))[:5]
        print(f"{os.path.basename(s)}: scale {sc:.3f}, from A rms {np.sqrt((rn0**2).mean())*1000:.2f} mm max {rn0.max()*1000:.2f}; "
              f"after fit rms {np.sqrt((rn**2).mean())*1000:.2f} mm max {rn.max()*1000:.2f}; weights " +
              ", ".join(f"{names[k]} {w[k]:+.2f}" for k in top))
