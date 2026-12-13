"""One eye close and the whole head, for face3d.py changes."""
import sys, numpy as np, study, face3d
from face3d_sheet import BASE
OUT = "../../previews/anime_faces_2026-12-12/renders/"
def run(params=None, which="rig", out="face3d_eye.png"):
    head = face3d.load_head(which); F = head.frame
    m = face3d.build(head, dict(BASE, **(params or {})), "chk")
    yc = (head.co[:, 1].min() + head.co[:, 1].max()) / 2
    ball = np.array([0, yc, F["eye_z"]])
    c = np.array([F["ipd"] * 0.5, yc, F["eye_z"] + 0.1 * F["ipd"]]); span = F["ipd"] * 1.1
    ims = [study.render(m, m.co, y, p, 330, c, span, cull=False, ball=ball, lit=m.lit) for y, p in ((0, 0), (0, 35), (40, 10), (65, 5))]
    lo, hi = head.co.min(0), head.co.max(0)
    ims += [study.render(m, m.co, y, p, 330, (lo + hi) / 2, (hi - lo).max() * 1.08, cull=False, ball=ball, lit=m.lit) for y, p in ((0, 0), (0, 35), (30, 30), (60, 15))]
    study.sheet(ims, 4, ["eye front", "eye 35 (framed high)", "eye 40", "eye 65", "front", "35 down", "3/4 above", "60"]).save(OUT + out)
if __name__ == "__main__":
    run()
