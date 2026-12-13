"""Close-ups of one eye per studied model: textured, and each island in its own colour, from the
front, IsoRim's 35 degrees and the side (only the pieces near that eye), to show how the eye is
layered (dev_notes/anime_faces.md)."""
import study, islands as isl, numpy as np, sys, colorsys
from multiprocessing import Pool
OUT = "../../previews/anime_faces_2026-12-12/renders/"

class Sub:
    """A Head restricted to some triangles."""
    def __init__(self, h, keep):
        self.__dict__.update(h.__dict__)
        self.tri = h.tri[keep]; self.mat = h.mat[keep]; self.uv = h.uv[keep]

def one(n):
    h = study.Head(n); co = h.posed()
    roots = isl.islands(h.tri, len(co)); tr = roots[h.tri[:, 0]]
    L, R = h.eyes["LeftEye"], h.eyes["RightEye"]; s = np.linalg.norm(L - R)
    if n == "bea":  # Bea's eye bones sit close together; use the face's own eye places
        s = 0.07
    E = L if L[0] > 0 else R
    if n == "bea": E = np.array([0.035, E[1], E[2]])
    cen = co[h.tri].mean(1)
    near = (np.abs(cen[:, 0] - E[0]) < 0.45 * s) & (np.abs(cen[:, 2] - E[2]) < 0.4 * s)
    # skin of the whole head stays in the front view for context; the side view shows only eye pieces
    main = np.bincount(tr).argmax()
    ids = {r: i for i, r in enumerate(np.unique(tr))}
    def col(ti):
        r = tr_sub[ti]
        if r == main: return (0.85, 0.7, 0.62)
        hh = (ids[r] * 0.618) % 1
        return colorsys.hsv_to_rgb(hh, 0.75, 0.95)
    sub = Sub(h, near); tr_sub = tr[near]
    nearpiece = near & (tr != main)
    sub2 = Sub(h, nearpiece | near); 
    c = np.array([E[0], E[1], E[2]])
    span = 0.9 * s
    ims = [study.render(sub, co, 0, 0, 360, c, span), study.render(sub, co, 0, 35, 360, c, span),
           study.render(sub, co, 0, 0, 360, c, span, flat=col, wire=(40, 40, 40)),
           study.render(sub, co, 0, 35, 360, c, span, flat=col),
           study.render(sub, co, 90, 0, 360, c, span, flat=col, cull=False),
           study.render(sub, co, 60, 0, 360, c, span, flat=col)]
    study.sheet(ims, 6, [n + " eye", "35 down", "islands", "islands 35", "islands side (no cull)", "islands 60"]).save(OUT + f"eye_{n}.png")
    return n

if __name__ == "__main__":
    with Pool(5) as p:
        print(p.map(one, sys.argv[1:] or ["liqu", "luu", "coco", "nyasuka", "raddoll", "chocolat", "bea", "haolan", "haolan_low"]))
