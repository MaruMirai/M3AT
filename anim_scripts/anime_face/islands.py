"""Split each studied face mesh into its islands (connected pieces) and describe each: material,
triangles, where it sits relative to the eyes, size, which way it faces, its UV box, and which
shape keys move it. Anime faces are built from many separate pieces (skin, whites, irises,
lashes, brows, teeth, hidden effect cards), so this is the structural breakdown
(dev_notes/anime_faces.md)."""
import study, numpy as np, json, sys

def islands(tri, nv):
    parent = np.arange(nv)
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for t in tri:
        r = [find(x) for x in t]
        for x in r[1:]:
            parent[x] = r[0] if x != r[0] else x
            parent[find(x)] = find(r[0])
    roots = np.array([find(i) for i in range(nv)])
    return roots

def describe(name):
    h = study.Head(name)
    co = h.posed()
    roots = islands(h.tri, len(co))
    troot = roots[h.tri[:, 0]]
    L = h.eyes.get("LeftEye"); R = h.eyes.get("RightEye")
    eyemid = (L + R) / 2; eyesep = np.linalg.norm(L - R)
    keymove = {}
    for k, (idx, d) in h.keys.items():
        big = idx[np.abs(d).max(1) > eyesep * 0.002]
        for r in np.unique(roots[big]):
            keymove.setdefault(r, []).append(k)
    out = []
    for r in np.unique(troot):
        ts = np.nonzero(troot == r)[0]
        vs = np.unique(h.tri[ts])
        p = (co[vs] - eyemid) / eyesep  # in eye separations, x right of model (= screen left), y back, z up
        a, b, c = co[h.tri[ts, 0]], co[h.tri[ts, 1]], co[h.tri[ts, 2]]
        n = np.cross(b - a, c - a); area = np.linalg.norm(n, axis=1).sum() / 2 / eyesep ** 2
        nm = n.sum(0); nm /= np.linalg.norm(nm) + 1e-12
        uv = h.uv[ts].reshape(-1, 2)
        mats = np.unique(h.mat[ts])
        out.append({"tris": int(len(ts)), "mat": [h.matnames[m] for m in mats],
                    "centre": np.round(p.mean(0), 3).tolist(), "size": np.round(p.max(0) - p.min(0), 3).tolist(),
                    "area": round(float(area), 4), "normal": np.round(nm, 2).tolist(),
                    "uv": np.round([uv.min(0), uv.max(0)], 3).tolist(),
                    "keys": keymove.get(r, [])[:12], "nkeys": len(keymove.get(r, []))})
    out.sort(key=lambda o: -o["tris"])
    return {"model": name, "eyesep": float(eyesep), "eyes_max_w": h.w[:, 1:].max(0).tolist(), "islands": out}

if __name__ == "__main__":
    res = {}
    for n in sys.argv[1:]:
        res[n] = describe(n)
        d = res[n]
        print(f"===== {n}  eye separation {d['eyesep']:.4f} m, eye group max weights {d['eyes_max_w']}, {len(d['islands'])} islands")
        for o in d["islands"]:
            print(f"  {o['tris']:5d} {o['mat'][0][:16]:16s} c={o['centre']} s={o['size']} n={o['normal']} uv={o['uv']} k{o['nkeys']}:{','.join(o['keys'][:5])}")
    json.dump(res, open("../../previews/anime_faces_2026-12-12/inv/islands.json", "w"), indent=1, ensure_ascii=False)
