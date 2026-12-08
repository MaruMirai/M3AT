"""Writes beard_look.py's stand-in face from the installed Facial Animation's art (not kept in git, being another mod's):
face_ctx.png (skin, eyes, brows and mouth, in the face patch's layout) and mouth_only.png (the mouth alone, drawn over
a beard). python3 face.py"""
import os

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
FA = os.path.expanduser("~/.local/share/Steam/steamapps/workshop/content/294100/1635901197/1.7/Textures/Things/Pawn/Humanlike")
SKIN = np.array([0.93, 0.80, 0.68])
MOUTH_UP = int(0.012 * 512)   # FaceLayers.MouthRaise, in pixels


def layer(path, shift=0):
    im = np.asarray(Image.open(path).convert("LA")).astype(float) / 255
    return np.roll(im, -shift, axis=0) if shift else im


def main():
    img = np.ones((512, 512, 3)) * SKIN
    for path, colour, shift in ((FA + "/Eyes/Normal/Male/normal_south.png", [0.35, 0.25, 0.2], 0),
                                (FA + "/Brows/Normal/Male/normal_south.png", [0.35, 0.2, 0.1], 0),
                                (FA + "/Mouth/Normal/Male/normal_south.png", [0.6, 0.3, 0.25], MOUTH_UP)):
        im = layer(path, shift)
        a = im[..., 1:2]
        img = img * (1 - a) + im[..., 0:1] * np.array(colour) * a
    Image.fromarray((img * 255).astype(np.uint8)).save(os.path.join(HERE, "face_ctx.png"))
    m = layer(FA + "/Mouth/Normal/Male/normal_south.png", MOUTH_UP)
    out = np.zeros((512, 512, 4))
    out[..., :3] = m[..., 0:1] * np.array([0.6, 0.3, 0.25])
    out[..., 3] = m[..., 1]
    Image.fromarray((out * 255).astype(np.uint8), "RGBA").save(os.path.join(HERE, "mouth_only.png"))


main()
