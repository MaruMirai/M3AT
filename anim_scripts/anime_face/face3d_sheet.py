"""Renders of the generated 3D face (face3d.py): views, expressions, pawns."""
import sys, numpy as np, study, face3d
OUT = "../../previews/anime_faces_2026-12-12/renders/"
BASE = dict(mouth_v=-0.40, nose_v=-0.21, upper_peak=0.47, lower_peak=0.5, inner_drop=0.0, brow_v=0.56)

def views(head, p, size=280, views=((0, 0), (0, 35), (30, 30), (60, 15), (90, 5)), key="a", zoom=1.0):
    m = face3d.build(head, dict(BASE, **p), key)
    lo, hi = head.co.min(0), head.co.max(0); c = (lo + hi) / 2; span = (hi - lo).max() * 1.08 / zoom
    if zoom > 1: c = np.array([0, c[1], head.frame["eye_z"] - 0.2 * head.frame["ipd"]])
    ball = np.array([0, (lo[1] + hi[1]) / 2, head.frame["eye_z"]])
    return m, [study.render(m, m.co, y, pt, size, c, span, cull=False, ball=ball, lit=m.lit) for y, pt in views]

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "rig"
    head = face3d.load_head(which)
    m, ims = views(head, {})
    print(which, face3d.counts(m))
    _, z = views(head, {}, views=((0, 0), (0, 35), (30, 30), (60, 15), (90, 5)), key="z", zoom=1.7)
    study.sheet(ims + z, 5, [f"{which} {v}" for v in ("front", "35 down", "3/4 from above", "60", "side")] * 2).save(OUT + f"face3d_{which}.png")
