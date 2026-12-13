"""Contact sheets of every studied head: front, IsoRim's 35 degree camera, three-quarter, side,
and a wireframe coloured by material (dev_notes/anime_faces.md)."""
import study, numpy as np, sys
from multiprocessing import Pool
OUT = "../../previews/anime_faces_2026-12-12/renders/"
NAMES = ["liqu", "luu", "coco", "nyasuka", "raddoll", "chocolat", "bea", "haolan", "haolan_low"]
PAL = [(0.95, 0.75, 0.65), (0.4, 0.7, 0.95), (0.95, 0.9, 0.4), (0.6, 0.95, 0.6), (0.9, 0.5, 0.9), (0.5, 0.9, 0.9)]

def one(n):
    h = study.Head(n); co = h.posed()
    hm = h.head_mask(); lo, hi = co[hm].min(0), co[hm].max(0)
    # frame on the face: the eyes' middle, a head-and-a-bit across
    c = (lo + hi) / 2
    S = 360
    ims = [study.render(h, co, 0, 0, S, c), study.render(h, co, 0, 35, S, c), study.render(h, co, 35, 15, S, c),
           study.render(h, co, 90, 0, S, c),
           study.render(h, co, 0, 0, S, c, wire=(30, 30, 30), flat=lambda t: PAL[h.mat[t] % len(PAL)], shade=0.5),
           study.render(h, co, 90, 0, S, c, wire=(30, 30, 30), flat=lambda t: PAL[h.mat[t] % len(PAL)], shade=0.5)]
    labels = [f"{n} front", "35 down (IsoRim)", "3/4", "side", "wire: " + ",".join(f"{i}:{m[:10]}" for i, m in enumerate(h.matnames)), "wire side"]
    study.sheet(ims, 6, labels).save(OUT + f"views_{n}.png")
    return n

if __name__ == "__main__":
    with Pool(5) as p:
        print(p.map(one, sys.argv[1:] or NAMES))
