"""Cuts a fabric swatch out of a garment's own image (Meshy's, from before the tailor), for fabric.sampled to lay over
other garments: the grain alone, as a tone multiplier about 1, at the image's own scale in rig units.

    python3 anim_scripts/tailor/make_swatch.py <garment.glb> <out.npz> [--n 8] [--size 128]

Patches are size texels square, wholly on the garment (inside its triangles' UVs), and picked as the cleanest: no ink
lines or seams (texels far from their surroundings), little shading (the image's light, at a larger scale) and no
stretch (the grain as strong across as along; where Meshy's UVs stretch, its grain runs in streaks). Each patch keeps
only the grain: the image over its own blur at BLUR texels, less 1. Meshy's garments from before the tailor are in git:
`git show <commit>:Models/garments/<name>.glb > file`.
"""
import io
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import glb_edit as G

BLUR = 6          # texels: what is broader than this is shading, not grain
LINE = 0.15       # a texel this far from its surroundings is a drawn line


def blur(a, r):
    a = np.asarray(a, np.float32)
    k = np.exp(-0.5 * (np.arange(-3 * r, 3 * r + 1) / r) ** 2)
    k /= k.sum()
    for ax in (0, 1):
        a = np.apply_along_axis(lambda x: np.convolve(np.pad(x, 3 * r, mode='reflect'), k, 'valid'), ax, a)
    return a


def main():
    a = sys.argv[1:]
    n, size = 8, 128
    if '--n' in a:
        i = a.index('--n'); n = int(a[i + 1]); del a[i:i + 2]
    if '--size' in a:
        i = a.index('--size'); size = int(a[i + 1]); del a[i:i + 2]
    src, out = a
    j, b = G.read_glb(src)
    prim = j['meshes'][[nd for nd in j['nodes'] if 'mesh' in nd][0]['mesh']]['primitives'][0]
    img = Image.open(io.BytesIO(G.view_bytes(j, b, j['images'][G.image_of(j, prim)]['bufferView']))).convert('L')
    im = np.asarray(img, np.float32) / 255
    H = im.shape[0]
    P = G.read_accessor(j, b, prim['attributes']['POSITION'])
    UV = G.read_accessor(j, b, prim['attributes']['TEXCOORD_0'])
    I = G.read_accessor(j, b, prim['indices']).reshape(-1, 3)
    t = P[I]
    a3 = 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    q = UV[I] * H
    a2 = 0.5 * np.abs((q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1])
                      - (q[:, 2, 0] - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1]))
    ok = a2 > 1
    unit = float(np.sqrt(np.median(a3[ok] / a2[ok])))     # rig units a texel
    mask = Image.new('L', (H, H), 0)
    d = ImageDraw.Draw(mask)
    for tri in q:
        d.polygon([tuple(p) for p in tri], fill=255)
    cov = np.asarray(mask) > 0
    grain = im / np.maximum(blur(im, BLUR), 1e-3) - 1
    lines = blur((np.abs(grain) > LINE).astype(np.float32), 4)
    shade = blur(im, 16)
    gx = np.abs(np.diff(grain, axis=1))[:-1, :]
    gy = np.abs(np.diff(grain, axis=0))[:, :-1]
    cands = []
    for y in range(0, H - size, size // 4):
        for x in range(0, H - size, size // 4):
            if not cov[y:y + size, x:x + size].all():
                continue
            g = grain[y:y + size, x:x + size]
            if g.std() < 0.01:                              # flat: no grain painted here
                continue
            # Each quarter must have the grain of the others, as strong and as even across as along: a patch over
            # two UV islands, or over a stretched stretch of one, differs between its quarters.
            h = size // 2
            qs, st = [], []
            for qy in (y, y + h):
                for qx in (x, x + h):
                    ex, ey = gx[qy:qy + h - 1, qx:qx + h - 1].mean(), gy[qy:qy + h - 1, qx:qx + h - 1].mean()
                    st.append(abs(np.log(ex / ey)))
                    qs.append(grain[qy:qy + h, qx:qx + h].std())
            if max(st) > 0.25 or max(qs) / min(qs) > 1.3:
                continue
            score = lines[y:y + size, x:x + size].max() * 3 + shade[y:y + size, x:x + size].std() * 2 + max(st)
            cands.append((score, y, x))
    cands.sort()
    picked = []
    for s, y, x in cands:                                   # no two overlapping
        if all(abs(y - py) >= size or abs(x - px) >= size for _, py, px in picked):
            picked.append((s, y, x))
        if len(picked) == n:
            break
    patches = np.stack([grain[y:y + size, x:x + size] for _, y, x in picked]).astype(np.float16)
    np.savez_compressed(out, patches=patches, unit=unit, source=os.path.basename(src))
    print('SWATCH %s: %d patches of %d, %.4f units a texel, grain std %.3f, scores %s'
          % (out, len(patches), size, unit, float(patches.astype(np.float32).std()),
             [round(float(s), 3) for s, _, _ in picked]))
    preview = Image.new('L', (size * len(patches), size))
    for k, p in enumerate(patches.astype(np.float32)):
        preview.paste(Image.fromarray(np.clip(128 + p * 900, 0, 255).astype(np.uint8)), (k * size, 0))
    preview.save(os.path.splitext(out)[0] + '_preview.png')


if __name__ == '__main__':
    main()
