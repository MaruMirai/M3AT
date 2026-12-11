"""The art's shading and colours baked onto the mass's strips (mass2.py's "bake"): each strip gets a tile of its own
in a TEX2-square atlas (the shared lock texture kept in the bottom-left quarter for every other part), and each texel
of it the lock pattern times the art's colour at that place relative to the style's own hair: sampled in each sprite
that faces the place (weighted by how squarely), the outline ink left out (only pixels INK_PX inside the art's edge are
read; nearer the edge the texel is left plain). So the art's inner lines (where locks part, strands, dreadlocks' ropes),
dark headbands and ribbons and two-tone colouring come through, multiplied by the hair colour in the game as the
lock texture is. Colours are read from the player's sprites at build time, as the hull builder does; none are kept.

Strips only: their texture places are a rectangle each (u across, v along). Tubes, buns, spikes and the under-layer
keep the plain lock texture (their places repeat round them).
"""
import math
import numpy as np

import kit as K
import score as S
import fit as FIT

TEX2 = 1024
TILE = (64, 128)       # texels across and along a strip's tile
INK_PX = 6             # pixels inside the art's edge from which it is read
ART_MIX = 0.85         # how much of the art's lightness is taken (1 all, 0 none)
LOW, HIGH = 0.3, 1.5   # the art's relative colour held to this
DARK_FROM = 0.72      # the art's lightness over the hair's under which it darkens the texture
DARK_FULL = 0.45
DARK_LEAST = 40       # pixels: a smaller dark area is left out
THICK_PX = 3          # a dark area must be wider than twice this to be taken
TINT_DEAD = 0.12      # a colour this near the hair's own is taken as the hair's
SEE = 0.25             # least share of a place's normal toward a sprite for it to be read there


def reference(art_rgb, inner):
    """The style's own hair colour in a sprite: the median of its inner pixels."""
    px = art_rgb[inner]
    if len(px) < 20:
        return None
    return np.median(px, axis=0)


def load_art(prefix):
    out = {}
    for view, name in zip((0, 1, 2), ('south', 'east', 'north')):
        p = prefix + '_' + name + '.rgba'
        try:
            px = np.frombuffer(open(p, 'rb').read(), np.uint8).reshape(256, 256, 4).astype(float)
        except OSError:
            continue
        m = px[..., 3] >= 128
        inner = FIT.erode(m, INK_PX)
        ref = reference(px[..., :3], inner)
        if ref is None:
            continue
        ref = np.maximum(ref, 8.0)
        # Per pixel, what is taken from the art: darkness only where it is a thick dark area (an opening of the
        # darks: a headband, a ribbon), not a line (lines landed on the 3D hair as streaks, the art's 3D shape not
        # being ours); and a colour clearly off the hair's.
        rel = px[..., :3] / ref
        lum = rel.mean(-1)
        dark = inner & (lum < DARK_FROM)
        thick = dark.copy()
        for _ in range(THICK_PX):
            thick = FIT.erode(thick, 1)
        from arttails import dilate
        thick = dilate(thick, THICK_PX) & dark
        # And not a speck.
        from arttails import components
        for comp in components(thick):
            if len(comp) < DARK_LEAST:
                thick[comp[:, 0], comp[:, 1]] = False
        g = np.where(thick, np.clip((DARK_FROM - lum) / (DARK_FROM - DARK_FULL), 0, 1), 0.0)
        f_dark = 1 - g * (1 - np.clip(lum, LOW, 1))
        tint = rel / np.maximum(lum, 1e-3)[..., None]
        tint = 1 + np.sign(tint - 1) * np.maximum(np.abs(tint - 1) - TINT_DEAD, 0)
        fimg = np.clip(f_dark[..., None] * tint, LOW, HIGH)
        out[view] = (fimg, inner, None)
    return out


def art_factor(fr, art, P, N):
    """Per place (P, normals N): the art's colour over the hair's own, per channel, 1 where no sprite reads it."""
    acc = np.zeros((len(P), 3))
    wsum = np.zeros(len(P))
    for view, (rgb, inner, ref) in art.items():
        if view == 0:
            w = N[:, 2]
        elif view == 2:
            w = -N[:, 2]
        else:
            w = np.abs(N[:, 0])
        w = np.where(w > SEE, w, 0.0)
        if not w.any():
            continue
        X, Y, _ = S.project(fr, fr['rows'], P, view)
        xi = np.clip(np.round(X).astype(int), 0, 255)
        yi = np.clip(np.round(Y).astype(int), 0, 255)
        ok = inner[yi, xi] & (w > 0)
        f = rgb[yi, xi]
        acc += np.where(ok[:, None], f * w[:, None], 0)
        wsum += np.where(ok, w, 0)
    out = np.ones((len(P), 3))
    have = wsum > 0
    out[have] = acc[have] / wsum[have, None]
    return 1 + ART_MIX * (out - 1)


def bake(kit, fr, prefix, base_tex, ranges):
    """Rewrites kit's texture places for the strip parts (ranges: (vstart, vcount, fstart, fcount) each) into tiles of
    a new atlas, every other place into the shared texture's quarter; returns the atlas (rows top first, RGBA uint8)."""
    art = load_art(prefix)
    V = np.array(kit.verts)
    N = np.array(kit.norms)
    UV = np.array(kit.uvs, float)
    F = np.array(kit.faces)
    base = base_tex[::-1].astype(float) / 255   # rows bottom first, as v runs
    bs = base.shape[0]
    atlas = np.zeros((TEX2, TEX2, 4))
    atlas[..., 3] = 1.0
    half = TEX2 // 2
    # The shared texture in the bottom-left quarter, scaled to it.
    idx = (np.arange(half) * bs / half).astype(int)
    atlas[:half, :half] = base[idx][:, idx]
    atlas[half:, :, :3] = 0.8
    atlas[:half, half:, :3] = 0.8
    written = np.zeros((TEX2, TEX2), bool)
    written[:half, :half] = True
    newUV = UV * 0.5
    # Tiles in the other three quarters.
    tiles = []
    for qx, qy in ((1, 0), (0, 1), (1, 1)):
        for ty in range(half // TILE[1]):
            for tx in range(half // TILE[0]):
                tiles.append((qx * half + tx * TILE[0], qy * half + ty * TILE[1]))
    def sample_base(uv):
        x = np.clip((uv[:, 0] * bs).astype(int), 0, bs - 1)
        y = np.clip((uv[:, 1] * bs).astype(int), 0, bs - 1)
        return base[y, x, :3]
    done = 0
    for (vs, vc, fs, fc) in ranges:
        if done >= len(tiles) or vc == 0 or not art:
            break
        ox, oy = tiles[done]
        done += 1
        uv = UV[vs:vs + vc]
        lo, hi = uv.min(0), uv.max(0)
        span = np.maximum(hi - lo, 1e-6)
        # Its places in the tile, a texel in from its edges (no bleeding from the next tile).
        tu = ox + 1 + (uv[:, 0] - lo[0]) / span[0] * (TILE[0] - 2)
        tv = oy + 1 + (uv[:, 1] - lo[1]) / span[1] * (TILE[1] - 2)
        newUV[vs:vs + vc, 0] = tu / TEX2
        newUV[vs:vs + vc, 1] = tv / TEX2
        # Each texel of the tile from the triangle over it.
        for f in F[fs:fs + fc]:
            a, b, c = f
            xa, xb, xc = tu[a - vs], tu[b - vs], tu[c - vs]
            ya, yb, yc = tv[a - vs], tv[b - vs], tv[c - vs]
            x0, x1 = int(math.floor(min(xa, xb, xc))) - 1, int(math.ceil(max(xa, xb, xc))) + 1
            y0, y1 = int(math.floor(min(ya, yb, yc))) - 1, int(math.ceil(max(ya, yb, yc))) + 1
            x0, y0 = max(x0, ox), max(y0, oy)
            x1, y1 = min(x1, ox + TILE[0] - 1), min(y1, oy + TILE[1] - 1)
            den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
            if abs(den) < 1e-9 or x0 > x1 or y0 > y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l1 = ((yb - yc) * (gx - xc) + (xc - xb) * (gy - yc)) / den
            l2 = ((yc - ya) * (gx - xc) + (xa - xc) * (gy - yc)) / den
            l3 = 1 - l1 - l2
            # A little outside the triangle too, so the edges between triangles have no gaps.
            ins = (l1 >= -0.15) & (l2 >= -0.15) & (l3 >= -0.15)
            if not ins.any():
                continue
            L = np.stack([l1[ins], l2[ins], l3[ins]], 1)
            L = np.clip(L, 0, None)
            L /= L.sum(1, keepdims=True)
            P = L @ V[[a, b, c]]
            Nn = L @ N[[a, b, c]]
            Nn /= np.linalg.norm(Nn, axis=1, keepdims=True) + 1e-12
            ouv = L @ UV[[a, b, c]]
            col = sample_base(ouv) * art_factor(fr, art, P, Nn)
            yy, xx = (gy[ins] - 0.5).astype(int), (gx[ins] - 0.5).astype(int)
            atlas[yy, xx, :3] = np.clip(col, 0, 1)
            written[yy, xx] = True
    # Texels no triangle wrote (between them, at a tile's edge) from their written neighbours, a few rounds.
    for _ in range(4):
        hole = ~written
        if not hole.any():
            break
        acc = np.zeros((TEX2, TEX2, 3))
        cnt = np.zeros((TEX2, TEX2))
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            w = np.roll(written, (dy, dx), (0, 1))
            acc += np.where(w[..., None], np.roll(atlas[..., :3], (dy, dx), (0, 1)), 0)
            cnt += w
        fill = hole & (cnt > 0)
        atlas[fill, :3] = acc[fill] / cnt[fill, None]
        written |= fill
    kit.uvs = [tuple(t) for t in newUV]
    return (atlas[::-1] * 255).astype(np.uint8), done
