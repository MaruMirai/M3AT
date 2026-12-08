"""Paints a flat beard of our own from the coverage of the game's flat beard texture (HairBuilder.FlatFace's output, in
the face patch's layout): smoothed silhouette, strands along a flow field (LIC), tufted tips where strands end, a soft
fade where the beard starts on the cheek, a hair-tone rim instead of black ink, toon shading. Grey (the shader
multiplies by the hair colour) with alpha.
python3 paint_beard.py in.flat.png out.png"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

N = 512
EYE_ROW = (70.6 / 128) * N          # Facial Animation's eye line, rows from the top
MOUTH_ROW = EYE_ROW + 0.072 * N     # about where FA's mouth sits (face_ctx.png), rows from the top
MID = N / 2
P = dict(
    smooth=float(os.environ.get("SMOOTH", "2.5")),     # texels the silhouette is smoothed over
    tip=float(os.environ.get("TIP", "0.55")),          # how far tufts reach at the strands' ends (field units)
    fade=float(os.environ.get("FADE", "6")),           # texels the cheek edge fades over
    rim=float(os.environ.get("RIM", "0.5")),          # the rim's tone (1 = the hair colour)
    shadow=float(os.environ.get("SHADOW", "0.72")),    # the shadow band's tone
    strand=float(os.environ.get("STRAND", "0.16")),    # strands' strength
    seed=int(os.environ.get("SEED", "3")),
)


def blur(a, r):
    """Separable Gaussian blur, sigma r texels, edges clamped."""
    k = int(np.ceil(r * 3))
    t = np.arange(-k, k + 1)
    w = np.exp(-0.5 * (t / r) ** 2)
    w /= w.sum()
    p = np.pad(a, k, mode="edge")
    p = sum(w[i] * p[:, i:i + a.shape[1] + 0] if False else w[i] * p[:, i:i + p.shape[1] - 2 * k] for i in range(2 * k + 1))
    p = sum(w[i] * p[i:i + p.shape[0] - 2 * k, :] for i in range(2 * k + 1))
    return p


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def flow_field(mid=None, mouth_row=None, k=1.0):
    """Unit directions (dx, dy), image rows down: the moustache sweeps out and a little down from the philtrum, the
    chin and jaw hang down and a little outward, sideburns straight down."""
    mid = MID if mid is None else mid
    mouth_row = MOUTH_ROW if mouth_row is None else mouth_row
    y, x = np.mgrid[0:N, 0:N].astype(np.float64)
    off = (x - mid) / (N * 0.12 * k)                 # across the face, about +-1 at the mouth's corners
    moust = np.exp(-((y - (mouth_row - 6 * k)) / (16 * k)) ** 2)   # the moustache's band
    dx = np.tanh(off * 2) * (0.12 + 1.6 * moust)
    dy = np.ones_like(x) * (1 - 0.55 * moust)
    n = np.hypot(dx, dy)
    return dx / n, dy / n


def lic(noise, dx, dy, steps=14, step=1.0):
    """Line integral convolution: each texel the mean of the noise along the field through it, both ways."""
    y0, x0 = np.mgrid[0:N, 0:N].astype(np.float64)
    acc = noise.copy()
    w = 1.0
    for sgn in (1, -1):
        x, y = x0.copy(), y0.copy()
        for k in range(steps):
            xi = np.clip(np.round(x).astype(int), 0, N - 1)
            yi = np.clip(np.round(y).astype(int), 0, N - 1)
            x = x + sgn * step * dx[yi, xi]
            y = y + sgn * step * dy[yi, xi]
            xi = np.clip(np.round(x).astype(int), 0, N - 1)
            yi = np.clip(np.round(y).astype(int), 0, N - 1)
            wk = 1 - k / steps
            acc += noise[yi, xi] * wk
            w += wk
    return acc / w


SKIN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "M3AT: Maru's 3D Animated Toons/Models/chibi/skin.txt")
FACE_RAISE = -0.006


def patch_cover():
    """1 on the texels the face patch's triangles cover (as the patch reads the texture: v moved by FaceRaise)."""
    from PIL import ImageDraw
    uv, tri = {}, []
    for line in open(SKIN_FILE):
        t = line.split()
        if not t:
            continue
        if t[0] == "key":
            break
        if t[0] == "fv":
            uv[int(t[1])] = (float(t[2]) * N, (1 - (float(t[3]) - FACE_RAISE)) * N)
        elif t[0] == "ff":
            tri.append(tuple(int(x) for x in t[1:4]))
    im = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(im)
    for a, b, c in tri:
        d.polygon([uv[a], uv[b], uv[c]], fill=255)
    return np.asarray(im, dtype=np.float64) / 255


def fill_holes(cover, most=None):
    """Clear patches of the coverage closed off from the texture's border (holes) filled, those up to `most` texels
    (all with None): the art's inner gaps and specks go, a ring round the mouth (Circle) stays a ring."""
    from PIL import ImageDraw
    im = Image.fromarray(((1 - cover) * 255).astype(np.uint8), "L")
    pad = Image.new("L", (N + 2, N + 2), 255)
    pad.paste(im, (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 0)
    holes = np.asarray(pad, dtype=np.uint8)[1:-1, 1:-1] == 255
    out = cover.copy()
    if most is None:
        out[holes] = 1
        return out
    # A hole is kept where a disc `most` texels across fits in it (and as far round as that disc reaches).
    r = max(1, int(most))
    hm = Image.fromarray((holes * 255).astype(np.uint8), "L")
    core = hm.filter(ImageFilter.MinFilter(2 * (r // 2) + 1))
    kept = np.asarray(core.filter(ImageFilter.MaxFilter(2 * (r // 2) + 1)), dtype=np.uint8) > 127
    out[holes & ~kept] = 1
    return out


def paint(src):
    a = np.asarray(Image.open(src).convert("RGBA").resize((N, N), Image.BILINEAR), dtype=np.float64) / 255
    return paint_cover(a[..., 3], patch_cover(), MID, MOUTH_ROW, 1.0, edge_fade=os.environ.get("EDGEFADE", "0") == "1")


def paint_cover(alpha_in, room, mid, mouth_row, k, edge_fade=False):
    """Paints the art's alpha (laid out with the face's middle at column mid, the mouth at mouth_row,
    k times the face texture's texels a cell. room: 1 where the surface is."""
    # Solid where the art is (most of a beard); stubble where a broad stretch of it is only part see-through (the
    # game's stubble is a dark shadow at about half alpha), not the thin soft edge round solid art.
    solid = (alpha_in > 0.72).astype(np.float64) * room
    partial = ((alpha_in > 0.15) & (alpha_in <= 0.72)).astype(np.float64) * room
    broad = smoothstep(0.55, 0.8, blur(partial, 3 * k)) * (1 - smoothstep(0.2, 0.5, blur(solid, 2 * k)))
    cover = fill_holes(solid, most=9 * k)
    S = blur(cover, P["smooth"] * k)
    if edge_fade:
        S = S * smoothstep(0.55, 0.95, blur(room, 7 * k))
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    MID, MOUTH_ROW = mid, mouth_row
    # The mouth left open, so Facial Animation's mouth (and its expressions) shows through any beard over it.
    mouth = ((xx - MID) / (17 * k)) ** 2 + ((yy - MOUTH_ROW) / (6.5 * k)) ** 2
    if os.environ.get("CARVE", "0") == "1":
        S = S * smoothstep(0.7, 1.3, mouth)
    dx, dy = flow_field(mid, mouth_row, k)
    rng = np.random.default_rng(P["seed"])
    clump = lic(blur(rng.random((N, N)), 2.0 * k), dx, dy, steps=int(12 * k))
    clump = (clump - clump.mean()) / (clump.std() + 1e-9)
    strokes = lic(blur(rng.random((N, N)), 1.0 * k), dx, dy, steps=int(9 * k))
    strokes = (strokes - strokes.mean()) / (strokes.std() + 1e-9)
    gy, gx = np.gradient(blur(S, 2.5 * k))
    gl = np.hypot(gx, gy) + 1e-9
    nx, ny = -gx / gl, -gy / gl
    exits = np.clip(nx * dx + ny * dy, -1, 1)
    tips = smoothstep(0.1, 0.6, exits)               # 1 where strands end: tufts, rim
    enters = smoothstep(0.2, 0.7, -exits)            # 1 where the beard starts on the skin: soft
    Sx = S + tips * P["tip"] * 0.22 * clump
    hard = smoothstep(0.44, 0.56, Sx)
    soft = smoothstep(0.3, 0.75, blur(S, P["fade"] * k))
    alpha = hard * (1 - enters) + np.minimum(hard, soft) * enters
    deep = smoothstep(0.5, 0.97, blur(hard, 3.0 * k))     # 0 at the edge, 1 a few texels in
    # Toon tones, stepped: base, a shadow band toward the strands' ends and under the moustache, the rim at the ends,
    # a few darker strokes along the strands, a highlight on the upper middle of each mass.
    BASE, LIGHT = float(os.environ.get("BASE", "0.84")), 1.0
    tone = np.full((N, N), BASE)
    shade = np.clip((1 - deep) * tips * 1.6 + 0.9 * np.exp(-((yy - (MOUTH_ROW + 5 * k)) / (5 * k)) ** 2) * (np.abs(xx - MID) < 40 * k), 0, 1)
    tone = np.where(shade > 0.45, P["shadow"], tone)
    light = deep * (1 - tips) * smoothstep(0.6, 1.4, clump)
    tone = np.where((light > 0.5) & (shade < 0.45), LIGHT, tone)
    stroke = (strokes > 1.25) & (deep > 0.3)
    tone = np.where(stroke, np.minimum(tone, P["shadow"] + 0.04), tone)
    rim = (deep < float(os.environ.get("RIMW", "0.38"))) & (tips > 0.25)
    tone = np.where(rim, P["rim"], tone)
    tone = blur(tone, 0.6 * k)                           # just enough to take the steps' pixels off
    # Stubble: fine dark specks, densest in the middle of its stretch, faded at its edges.
    if broad.max() > 0:
        speck = blur(rng.random((N, N)), 0.55 * k)
        speck = (speck - speck.mean()) / (speck.std() + 1e-9)
        dots = smoothstep(-0.2, 0.9, speck)
        body = smoothstep(0.0, 1.0, blur(broad, 2.5 * k))
        st_alpha = float(os.environ.get("STUBBLE", "0.75")) * body * (0.45 + 0.55 * dots)
        st_tone = 0.42
        tone = np.where(alpha > st_alpha, tone, st_tone)
        alpha = np.maximum(alpha, st_alpha)
    out = np.zeros((N, N, 4))
    out[..., :3] = np.clip(tone, 0, 1)[..., None]
    out[..., 3] = np.where(alpha < 0.1, 0, alpha)
    return out


def main():
    out = paint(sys.argv[1])
    Image.fromarray((out * 255).astype(np.uint8), "RGBA").save(sys.argv[2])


if __name__ == "__main__":
    main()
