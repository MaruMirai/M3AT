"""A crowd of procedural faces (face_art.py) with FA-measured eye styles (fa_params.py), random
eye, skin and hair colours and male/female touches, on our full-poly head at IsoRim's camera,
and the same at game size (dev_notes/anime_faces.md)."""
import json, random, numpy as np, study, ours, on_head, fa_params
from PIL import Image
OUT = "../../previews/anime_faces_2026-12-12/renders/"
random.seed(7)
lids = json.load(open("../../previews/anime_faces_2026-12-12/inv/fa_lids.json"))
EYES = [(0.20, 0.45, 0.85), (0.45, 0.28, 0.14), (0.25, 0.55, 0.30), (0.62, 0.15, 0.18), (0.55, 0.40, 0.75), (0.15, 0.60, 0.65), (0.70, 0.55, 0.20), (0.35, 0.35, 0.40)]
SKINS = [(1.0, 0.87, 0.80), (0.96, 0.80, 0.68), (0.85, 0.66, 0.52), (0.62, 0.45, 0.35), (1.0, 0.92, 0.88)]
HAIR = [(0.25, 0.16, 0.12), (0.12, 0.10, 0.10), (0.55, 0.35, 0.18), (0.75, 0.62, 0.40), (0.45, 0.20, 0.15), (0.30, 0.30, 0.34)]

def pawn(i):
    m = random.choice(lids)
    p = fa_params.to_params(m)
    male = "/Male/" in m["file"] or random.random() < 0.3
    skin = random.choice(SKINS); hair = random.choice(HAIR)
    p.update(iris_rgb=random.choice(EYES), skin_rgb=skin, brow_rgb=hair, lash_rgb=tuple(np.array(hair) * 0.5),
             mouth_v=-0.46, nose_v=-0.25, iris_w=random.uniform(0.32, 0.40), iris_h=random.uniform(0.40, 0.48),
             blush=random.uniform(0.2, 0.7) * (0.4 if male else 1), smile=random.uniform(-0.1, 0.4))
    if male:
        p.update(spikes=0, wing=p["wing"] * 0.4, brow_w=0.05, lash_outer=min(p["lash_outer"], 1.2), lower_lash=0.0, open_h=p["open_h"] * 0.85, crease=0.3)
    return p, ("M " if male else "F ") + m["file"].split("Lids/")[1].split("/")[0]

h = ours.load("HeadFull_reshaped")
big, small, lab = [], [], []
for i in range(12):
    p, name = pawn(i)
    big.append(on_head.draw(h, p, 0, 35, size=200, tilt_frame=28)); lab.append(name)
    big.append(on_head.draw(h, p, 30, 30, size=200, tilt_frame=28)); lab.append("3/4")
study.sheet(big, 6, lab).save(OUT + "population.png")
# game size: the head about 60 pixels tall on screen at a usual zoom
gs = []
random.seed(7)
for i in range(12):
    p, name = pawn(i)
    im = on_head.draw(h, p, 0, 35, size=60, tilt_frame=28, ss=4)
    gs.append(np.asarray(Image.fromarray(im).resize((180, 180), Image.NEAREST)))
study.sheet(gs, 6, ["60 px, shown x3"] * 12).save(OUT + "population_gamesize.png")
