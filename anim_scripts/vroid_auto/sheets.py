"""sheets.py: contact sheets of the slider basis (exports/slider_basis.npz from analyse.py), in
previews/vroid_2026-12-13/: slider_maps.png, every slider's move per step as a heat map on the face seen
from the front; slider_strongest.png, the strongest ones at x3 (base mesh grey, moved mesh red, front and side)."""
import sys, numpy as np, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.tri as mtri, csv
sys.path.insert(0, "/home/t/Programs/rimworld/M3AT/anim_scripts/anime_head")
from vrm_read import VRM
E = "/home/t/Programs/rimworld/M3AT/previews/vroid_2026-12-13/exports/"; P = E + "../"
B = np.load(E + "slider_basis.npz"); names, base, moves = list(B["names"]), B["base"], B["moves"]
steps = {r[5]: float(r[3]) - float(r[2]) for r in csv.reader(open(E + "sliders_log.csv"))}
_, tris, _, _ = VRM(E + "A_base.vrm").mesh("Face")
# the skin first so the eye parts behind its holes draw over it; the mouth's inside left out (it hides the lips)
T = np.concatenate([t for k, t in tris.items() if "_SKIN" in k] + [t for k, t in tris.items() if "_SKIN" not in k and "FaceMouth" not in k])
x, y, z = base[:, 0], base[:, 1], base[:, 2]
tr = mtri.Triangulation(-x, y, T)
step_moves = [m * steps.get(n, 1) for n, m in zip(names, moves)]   # the move of the exported step
n = len(names); cols = 10; rows = (n + cols - 1) // cols
fig, axs = plt.subplots(rows, cols, figsize=(cols * 2.2, rows * 2.6))
for ax in axs.ravel(): ax.axis("off")
for k, (nm, m) in enumerate(zip(names, step_moves)):
    ax = axs.ravel()[k]; mag = np.linalg.norm(m, axis=1) * 1000
    ax.tripcolor(tr, mag, shading="gouraud", cmap="magma", vmin=0, vmax=max(mag.max(), 0.5))
    ax.triplot(tr, lw=0.05, color="w", alpha=0.3)
    ax.set_title(f"{nm}\n{mag.max():.1f} mm", fontsize=7); ax.set_aspect("equal")
    ax.set_xlim(-0.09, 0.09); ax.set_ylim(1.30, 1.50)
plt.tight_layout(); plt.savefig(P + "slider_maps.png", dpi=110); plt.close()
vis = np.zeros(len(base), bool); vis[np.unique(T)] = True   # strongest by what shows (not the teeth inside the mouth)
order = np.argsort([-np.linalg.norm(m[vis], axis=1).max() for m in step_moves])[:12]
fig, axs = plt.subplots(4, 6, figsize=(18, 14))
for j, k in enumerate(order):
    m = step_moves[k] * 3; p = base + m
    for side in (0, 1):
        ax = axs[(j // 3), (j % 3) * 2 + side]; ax.axis("off"); ax.set_aspect("equal")
        if side == 0:
            ax.triplot(mtri.Triangulation(-x, y, T), lw=0.15, color="0.6")
            Tm = T[(np.linalg.norm(m, axis=1)[T] > 3e-4).any(1)]
            if len(Tm): ax.triplot(mtri.Triangulation(-p[:, 0], p[:, 1], Tm), lw=0.2, color="r")
            ax.set_xlim(-0.09, 0.09)
        else:
            h = x > -0.002   # one half, seen from the side
            Th = T[h[T].all(1)]
            ax.triplot(mtri.Triangulation(z, y, Th), lw=0.15, color="0.6")
            Tm = Th[(np.linalg.norm(m, axis=1)[Th] > 3e-4).any(1)]
            if len(Tm): ax.triplot(mtri.Triangulation(p[:, 2], p[:, 1], Tm), lw=0.2, color="r")
            ax.set_xlim(-0.04, 0.14)
        ax.set_ylim(1.30, 1.50); ax.set_title(f"{names[k]} x3 ({'front' if side == 0 else 'side'})", fontsize=9)
plt.tight_layout(); plt.savefig(P + "slider_strongest.png", dpi=100); plt.close()
print("written")
