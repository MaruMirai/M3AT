"""Fabric grain: a tone multiplier (about 1) per texel from its place on its pattern piece, u along the warp (down the
body, along a sleeve or a leg) and v across it, both in rig units, as the cloth's threads run on a real garment. Drawn
far coarser than real thread (a period of about a tenth of a unit, half a dozen texels), so it shows as a texture at
the game's closest zoom and fades to the plain colour as the image is shrunk.
"""
import math

import numpy as np

from cloth import noise2, noise3


def wave(x, period):
    return np.cos(x / period * 2 * math.pi)


def jersey(u, v, p):
    # Knitted: fine wales down the warp, a soft heather of uneven yarn.
    wales = 0.5 + 0.5 * wave(v, 0.085)
    heather = noise2(u, v, 0.35, 0.06, 1) - 0.5
    return 1 - 0.035 * wales + 0.05 * heather


def rib(u, v, p):
    ribs = 0.5 + 0.5 * wave(v, 0.14)
    return 1 - 0.08 * ribs + 0.03 * (noise2(u, v, 0.3, 0.1, 2) - 0.5)


def poplin(u, v, p):
    # A fine plain weave: barely there, a faint cross and a smooth sheen.
    cross = wave(u, 0.07) * wave(v, 0.07)
    sheen = noise2(u, v, 0.9, 0.5, 3) - 0.5
    return 1 + 0.012 * cross + 0.035 * sheen


def twill(u, v, p, period=0.13, strength=0.045):
    # Diagonal ribs (the warp over two, under one), up to the right, and slubs: thicker stretches of the warp yarn.
    diag = 0.5 + 0.5 * wave(u + v, period)
    slub = noise2(u, v, 0.55, 0.045, 4) - 0.5
    return 1 - strength * diag + 0.06 * slub


def denim(u, v, p):
    # Twill with uneven indigo: streaks down the warp and a faint mottle.
    streak = noise2(u, v, 1.6, 0.05, 5) - 0.5
    mottle = noise2(u, v, 0.9, 0.9, 6) - 0.5
    return twill(u, v, p, 0.12, 0.06) + 0.07 * streak + 0.05 * mottle


def canvas(u, v, p):
    # A coarse plain weave: a visible cross of thick threads, and blotches of wear.
    cross = (0.5 + 0.5 * wave(u, 0.11)) * (0.5 + 0.5 * wave(v, 0.11))
    uneven = noise2(u, v, 0.25, 0.25, 7) - 0.5
    blotch = noise2(u, v, 1.2, 1.2, 8) - 0.5
    return 1 - 0.06 * cross + 0.04 * uneven + 0.05 * blotch


def wool(u, v, p):
    # Felted: no visible threads, flecks and a soft cloud.
    fleck = noise2(u, v, 0.05, 0.05, 9)
    cloud = noise2(u, v, 0.8, 0.8, 10) - 0.5
    return 1 - 0.07 * np.clip(fleck - 0.7, 0, 1) / 0.3 + 0.05 * cloud


def leather(u, v, p):
    grain = noise3(p, 0.06) - 0.5
    mottle = noise3(p, 0.5) - 0.5
    return 1 + 0.06 * grain + 0.06 * mottle


FABRICS = dict(jersey=jersey, rib=rib, poplin=poplin, twill=twill, denim=denim, canvas=canvas, wool=wool, leather=leather)
