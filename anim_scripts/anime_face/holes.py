"""Boundary loops of each face's main skin piece: where the skin is open (eye holes, the mouth,
the neck and the cut crown). Sizes in eye separations from the eyes' middle; x across, y depth
(minus is forward), z up (dev_notes/anime_faces.md)."""
import study, islands as isl, numpy as np, sys
from collections import defaultdict

def loops(tri):
    ec = defaultdict(int)
    for t in tri:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            ec[(min(a, b), max(a, b))] += 1
    adj = defaultdict(list)
    for (a, b), n in ec.items():
        if n == 1:
            adj[a].append(b); adj[b].append(a)
    seen = set(); out = []
    for s in adj:
        if s in seen: continue
        comp = []; st = [s]
        while st:
            v = st.pop()
            if v in seen: continue
            seen.add(v); comp.append(v); st.extend(adj[v])
        out.append(comp)
    return out

if __name__ == "__main__":
    for n in sys.argv[1:]:
        h = study.Head(n); co = h.posed()
        roots = isl.islands(h.tri, len(co)); tr = roots[h.tri[:, 0]]
        main = np.bincount(tr).argmax()
        T = h.tri[tr == main]
        L, R = h.eyes["LeftEye"], h.eyes["RightEye"]; mid = (L + R) / 2; s = np.linalg.norm(L - R)
        print("=====", n)
        for lp in sorted(loops(T), key=len, reverse=True)[:8]:
            p = (co[lp] - mid) / s
            print(f"  loop {len(lp):4d} verts centre {np.round(p.mean(0),2)} size {np.round(p.max(0)-p.min(0),2)}")
