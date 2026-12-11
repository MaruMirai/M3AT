#!/usr/bin/env python3
"""The cutposes stills of a run cut out into the thumbnail library: <library>/stills/<scene>/<body>/<moment>_y<yaw>.png.

    python3 anim_scripts/cutout_stills.py <run folder> <library> <body> [--every 2] [scene ...]

Every --every-th moment (m0, m2...) from each side, cut by cutout_frames.cut and cropped to the pawn (12 px margin), and a
contact sheet on pink per scene (<scene>/<body>/sheet.jpg) to pick from. Scene folders named after the take (cutpose_aimrifle
-> shoot, aimrevolver -> revolver) so they sit beside its animation in the picking page.
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cutout_frames as cf  # noqa: E402

RENAME = {"aimrifle": "shoot", "aimrevolver": "revolver", "stand": "sniper"}

ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("library")
ap.add_argument("body")
ap.add_argument("--every", type=int, default=2)
ap.add_argument("scenes", nargs="*")
a = ap.parse_args()
for d in sorted(glob.glob(os.path.join(a.run, "cutpose_*"))):
    scene = os.path.basename(d)[len("cutpose_"):]
    if a.scenes and scene not in a.scenes:
        continue
    out = os.path.join(a.library, "stills", RENAME.get(scene, scene), a.body)
    os.makedirs(out, exist_ok=True)
    made = []
    for t in cf.tags_in(d, None):
        m = re.match(r"m(\d+)_y(-?\d+)", t)
        if not m or int(m.group(1)) % a.every:
            continue
        rgba = cf.cut(os.path.join(d, t + "_with.png"), sorted(glob.glob(os.path.join(d, t + "_wo*.png"))))
        if (rgba[..., 3] > 0).sum() < 500:
            continue
        p = os.path.join(out, t + ".png")
        cf.to_image(rgba).crop(cf.bbox(rgba, 12)).save(p, optimize=True)
        made.append(p)
        print(scene, t, flush=True)
    if made:
        cf.contact_sheet(made, os.path.join(out, "sheet.jpg"), cell=300, cols=4)
