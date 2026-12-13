"""fit.py: compare each sample's face with what the slider basis gives, on the parts every face shares
(skin, mouth with its inside, eye white; the iris, highlight, brows and eyeline are swappable presets).
Two tests per sample, after aligning its parts to A's for position and size (bodies differ in height):
 - predicted: A + sum over sliders of (sample's value - A's value) x move per unit, the values read from
   VRoid's panel (exports/sample_values/<L>.tsv; A's from sliders_log.csv). Tests that sliders add linearly.
 - fitted: least squares of the sample's moves by the basis (weights free). The residual is what the
   sliders can't reach (the body's head shape, other presets, things outside the panel).
Writes exports/sample_fit.tsv."""
import sys, csv, glob, os, numpy as np
sys.path.insert(0, "/home/t/Programs/rimworld/M3AT/anim_scripts/anime_head")
from vrm_read import VRM
E = "/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports/"
SHARED = ("Face_00_SKIN", "FaceMouth_00", "EyeWhite_00")
def shared_idx(f):
    p, t, _, _ = VRM(f).mesh("Face"); idx = []
    for name in SHARED:
        k = next(k for k in t if name in k); idx.append(np.unique(t[k]))
    return p, np.concatenate(idx)
bp, bi = shared_idx(E + "A_base.vrm"); b = bp[bi]
B = np.load(E + "slider_basis.npz"); names = list(B["names"]); M = B["moves"][:, bi]   # (sliders, verts, 3)
log = list(csv.reader(open(E + "sliders_log.csv")))
a_val = {int(r[0]): float(r[2]) for r in log}
order = sorted(a_val)          # slider index in the panel (the basis is in log order: map by label too)
log_by_name = {r[5]: int(r[0]) for r in log}
A_ = M.reshape(len(M), -1).T
skin_n = None
out = []
def rms(x): return np.sqrt((np.linalg.norm(x.reshape(-1, 3), axis=1) ** 2).mean()) * 1000
for f in sorted(glob.glob(E + "sample_*.vrm")):
    L = os.path.basename(f)[7:-4]
    p, si = shared_idx(f); q = p[si]
    if len(q) != len(b): print(L, "shared parts differ"); continue
    sc = np.sqrt(((b - b.mean(0)) ** 2).sum() / ((q - q.mean(0)) ** 2).sum())
    q2 = (q - q.mean(0)) * sc + b.mean(0); r0 = q2 - b
    w, *_ = np.linalg.lstsq(A_, r0.ravel(), rcond=None)
    res_fit = r0.ravel() - A_ @ w
    row = [L, f"{sc:.3f}", f"{rms(r0):.2f}", f"{np.linalg.norm(r0, axis=1).max()*1000:.1f}", f"{rms(res_fit):.2f}"]
    vf = E + f"sample_values/{L}.tsv"
    if os.path.exists(vf):
        sv = {}
        for line in open(vf).read().splitlines():
            a, lab, v = (line.split("\t") + ["", "", ""])[:3]
            try: sv[int(a)] = float(v)
            except ValueError: pass
        labs = [x.split("\t") for x in open(E + "slider_labels.txt").read().splitlines()]
        # basis row k is label names[k] = log row with index i; the panel's i-th row has abs y labs[i][0]
        d = np.zeros(len(names)); miss = 0
        for k, r in enumerate(log):
            i = int(r[0]); a = int(labs[i][0])
            if a in sv: d[k] = sv[a] - float(r[2])
            else: miss += 1
        pred = A_ @ d; res_pred = r0.ravel() - pred
        # with the predicted moves, how much do a free scale and offset still help (alignment)?
        row += [f"{rms(res_pred):.2f}", str(miss)]
        top = np.argsort(-np.abs(d))[:3]
        row += [", ".join(f"{names[k]} {d[k]:+.2f} (fit {w[k]:+.2f})" for k in top)]
    out.append(row)
hdr = ["sample", "scale", "rms_from_A_mm", "max_from_A_mm", "rms_after_fit_mm", "rms_predicted_mm", "values_missing", "biggest_slider_differences"]
with open(E + "sample_fit.tsv", "w") as fh:
    fh.write("\t".join(hdr) + "\n"); [fh.write("\t".join(r) + "\n") for r in out]
for r in out: print("  ".join(r))
