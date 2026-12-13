"""Landmarks and sections of each studied face, in IPD (the distance between the two iris
centres), from the irises' middle: x across (+ the model's left), y depth (- forward), z up.
Writes measurements.json and sections.png (dev_notes/anime_faces.md)."""
import study, islands as isl, numpy as np, json, re
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
OUT = "../../previews/anime_faces_2026-12-12/"
# The visible iris piece per model (index into islands.py's list, by size), or "w" for the
# vertices weighted to the eye bones. Picked from the candidates near the eye.
IRIS = {"liqu": 12, "luu": "w", "coco": 8, "nyasuka": "w", "raddoll": 8, "chocolat": 41, "haolan": 2, "haolan_low": 5}
MOUTH = r"^(vrc\.)?v_aa$|^あ$|^Mouth_a1$"
BROW = r"mayu|眉|brow"

def frontmost(co, T, x, z):
    """Skin depth (min y) where a ray along y at (x, z) meets the triangles."""
    a, b, c = co[T[:, 0]], co[T[:, 1]], co[T[:, 2]]
    d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(d) > 1e-12
    l0 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / np.where(ok, d, 1)
    l1 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / np.where(ok, d, 1)
    l2 = 1 - l0 - l1
    hit = ok & (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
    if not hit.any():
        return np.nan
    y = l0 * a[:, 1] + l1 * b[:, 1] + l2 * c[:, 1]
    return y[hit].min()

def section(co, T, axis, value):
    """Points where the triangles' edges cross the plane coordinate[axis] = value."""
    pts = []
    for e0, e1 in ((0, 1), (1, 2), (2, 0)):
        p, q = co[T[:, e0]], co[T[:, e1]]
        s0, s1 = p[:, axis] - value, q[:, axis] - value
        m = (s0 * s1) < 0
        t = s0[m] / (s0[m] - s1[m])
        pts.append(p[m] + (q[m] - p[m]) * t[:, None])
    return np.concatenate(pts)

def measure(n):
    h = study.Head(n); co = h.posed()
    roots = isl.islands(h.tri, len(co)); tr = roots[h.tri[:, 0]]
    order = np.argsort(-np.bincount(tr))
    main = order[0]
    skinT = h.tri[tr == main]
    uniq = [r for r in np.unique(tr)]
    sizes = {r: (tr == r).sum() for r in uniq}
    ranked = sorted(uniq, key=lambda r: -sizes[r])
    irises = []
    if IRIS[n] == "w":
        for col in (1, 2):
            v = np.nonzero(h.w[:, col] > 0.5)[0]
            # the front layer only: the eye-weighted piece can include a back plate
            irises.append(v)
    else:
        r = ranked[IRIS[n]]
        v = np.unique(h.tri[tr == r])
        c = co[v].mean(0)
        # its mirror twin
        best = None
        for r2 in uniq:
            if r2 == r or sizes[r2] != sizes[r]: continue
            v2 = np.unique(h.tri[tr == r2]); c2 = co[v2].mean(0)
            dd = abs(c2[0] + c[0]) + abs(c2[1] - c[1]) + abs(c2[2] - c[2])
            if best is None or dd < best[0]: best = (dd, v2)
        irises = [v, best[1]]
    ic = [co[v].mean(0) for v in irises]
    if ic[0][0] < ic[1][0]: irises, ic = irises[::-1], ic[::-1]  # [0] is the model's left (+x)
    ipd = abs(ic[0][0] - ic[1][0]); mid = (ic[0] + ic[1]) / 2
    N = lambda p: (np.asarray(p) - mid) / ipd
    P = N(co)
    iv = irises[0]
    lo, hi = P[iv].min(0), P[iv].max(0)
    # iris facing: mean normal of its triangles
    it = np.isin(h.tri, iv).all(1)
    a, b, c = co[h.tri[it, 0]], co[h.tri[it, 1]], co[h.tri[it, 2]]
    nn = np.cross(b - a, c - a).sum(0); nn /= np.linalg.norm(nn)
    out = {"model": n, "ipd_m": float(ipd), "iris_w": float(hi[0] - lo[0]), "iris_h": float(hi[2] - lo[2]),
           "iris_c": N(ic[0]).round(3).tolist(),
           "iris_out_deg": float(np.degrees(np.arctan2(nn[0], -nn[1]))), "iris_down_deg": float(np.degrees(np.arcsin(-nn[2])))}
    # skin behind / in front of the iris centre, and around it
    sk = lambda x, z: (frontmost(co, skinT, mid[0] + x * ipd, mid[2] + z * ipd) - mid[1]) / ipd
    cx, cz = out["iris_c"][0], out["iris_c"][2]
    out["skin_at_iris"] = float(sk(cx, cz)); out["iris_y"] = float(out["iris_c"][1])
    out["skin_ring"] = {k: float(sk(cx + dx, cz + dz)) for k, (dx, dz) in
                        {"above": (0, 0.35), "below": (0, -0.35), "inner": (-0.3, 0), "outer": (0.3, 0)}.items()}
    # landmarks
    sP = P[np.unique(skinT)]
    midline = sP[np.abs(sP[:, 0]) < 0.06]
    out["chin_z"] = float(midline[:, 2].min())
    out["skin_top_z"] = float(sP[:, 2].max())
    out["face_half_width_at_eyes"] = float(np.abs(sP[np.abs(sP[:, 2] - cz) < 0.05][:, 0]).max())
    widths = {}
    for zz in np.arange(-1.6, 1.21, 0.1):
        band = sP[np.abs(sP[:, 2] - zz) < 0.05]
        widths[round(float(zz), 2)] = float(np.abs(band[:, 0]).max()) if len(band) else None
    out["half_widths"] = widths
    km = next((k for k in h.keys if re.search(MOUTH, k)), None)
    if km:
        i, d = h.keys[km]; mag = np.linalg.norm(d, axis=1)
        top = i[np.argsort(-mag)[:30]]
        out["mouth_open_key"] = km
        out["mouth"] = N(co[top].mean(0)).round(3).tolist()
        out["mouth_open_ipd"] = float(mag.max() / ipd)
    bk = [k for k in h.keys if re.search(BROW, k, re.I)]
    if bk:
        bverts = set()
        for k in bk: bverts |= set(h.keys[k][0].tolist())
        bv = np.array(sorted(bverts)); bv = bv[P[bv, 0] > 0]
        bv = bv[(P[bv, 2] > cz) & (P[bv, 2] < cz + 0.9)]
        if len(bv): out["brow"] = P[bv].mean(0).round(3).tolist(); out["brow_top_z"] = float(P[bv, 2].max())
    # nose: frontmost midline point between the mouth and the eyes
    if "mouth" in out:
        band = midline[(midline[:, 2] > out["mouth"][2] + 0.05) & (midline[:, 2] < cz - 0.1)]
        if len(band):
            j = band[:, 1].argmin(); out["nose_tip"] = band[j].round(3).tolist()
    out["_sec"] = {"mid": section(co, skinT, 0, mid[0]), "eye_v": section(co, skinT, 0, ic[0][0]),
                   "eye_h": section(co, skinT, 2, ic[0][2]), "iris": co[iv]}
    out["_N"] = (mid, ipd)
    return out

if __name__ == "__main__":
    import sys
    names = sys.argv[1:] or list(IRIS)
    res = [measure(n) for n in names]
    fig, ax = plt.subplots(3, len(res), figsize=(3.2 * len(res), 10))
    for j, r in enumerate(res):
        mid, ipd = r["_N"]; S = {k: (v - mid) / ipd for k, v in r["_sec"].items()}
        a = ax[0, j]; a.scatter(-S["mid"][:, 1], S["mid"][:, 2], s=1, c="k", label="midline")
        a.scatter(-S["eye_v"][:, 1], S["eye_v"][:, 2], s=1, c="tab:orange", label="through eye")
        a.scatter(-S["iris"][:, 1], S["iris"][:, 2], s=2, c="tab:blue", label="iris")
        a.set_title(f"{r['model']} profile"); a.set_aspect("equal"); a.set_xlim(-1.5, 1.6); a.set_ylim(-1.9, 1.6)
        a = ax[1, j]; e = S["eye_h"]; a.scatter(e[:, 0], -e[:, 1], s=1, c="tab:orange")
        a.scatter(S["iris"][:, 0], -S["iris"][:, 1], s=2, c="tab:blue")
        a.set_title("across at eye height (top view)"); a.set_aspect("equal"); a.set_xlim(-1.3, 1.3); a.set_ylim(-1.2, 1.4)
        a = ax[2, j]; hw = r["half_widths"]; zs = [z for z in hw if hw[z]]
        a.plot([hw[z] for z in zs], zs, "k"); a.plot([-hw[z] for z in zs], zs, "k")
        a.scatter([r["iris_c"][0]], [r["iris_c"][2]], c="tab:blue")
        for k, c in (("mouth", "r"), ("brow", "g"), ("nose_tip", "m")):
            if k in r: a.scatter([r[k][0] if k != "nose_tip" else 0], [r[k][2]], c=c)
        a.set_title("front outline + landmarks"); a.set_aspect("equal"); a.set_xlim(-1.3, 1.3); a.set_ylim(-1.9, 1.6)
    ax[0, 0].legend(fontsize=6)
    plt.tight_layout(); plt.savefig(OUT + "renders/sections.png", dpi=80)
    for r in res:
        r.pop("_sec"); r.pop("_N")
    json.dump(res, open(OUT + "inv/measurements.json", "w"), indent=1, ensure_ascii=False)
    keys = ["ipd_m", "iris_w", "iris_h", "iris_out_deg", "iris_down_deg", "iris_y", "skin_at_iris", "chin_z", "skin_top_z", "face_half_width_at_eyes", "mouth_open_ipd"]
    print("model      " + " ".join(f"{k[:11]:>11s}" for k in keys) + "  mouth / brow / nose")
    for r in res:
        print(f"{r['model']:10s} " + " ".join(f"{r.get(k, float('nan')):11.3f}" if not isinstance(r.get(k), str) else f"{r.get(k):>11s}" for k in keys), r.get("mouth"), r.get("brow"), r.get("nose_tip"), r["skin_ring"])
