"""How well a mass's strips run the way the art's lines do: per style, the mean angle (degrees) between each strip
segment facing a view and the art's direction under it (flow.Field), weighted by how sure the field is there, over
the front, side and back sprites. Lower is better.

    python3 anim_scripts/hair_kit/flowscore.py <build folder> <label=mass folder> [...] -- <style> [...]
"""
import json, math, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K
import score as S
import flow as FL


def angle(build, fr, H, folder, st, F=None):
    jp = os.path.join(folder, st + '.kit.json')
    if not os.path.exists(jp):
        return None
    info = json.load(open(jp))
    if 'strips' not in info:
        return None
    V, _ = S.read_mesh(os.path.join(folder, st + '.txt'))
    if F is None:
        F = FL.Field(K.Sprites(os.path.join(build, 'sprites', st), fr), fr, H)
    num = den = 0.0
    for view in (0, 1, 2):
        if F.f[view] is None:
            continue
        o, conf, _ = F.f[view]
        X, Y, D = S.project(fr, fr['rows'], V, view)
        c = {0: H.c[2], 1: H.c[0], 2: -H.c[2]}[view]
        for v0, n, across in info['strips']:
            G = np.arange(v0, v0 + n).reshape(-1, across)
            a, b = G[:-1].ravel(), G[1:].ravel()
            ok = (D[a] + D[b]) / 2 > c
            dx, dy = X[b] - X[a], Y[b] - Y[a]
            L = np.hypot(dx, dy)
            ok &= L > 0.5
            mx = np.clip(np.round((X[a] + X[b]) / 2).astype(int), 0, 255)
            my = np.clip(np.round((Y[a] + Y[b]) / 2).astype(int), 0, 255)
            w = conf[my, mx] * ok * L
            cosv = np.abs(dx * o[my, mx, 0] + dy * o[my, mx, 1]) / (L + 1e-9)
            ang = np.degrees(np.arccos(np.clip(cosv, 0, 1)))
            num += (w * ang).sum()
            den += w.sum()
    return num / den if den > 0 else None


def main():
    a = sys.argv[1:]
    cut = a.index('--')
    build, kits, ids = a[0], [k.split('=', 1) for k in a[1:cut]], a[cut + 1:]
    fr = K.read_frame(os.path.join(build, 'frame.txt'))
    H = K.Head(fr)
    tot = {lab: [] for lab, _ in kits}
    print('style\t' + '\t'.join(l for l, _ in kits))
    for st in ids:
        F = FL.Field(K.Sprites(os.path.join(build, 'sprites', st), fr), fr, H)
        vals = [angle(build, fr, H, f, st, F) for _, f in kits]
        print(st + '\t' + '\t'.join('-' if v is None else '%.1f' % v for v in vals))
        if all(v is not None for v in vals):
            for (lab, _), v in zip(kits, vals):
                tot[lab].append(v)
    print('mean\t' + '\t'.join('%.1f' % np.mean(tot[l]) if tot[l] else '-' for l, _ in kits) + '\t(%d styles)' % len(next(iter(tot.values()))))


if __name__ == '__main__':
    main()
