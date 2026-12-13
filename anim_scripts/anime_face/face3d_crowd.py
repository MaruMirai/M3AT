"""Expressions and a crowd of generated 3D faces (face3d.py) on the anime-face shape."""
import json, random, numpy as np, study, face3d, fa_params
from face3d_sheet import BASE
from population import EYES, SKINS, HAIR
OUT = "../../previews/anime_faces_2026-12-12/renders/"
base = face3d.load_head("rig")
head = face3d.shaped(base, 1.0); F = head.frame
yc = (head.co[:, 1].min() + head.co[:, 1].max()) / 2; ball = np.array([0, yc, F["eye_z"]])
lo, hi = head.co.min(0), head.co.max(0)
fc = np.array([0, yc, F["eye_z"] - 0.15 * F["ipd"]]); fspan = F["ipd"] * 2.3

def shot(p, key, y=0, pt=35, size=240, close=True):
    m = face3d.build(head, dict(BASE, **p), key)
    c, sp = (fc, fspan) if close else ((lo + hi) / 2, (hi - lo).max() * 1.08)
    return study.render(m, m.co, y, pt, size, c, sp, cull=False, ball=ball, lit=m.lit)

EXPR = [({}, "neutral"), ({"blink": 1.0}, "blink"), ({"blink": 0.5}, "half"), ({"happy_eyes": 1.0, "smile": 0.8, "mouth_open": 0.6}, "happy"),
        ({"angry": 1.0, "smile": -0.3}, "angry"), ({"surprise": 1.0}, "surprised"), ({"sad": 1.0, "smile": -0.4}, "sad"), ({"gaze_u": 0.7, "gaze_v": 0.2}, "glance")]
ims, lab = [], []
for p, n in EXPR:
    ims.append(shot(p, "e" + n, 0, 35)); lab.append(n + " (35 down)")
for p, n in EXPR:
    ims.append(shot(p, "f" + n, 25, 20)); lab.append(n + " (3/4)")
study.sheet(ims, 8, lab).save(OUT + "face3d_expressions.png")

random.seed(7)
lids = json.load(open("../../previews/anime_faces_2026-12-12/inv/fa_lids.json"))
ims, lab, small = [], [], []
for i in range(12):
    m_ = random.choice(lids); p = fa_params.to_params(m_)
    male = "/Male/" in m_["file"] or random.random() < 0.3
    hair = random.choice(HAIR)
    p.update(iris_rgb=random.choice(EYES), skin_rgb=random.choice(SKINS), brow_rgb=hair, lash_rgb=tuple(np.array(hair) * 0.5),
             iris_w=random.uniform(0.32, 0.40), iris_h=random.uniform(0.40, 0.48), smile=random.uniform(-0.1, 0.4))
    p["open_h"] = max(p["open_h"], 0.30)   # a floor: FA's shortest covers came out drowsy
    if male:
        p.update(spikes=0, wing=p["wing"] * 0.4, brow_w=0.05, lash_outer=min(p["lash_outer"], 1.2), lower_lash=0.0, crease=0.3)
    name = ("M " if male else "F ") + m_["file"].split("Lids/")[1].split("/")[0]
    ims.append(shot(p, f"p{i}", 0, 35, 220, close=False)); lab.append(name)
    ims.append(shot(p, f"q{i}", 30, 30, 220, close=False)); lab.append("3/4")
    from PIL import Image
    g = shot(p, f"r{i}", 0, 35, 240, close=False)
    small.append(np.asarray(Image.fromarray(g).resize((60, 60), Image.LANCZOS).resize((180, 180), Image.NEAREST)))
study.sheet(ims, 6, lab).save(OUT + "face3d_population.png")
study.sheet(small, 6, ["60 px, shown x3"] * 12).save(OUT + "face3d_population_gamesize.png")
