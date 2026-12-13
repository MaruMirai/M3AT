"""Our generated head (anime_head/gen_head.py's OBJ) against the source models, geometry only:
all normalised the same way (IPD units, origin the eyes' middle, depth 0 at the face's front on
the midline at eye height), drawn as plain shaded skin side by side, and their sections overlaid
(dev_notes/anime_faces.md, "Anime heads from scratch").

python3 compare.py <tag> [models...]"""
import sys, json, numpy as np, study, islands as isl, measure
from types import SimpleNamespace
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
D = "../../previews/anime_faces_2026-12-12/"
SOURCES = ["coco", "chocolat", "raddoll", "nyasuka", "luu", "liqu", "haolan_low", "kitsu"]
_cache = {}

def source(n):
    """A model's face skin (its biggest piece; kitsu's skin piece), normalised."""
    if n in _cache: return _cache[n]
    if n == "kitsu":
        h = study.Head("kitsu", "Character_001"); co = h.posed()
        r = isl.islands(h.tri, len(co)); tr = r[h.tri[:, 0]]; cen = co[h.tri].mean(1)
        skin = max(np.unique(tr), key=lambda q: (tr == q).sum() if cen[tr == q].mean(0)[2] > 1.5 else 0)
        T = h.tri[tr == skin]; mid = np.array([0, -0.184, 1.698]); ipd = 0.1903
    else:
        m = measure.measure(n); mid, ipd = m["_N"]
        h = study.Head(n); co = h.posed(); r = isl.islands(h.tri, len(co)); tr = r[h.tri[:, 0]]
        T = h.tri[tr == np.bincount(tr).argmax()]
    P = (co - mid) / ipd
    P = normalise_depth(P, T)
    _cache[n] = (P, T)
    return P, T

def normalise_depth(P, T):
    S = measure.section(P, T, 2, 0.0)
    m = S[np.abs(S[:, 0]) < 0.08]
    if len(m) == 0: m = S[np.argsort(np.abs(S[:, 0]))[:4]]
    P = P.copy(); P[:, 1] -= m[:, 1].min()
    return P

def ours(tag, objects=("skin",)):
    V, F, ob = [], [], []; cur = None
    for line in open(D + f"heads/{tag}.obj"):
        if line.startswith("o "): cur = line.split()[1]
        elif line.startswith("v "): V.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("f "):
            idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
            for k in range(1, len(idx) - 1): F.append((idx[0], idx[k], idx[k + 1])); ob.append(cur)
    V = np.array(V); F = np.array(F); ob = np.array(ob)
    keep = np.array([any(o.startswith(x) for x in objects) for o in ob])
    T = F[keep]
    return normalise_depth(V, T), T

def draw(P, T, yaw, pitch, size=300):
    h = SimpleNamespace(co=P, tri=T, mat=np.zeros(len(T), int), uv=np.zeros((len(T), 3, 2)), tex=[None])
    return study.render(h, P, yaw, pitch, size, np.array([0, 0.6, -0.15]), 3.0, flat=lambda t: (0.9, 0.8, 0.74), shade=0.75)

if __name__ == "__main__":
    tag = sys.argv[1]; names = sys.argv[2:] or ["coco", "chocolat", "raddoll", "kitsu"]
    heads = [("ours " + tag, ours(tag))] + [(n, source(n)) for n in names]
    views = [(0, 0), (30, 10), (90, 0), (0, 35)]
    ims, lab = [], []
    for yaw, pitch in views:
        for n, (P, T) in heads:
            ims.append(draw(P, T, yaw, pitch)); lab.append(f"{n} {yaw}/{pitch}")
    study.sheet(ims, len(heads), lab).save(D + f"heads/cmp_{tag}.png")
    # sections: horizontal at several heights, vertical at several x
    zs = [0.61, 0.31, 0.013, -0.253, -0.447, -0.653, -0.853]
    xs = [0.0, 0.25, 0.5, 0.75]
    fig, ax = plt.subplots(2, max(len(zs), len(xs)), figsize=(3.0 * len(zs), 6.5))
    cols = plt.cm.tab10(np.linspace(0, 1, 10))
    for j, z in enumerate(zs):
        a = ax[0, j]
        for k, (n, (P, T)) in enumerate(heads):
            S = measure.section(P, T, 2, z); S = S[S[:, 1] < 1.3]
            a.scatter(S[:, 0], -S[:, 1], s=2 if k else 5, color="k" if k == 0 else cols[k], label=n if j == 0 else None)
        a.set_title(f"across at z {z}"); a.set_aspect("equal"); a.set_xlim(-1.2, 1.2); a.set_ylim(-1.3, 0.35)
    for j, x in enumerate(xs):
        a = ax[1, j]
        for k, (n, (P, T)) in enumerate(heads):
            S = measure.section(P, T, 0, x); S = S[S[:, 1] < 1.0]
            a.scatter(-S[:, 1], S[:, 2], s=2 if k else 5, color="k" if k == 0 else cols[k])
        a.set_title(f"profile at x {x}"); a.set_aspect("equal"); a.set_xlim(-1.0, 0.35); a.set_ylim(-1.2, 1.2)
    for j in range(len(xs), ax.shape[1]): ax[1, j].axis("off")
    ax[0, 0].legend(fontsize=7, markerscale=3)
    plt.tight_layout(); plt.savefig(D + f"heads/sec_{tag}.png", dpi=70)
