"""Fabric grain: a tone multiplier (about 1) per texel from its place on its pattern piece, u along the warp (down the
body, along a sleeve or a leg) and v across it, both in rig units, as the cloth's threads run on a real garment. Drawn
far coarser than real thread (a period of about a tenth of a unit, half a dozen texels), so it shows as a texture at
the game's closest zoom and fades to the plain colour as the image is shrunk.
"""
import math
import os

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


# ------------------------------------------------------------------ trial grains (2026-12-06), picked by TAILOR_GRAIN
# Close up the first grains read too smooth and regular: the jersey's wales as soft stripes, the denim's twill as long
# even curves like wood grain. These add a fine speckle under the weave and break it up. TAILOR_GRAIN=knit swaps them
# in for 'jersey' and 'denim'; TAILOR_GRAIN=meshy swaps in Meshy's look (measured off its BasicShirt and Pants images:
# about 2% relative brightness at features one or two texels across, no direction) for comparison.

def speckle(u, v, size=0.022, seed=20):
    """Fine directionless speckle about a texel or two across at 1024 (0.02 units a texel), mean 0: two value-noise
    octaves at an awkward ratio, so the noise lattice's 97-cell repeat doesn't show."""
    a = noise2(u, v, size, size, seed) - 0.5
    b = noise2(u + 3.1, v - 1.7, size * 1.73, size * 1.73, seed + 1) - 0.5
    return 0.6 * a + 0.4 * b


def tri(x, period):
    """A triangle wave, 0 to 1 and back, period units long."""
    t = np.mod(x / period, 1.0)
    return 1 - np.abs(2 * t - 1)


def jersey_knit(u, v, p):
    # Plain knit face: columns (wales) of small V stitches. Each stitch row is a chevron, so the light falls on the
    # two arms of each V; each stitch a touch lighter or darker than the next (uneven yarn); a fine speckle under it.
    P, Q = 0.065, 0.05                                 # a wale's width (across) and a stitch's height (along)
    chev = 0.5 + 0.5 * wave(u + 0.9 * Q * tri(v, P), Q)
    stitch = noise2(u, v, Q, P, 21) - 0.5              # each stitch its own tone
    wale = 0.5 + 0.5 * wave(v, P)
    heather = noise2(u, v, 0.35, 0.06, 1) - 0.5
    return 1 - 0.07 * chev - 0.02 * wale + 0.06 * stitch + 0.035 * heather + 0.16 * speckle(u, v)


def twill_broken(u, v, p, period=0.12, strength=0.09):
    # The twill's diagonals broken into short dashes of uneven strength, as real twill's floats are (a thread over two,
    # then under): a gate along each line, its phase jittered so the lines wander off true; weft streaks across.
    a = (u + v) / math.sqrt(2)                         # across the diagonals
    b = (u - v) / math.sqrt(2)                         # along them
    jitter = 0.25 * period * (noise2(u, v, 0.4, 0.4, 22) - 0.5)
    diag = 0.5 + 0.5 * wave(a * math.sqrt(2) + jitter, period)
    gate = np.clip((noise2(a, b, period * 0.6, 0.07, 23) - 0.3) / 0.4, 0, 1)
    weft = noise2(u, v, 0.03, 0.5, 24) - 0.5           # thin streaks across the leg
    slub = noise2(u, v, 0.55, 0.045, 4) - 0.5          # thicker stretches of warp
    return 1 - strength * diag * (0.15 + 0.85 * gate) + 0.06 * weft + 0.05 * slub + 0.16 * speckle(u, v)


def denim_broken(u, v, p):
    streak = noise2(u, v, 1.6, 0.05, 5) - 0.5
    mottle = noise2(u, v, 0.9, 0.9, 6) - 0.5
    return twill_broken(u, v, p) + 0.07 * streak + 0.05 * mottle


def meshy_like(u, v, p):
    # Meshy's grain: one isotropic speckle and a faint cloud, nothing woven.
    cloud = noise2(u, v, 0.25, 0.25, 25) - 0.5
    clump = noise2(u, v, 0.06, 0.06, 26) - 0.5
    return 1 + 0.40 * speckle(u, v, 0.018) + 0.12 * clump + 0.05 * cloud


# ------------------------------------------------------------------------- sampled grain (2026-12-06), from Meshy's images
# Meshy's grain itself, cut from its images by make_swatch.py into swatches/ (patches of grain alone, a tone about 1, and
# their scale in rig units a texel), laid over the garment at that same scale. No repeat shows: the cloth is a grid of
# cells half a patch across, each taking a random patch, flip and turn, and each texel blends its four nearest cells'
# samples by tent weights, divided by the root of the weights' squares so the grain keeps its strength between cells.

TEXEL = 0.02      # the garment's texel in rig units, set by tailor.paint: the swatch is blurred to it, not aliased
SWATCHES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'swatches')
_swatch_cache = {}


def _swatch(name, texel):
    key = (name, round(texel, 4))
    if key not in _swatch_cache:
        d = np.load(os.path.join(SWATCHES, name + '.npz'))
        pt = d['patches'].astype(np.float32)
        unit = float(d['unit'])
        sigma = 0.5 * texel / unit                    # a garment texel's footprint, in swatch texels
        if sigma > 0.6:
            r = int(np.ceil(3 * sigma))
            k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
            k /= k.sum()
            for ax in (1, 2):
                pt = np.apply_along_axis(lambda x: np.convolve(np.pad(x, r, mode='reflect'), k, 'valid'), ax, pt)
        _swatch_cache[key] = (pt, unit)
    return _swatch_cache[key]


def _hash(i, j, salt):
    h = (i * 73856093) ^ (j * 19349663) ^ (salt * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    return (h ^ (h >> 16)) & 0x7fffffff


SAMPLE_CRISP = os.environ.get('TAILOR_SAMPLE_CRISP') == '1'


def sampled(u, v, name, gain=1.0, salt=7):
    """With TAILOR_SAMPLE_CRISP=1 a swatch finer than the garment's texels is drawn larger, to one swatch texel a
    garment texel, crisp, instead of blurred down to the garment's texels (where most of it fades out)."""
    if SAMPLE_CRISP:
        pt, unit = _swatch(name, 0.0)
        unit = max(unit, TEXEL)
    else:
        pt, unit = _swatch(name, TEXEL)
    n, size = pt.shape[0], pt.shape[1]
    C = size / 2.0
    X, Y = v / unit, u / unit
    i0, j0 = np.floor(X / C).astype(np.int64), np.floor(Y / C).astype(np.int64)
    acc = np.zeros(len(u), np.float32)
    w2 = np.zeros(len(u), np.float32)
    for di in (0, 1):
        for dj in (0, 1):
            ci, cj = i0 + di, j0 + dj
            dx, dy = X - ci * C, Y - cj * C               # -C..C from this cell's corner
            w = np.clip(1 - np.abs(dx) / C, 0, 1) * np.clip(1 - np.abs(dy) / C, 0, 1)
            h = _hash(ci, cj, salt)
            k = h % n
            sx, sy = dx + C, dy + C                       # 0..size within the patch
            sx = np.where((h >> 8) & 1, size - 1 - sx, sx)
            sy = np.where((h >> 9) & 1, size - 1 - sy, sy)
            turn = (h >> 10) & 1
            sx, sy = np.where(turn, sy, sx), np.where(turn, sx, sy)
            sx = np.clip(sx, 0, size - 1.001); sy = np.clip(sy, 0, size - 1.001)
            x0, y0 = sx.astype(np.int64), sy.astype(np.int64)
            fx, fy = sx - x0, sy - y0
            val = (pt[k, y0, x0] * (1 - fx) * (1 - fy) + pt[k, y0, x0 + 1] * fx * (1 - fy)
                   + pt[k, y0 + 1, x0] * (1 - fx) * fy + pt[k, y0 + 1, x0 + 1] * fx * fy)
            acc += w * val
            w2 += w * w
    return 1 + gain * acc / np.sqrt(np.maximum(w2, 1e-6))


NORMALS = None    # the garment's texel normals, set by tailor.paint, for sampled3


def sampled3(p, name, gain=1.0):
    """A swatch laid on the cloth in 3D, not by pattern piece: three projections (seen from the side, the front and
    above) blended by how far the cloth faces each, the blend keeping the grain's strength. For grain with no
    direction (Meshy's): no stretch where a pattern piece's chart is stretched, and no join between pieces."""
    n = NORMALS if NORMALS is not None and len(NORMALS) == len(p) else np.tile([0.0, -1.0, 0.0], (len(p), 1))
    w = np.abs(n) ** 4
    w /= w.sum(1, keepdims=True)
    acc = np.zeros(len(p), np.float32)
    w2 = np.zeros(len(p), np.float32)
    for k, (a, b) in enumerate(((1, 2), (0, 2), (0, 1))):
        on = w[:, k] > 0.01
        if not on.any():
            continue
        g = np.zeros(len(p), np.float32)
        g[on] = sampled(p[on, b], p[on, a], name, salt=11 + k) - 1
        acc += w[:, k] * g
        w2 += w[:, k] ** 2
    return 1 + gain * acc / np.sqrt(np.maximum(w2, 1e-6))


def jersey_meshy(u, v, p):
    return sampled3(p, 'meshy_Tanktop')


def denim_meshy(u, v, p):
    streak = noise2(u, v, 1.6, 0.05, 5) - 0.5
    mottle = noise2(u, v, 0.9, 0.9, 6) - 0.5
    return sampled3(p, 'meshy_Pants', gain=1.3) + 0.05 * streak + 0.04 * mottle


# ---------------------------------------------------------------------- each garment's grain (2026-12-06, Maru's three)
# Maru picked three grains for plain cloth: the strong broken twill, Meshy's shirt grain and Meshy's trouser grain
# (sampled from its old images), one a garment for variety. The plain cloth kinds below take the garment's pick
# (GARMENT, set by tailor.paint); the special fabrics (satin, sheer, waffle, hide, damask, seigaiha, nylon) and leather
# keep their own, as do garments not listed. TAILOR_GRAIN=old paints the grains from before.

GARMENT = None
PLAIN_CLOTH = ('jersey', 'rib', 'poplin', 'twill', 'denim', 'canvas', 'wool')
GRAIN_OF = {}
for _names, _grain in (
        ('Pants Shorts ShortShorts Jacket FlakJacket KidRomper Duster FlakVest CE_CompositeVest', 'twill'),
        ('BasicShirt Tanktop CropTop BabyRomper Bra Leotard Socks Underwear CollarShirt ShirtRuffle Dress DressShort '
         'DressMini DressMidi DressLong SleevelessDress SleevelessDressShort SleevelessDressMini SleevelessDressMidi '
         'SleevelessDressLong', 'meshy_shirt'),
        ('Skirt SkirtMini SkirtMidi SkirtMedium SkirtLong LabCoat Burka Cape Robe Vacsuit Chestwrap', 'meshy_pants')):
    for _n in _names.split():
        GRAIN_OF[_n] = _grain


def _picked(kind, own):
    def grain(u, v, p):
        pick = GRAIN_OF.get(GARMENT)
        if pick == 'twill':
            return denim_broken(u, v, p) if kind == 'denim' else twill_broken(u, v, p)
        if pick == 'meshy_shirt':
            return sampled3(p, 'meshy_Tanktop')
        if pick == 'meshy_pants':
            return sampled3(p, 'meshy_Pants', gain=1.3)
        return own(u, v, p)
    return grain


GRAIN = os.environ.get('TAILOR_GRAIN', '')
if GRAIN == 'knit':
    FABRICS.update(jersey=jersey_knit, denim=denim_broken)
elif GRAIN == 'meshy':
    FABRICS.update(jersey=meshy_like, denim=meshy_like)
elif GRAIN == 'sampled':        # Meshy's own grain on both
    FABRICS.update(jersey=jersey_meshy, denim=denim_meshy)
elif GRAIN == 'sampled_twill':  # Meshy's grain on knits, the broken twill on denim
    FABRICS.update(jersey=jersey_meshy, denim=denim_broken)
elif GRAIN != 'old':
    for _k in PLAIN_CLOTH:
        FABRICS[_k] = _picked(_k, FABRICS[_k])
