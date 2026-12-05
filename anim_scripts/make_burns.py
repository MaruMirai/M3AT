# Paints the burn row of the wound sheet's source (Models/injuries2.png, painted on white, CELL px cells) with three
# burns edited from the first painted ones (Models/burns_painted.png, their two cells as painted), then key_wounds.py
# makes the sheet the game reads from it:
#   python3 anim_scripts/make_burns.py Models/injuries2.png
#   python3 anim_scripts/key_wounds.py Models/injuries2.png "M3AT: Maru's 3D Animated Toons/Models/wounds.png"
# The painted burns were thin veined streaks, which read as cuts on the chibi. Each is kept as the burn's shape and
# texture and made into a burn round it (edit): its strong core spread out (WIDEN px) into a patch with a roughened edge,
# a soft reddened ring (ERYTHEMA) round a shallow pink burn (SHALLOW), raw mottled flesh inside (RAW) with an edge of
# lifted pale skin (PEEL), charred crust (CHAR) where the painting is darkest and in patches, blisters (BLISTER) on
# the shallow edge, and the old painting laid back over it at KEEP. The third is the first, mirrored and turned.
# 2026-12-04 Maru chose this ("medium edit") over the old streaks recoloured, lighter and heavier edits and burns made
# from noise alone (a round blotch: clearest when small, but unlike the rest of the painted sheet).
# Wounds.Cells' burn entry names the cells (BURN_CELLS).
import sys

import numpy as np
from PIL import Image, ImageFilter

CELL = 256
ROW = 1   # the burn row, from the top
PAINTED = 'Models/burns_painted.png'   # the first burns, two cells, as painted (from the repository's root)
# Each cell: its column, then the painted cell it is made from, mirrored and turned (degrees) or not, and its seed.
BURN_CELLS = [(0, 0, False, 3), (1, 1, False, 8), (2, 0, True, 21)]
WIDEN = 14   # px as painted that the patch spreads past the painting's core
CHAR = 0.45   # how much of the raw flesh is crust, about
KEEP = 0.6   # how strongly the old painting shows over the new layers
SHRINK = 0.8   # the painting's size in its cell, so the patch spread round it stays inside
TURN = 35.0   # degrees the mirrored one is turned

ERYTHEMA = np.array([210, 120, 104]) / 255   # reddened skin round it
SHALLOW = np.array([214, 128, 112]) / 255    # a shallow burn: pink, the skin still there
RAW_DARK = np.array([122, 30, 30]) / 255     # raw flesh, mottled between these
RAW_LIGHT = np.array([190, 70, 62]) / 255
PEEL = np.array([232, 208, 188]) / 255       # skin lifted at the raw edge
BLISTER = np.array([238, 206, 160]) / 255
BLISTER_SHADE = np.array([140, 60, 46]) / 255
CHAR_DARK = np.array([52, 36, 30]) / 255   # crust: dark greyish brown, not black, so it isn't read as a hole
CHAR_LIGHT = np.array([110, 72, 54]) / 255
GLOSS = np.array([255, 232, 220]) / 255
EDGE_CLEAR = 0.88   # share of the cell's half-width out to which it is painted, faded to nothing at the edge


def noise(random, size, scales=(4, 8, 16, 32), falloff=0.55):
    """Smooth fractal noise over a size-square, about -1 to 1."""
    out = np.zeros((size, size))
    weight, total = 1.0, 0.0
    for s in scales:
        coarse = Image.fromarray(random.uniform(-1, 1, (s, s)).astype(np.float32), 'F')
        out += weight * np.asarray(coarse.resize((size, size), Image.BICUBIC)).astype(np.float64)
        total += weight
        weight *= falloff
    return out / total


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def over(base, colour, alpha):
    """colour laid over base by alpha (per pixel)."""
    return base * (1 - alpha[..., None]) + colour * alpha[..., None]


def blur(a, r):
    im = Image.fromarray((np.clip(a, 0, 1) * 255).round().astype(np.uint8), 'L').filter(ImageFilter.GaussianBlur(r))
    return np.asarray(im).astype(np.float64) / 255


def painted_cell(column, mirrored):
    """A painted burn on white, shrunk into the middle of its cell (and mirrored and turned), as floats."""
    cell = Image.open(PAINTED).convert('RGB').crop((column * CELL, 0, (column + 1) * CELL, CELL))
    a = np.asarray(cell).copy()
    a[:6, :], a[-6:, :], a[:, :6], a[:, -6:] = 255, 255, 255, 255   # strays from the next cell over, at the edge
    cell = Image.fromarray(a)
    small = cell.resize((int(CELL * SHRINK), int(CELL * SHRINK)), Image.LANCZOS)
    cell = Image.new('RGB', (CELL, CELL), (255, 255, 255))
    cell.paste(small, ((CELL - small.width) // 2, (CELL - small.height) // 2))
    if mirrored:
        # Turned after shrinking, so none of it is turned out past the cell.
        cell = cell.transpose(Image.FLIP_LEFT_RIGHT).rotate(TURN, resample=Image.BICUBIC, fillcolor=(255, 255, 255))
    return np.asarray(cell).astype(np.float64) / 255


def edit(old, seed):
    """A burn made round a painted one (old, on white, floats), as an image on white."""
    random = np.random.RandomState(seed)
    n = CELL
    alpha = np.clip(np.max(1 - old, axis=-1), 0, 1)   # the painting, colour to alpha
    rows, cols = np.indices((n, n)).astype(np.float64)
    y, x = (rows - (n - 1) / 2) / (n / 2), (cols - (n - 1) / 2) / (n / 2)
    # The patch: the painting's strong core (not its faint haze) spread out, its edge roughened.
    core = smooth((alpha - 0.25) / 0.35)
    spread = blur(core, WIDEN)
    spread /= max(spread.max(), 1e-6)
    level = spread + 0.18 * noise(random, n, (6, 12, 24)) + 0.05 * noise(random, n, (32, 64))
    image = np.ones((n, n, 3))
    ring = smooth((level - 0.02) / 0.2) * 0.6 * smooth(0.55 + 0.8 * noise(random, n, (6, 12, 24)))
    image = over(image, ERYTHEMA, ring)
    patch = smooth((level - 0.3) / 0.05)
    shallow = SHALLOW * (0.9 + 0.15 * noise(random, n, (16, 32, 64)))[..., None]
    image = over(image, shallow, 0.85 * patch)
    raw = smooth((level - 0.5 - 0.18 * noise(random, n, (5, 10, 20))) / 0.05) * patch
    mottle = smooth(0.5 + 0.9 * noise(random, n, (6, 12, 24, 48)))
    flesh = RAW_DARK * (1 - mottle[..., None]) + RAW_LIGHT * mottle[..., None]
    image = over(image, flesh, raw)
    lip = smooth(1 - np.abs(raw - 0.35) / 0.3) * smooth(0.45 + 2.0 * noise(random, n, (8, 16, 32)))
    image = over(image, PEEL, 0.8 * lip * patch)
    # Crust where the painting is darkest (its veins and middle) and in patches of the raw flesh.
    dark = 1 - old.mean(axis=-1)
    crust = smooth((0.6 * dark / max(dark.max(), 1e-6) + 0.5 * noise(random, n, (6, 12, 24, 48)) - (0.75 - 0.6 * CHAR)) / 0.08) * raw
    tone_t = smooth(0.5 + noise(random, n, (12, 24)))
    tone = CHAR_LIGHT * (1 - tone_t[..., None]) + CHAR_DARK * tone_t[..., None]
    image = over(image, tone, 0.9 * crust)
    # The painting back over it: its veins and streaks as the burn's own texture.
    image = over(image, old, KEEP * alpha)
    # A few blisters on the shallow edge: soft, see-through, shaded below and glossed above.
    placed, want = 0, random.randint(2, 4)
    for _try in range(300):
        if placed >= want:
            break
        by, bx = random.uniform(0.15, 0.85, 2) * n
        iy, ix = int(by), int(bx)
        if not (patch[iy, ix] > 0.9 and raw[iy, ix] < 0.3):
            continue
        placed += 1
        br = random.uniform(0.022, 0.04) * n
        d = np.sqrt((rows - by) ** 2 + ((cols - bx) * 0.85) ** 2) / br
        dome = smooth((1.0 - d) / 0.35)
        shade = smooth((1.3 - np.sqrt((rows - by - 0.35 * br) ** 2 + (cols - bx) ** 2) / br) / 0.35) * (1 - dome)
        image = over(image, BLISTER_SHADE, 0.45 * shade)
        image = over(image, BLISTER, 0.6 * dome)
        gloss = smooth((0.3 - np.sqrt((rows - by + 0.4 * br) ** 2 + (cols - bx + 0.3 * br) ** 2) / br) / 0.2)
        image = over(image, np.ones(3), 0.7 * gloss)
    # Wet gloss: a few soft light streaks on the raw flesh.
    wet = smooth((noise(random, n, (8, 16, 32)) - 0.4) / 0.15) * raw * 0.3
    image = over(image, GLOSS, wet)
    # Faded out short of the cell's edge, so nothing is cut off square.
    fade = smooth((EDGE_CLEAR - np.maximum(np.abs(x), np.abs(y))) / 0.15)
    image = 1 - (1 - image) * fade[..., None]
    return Image.fromarray((np.clip(image, 0, 1) * 255).round().astype(np.uint8), 'RGB').filter(ImageFilter.GaussianBlur(0.6))


def main(path):
    sheet = Image.open(path).convert('RGBA')
    for column, painted, mirrored, seed in BURN_CELLS:
        sheet.paste(edit(painted_cell(painted, mirrored), seed).convert('RGBA'), (column * CELL, ROW * CELL))
    sheet.save(path)
    print('painted', len(BURN_CELLS), 'burns into', path)


if __name__ == '__main__':
    main(sys.argv[1])
