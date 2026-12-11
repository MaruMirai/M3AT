"""Spikes on the top and sides of the hair, read from the art (mass2.py's "spikes"): the mass hangs every lock down
from the crown, so the points spiky styles draw standing up and out (AFU M03, SideSpikes, Firestarter, a mohawk's
crest) were lost, and the fit's stretch (smoothed over the fan) can't make points. Here the outline of the art over
the head's middle is read as a fan of FAN_BIN degree bins round the middle, front and side sprites; a peak standing
SPIKE_PROM pixels over the dips either side and SPIKE_OUT past the mesh becomes a spike: a tapered diamond-section
cone from inside the hair to the drawn tip, its base as wide as the peak's foot. A front peak takes its depth from a
side peak at about its height (the same spike seen from the side), else the head's middle; a side peak not matched
to a front one stands at the head's middle across.
"""
import math
import numpy as np

import kit as K
import score as S
import fit as FIT

FAN_BIN = 2           # degrees
FOOT_AT = 0.8         # share of the way down from a peak to its dips where its foot is taken
SPIKE_PROM = 5        # pixels a peak stands over the lowest outline within SPIKE_SPAN bins either side
SPIKE_SPAN = 9        # bins
SPIKE_OUT = 3         # pixels the peak stands past the mesh
SPIKE_MOST = 9        # spikes a view at most (the most prominent)
SPIKE_ROOT = 0.8      # the spike's root this share of the way out to the mesh's edge (buried in the hair)
SPIKE_RINGS = 4
ROOT_NEAR = 0.03      # cells: a spike's root at most this far from the hair's nearest vertex
SPIKE_DEPTH = 0.7     # a spike's depth (along the view) over its width
MATCH_ROWS = 7        # rows a side peak may be off a front one's height to be the same spike


def fan_outline(mask, cX, cY, nb):
    """Per bin (0 the picture's right, over the top to 180), the farthest pixel's distance and its (x, y)."""
    ys, xs = np.nonzero(mask)
    sel = ys <= cY
    dx, dy = xs[sel] - cX, cY - ys[sel]
    ang = np.degrees(np.arctan2(dy, dx))
    r = np.hypot(dx, dy)
    b = np.clip((ang / FAN_BIN).astype(int), 0, nb - 1)
    out = np.zeros(nb)
    at = np.zeros((nb, 2))
    order = np.argsort(r)
    for i in order:   # the farthest last wins
        out[b[i]] = r[i]
        at[b[i]] = (xs[sel][i], ys[sel][i])
    return out, at


def peaks(fr, H, art, mesh, view):
    cX, cY, _ = S.project(fr, fr['rows'], H.c[None], view)
    cX, cY = float(cX[0]), float(cY[0])
    nb = int(180 / FAN_BIN)
    ar, at = fan_outline(FIT.erode(art, 1), cX, cY, nb)
    mr, _ = fan_outline(mesh, cX, cY, nb)
    found = []
    for i in range(nb):
        if ar[i] <= 0:
            continue
        lo, hi = max(0, i - 2), min(nb, i + 3)
        if ar[i] < ar[lo:hi].max():
            continue
        left = ar[max(0, i - SPIKE_SPAN):i]
        right = ar[i + 1:i + 1 + SPIKE_SPAN]
        if len(left) == 0 or len(right) == 0:
            continue
        dl, dr = ar[i] - left.min(), ar[i] - right.min()
        if min(dl, dr) < SPIKE_PROM or ar[i] - mr[i] < SPIKE_OUT:
            continue
        # Its foot: the bins either side down to a quarter of the way (a cone's base, wider than at half height).
        half = ar[i] - min(dl, dr) * FOOT_AT
        a = i
        while a > 0 and ar[a - 1] > half and i - a < SPIKE_SPAN:
            a -= 1
        b = i
        while b < nb - 1 and ar[b + 1] > half and b - i < SPIKE_SPAN:
            b += 1
        found.append({'bin': i, 'prom': min(dl, dr), 'tip': at[i], 'foot': (a - 0.5, b + 0.5), 'r': ar[i], 'mesh_r': mr[i],
                      'cX': cX, 'cY': cY})
    # Several maxima on one flat-topped peak: the first only.
    keep = []
    for p in sorted(found, key=lambda p: -p['prom']):
        if all(abs(p['bin'] - q['bin']) > 3 for q in keep):
            keep.append(p)
    return keep[:SPIKE_MOST]


def to_game(fr, view, X, Y, depth):
    y = float(np.interp(Y, np.arange(256.0), fr['rows']))
    if view == 0:
        return np.array([fr['cx'] - (X - fr['midX']) * fr['sx'], y, depth])
    return np.array([depth, y, fr['back'] + (X - fr['hz0']) * fr['sz']])


def build(kit, fr, art):
    H = kit.head
    V = np.array(kit.verts)
    F = np.array(kit.faces)
    made = 0
    sil = {v: FIT.plain(fr, V, F, v) for v in (0, 1) if v in art}
    front = peaks(fr, H, art[0], sil[0], 0) if 0 in art else []
    side = peaks(fr, H, art[1], sil[1], 1) if 1 in art else []
    used = set()
    for p in front:
        # Depth from a side peak at about its height, else the head's middle.
        z = H.c[2]
        for k, q in enumerate(side):
            if k not in used and abs(q['tip'][1] - p['tip'][1]) <= MATCH_ROWS:
                z = fr['back'] + (q['tip'][0] - fr['hz0']) * fr['sz']
                used.add(k)
                break
        tip = to_game(fr, 0, p['tip'][0], p['tip'][1], z)
        made += spike(kit, fr, p, tip, 0, made)
    for k, q in enumerate(side):
        if k in used:
            continue
        tip = to_game(fr, 1, q['tip'][0], q['tip'][1], H.c[0])
        made += spike(kit, fr, q, tip, 1, made)
    return made


def spike(kit, fr, p, tip, view, idx):
    """A cone from inside the hair toward the head's middle to tip, its base the peak's foot wide."""
    H = kit.head
    d = tip - H.c
    if view == 0:
        d[2] = 0.0
    else:
        d[0] = 0.0
    dn = d / (np.linalg.norm(d) + 1e-12)
    px = fr['sx'] if view == 0 else fr['sz']
    root_r = p['mesh_r'] * px * SPIKE_ROOT
    root = tip - dn * (np.linalg.norm(d) - root_r) if np.linalg.norm(d) > root_r else H.c + dn * root_r
    # Root on the same depth as the tip, a little in from it toward the head.
    width = max((p['foot'][1] - p['foot'][0]) * math.radians(FAN_BIN) * p['r'] * px, 0.02)
    # Its root must be in the hair (a front peak given a side peak's depth that is another lock floated off the head).
    hair = np.array(kit.verts)
    if len(hair) and np.sqrt(((hair - root) ** 2).sum(1)).min() > ROOT_NEAR:
        return 0
    T = tip - root
    L = np.linalg.norm(T)
    if L < 0.015:
        return 0
    T /= L
    # Across: in the view's plane, square to the spike; depth: along the view.
    view_axis = np.array([0, 0, 1.0]) if view == 0 else np.array([1.0, 0, 0])
    A = np.cross(view_axis, T)
    A /= np.linalg.norm(A) + 1e-12
    Dp = np.cross(T, A)
    Vs, Ns, UVs = [], [], []
    var = (idx * 5) % K.VARIANTS
    corners = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    for k in range(SPIKE_RINGS):
        t = k / SPIKE_RINGS
        w = 0.5 * width * (1 - t) ** 0.9
        c = root + T * L * t
        for j, (a, b) in enumerate(corners):
            Vs.append(c + A * a * w + Dp * b * w * SPIKE_DEPTH)
            n = A * a + Dp * b + T * 0.3
            Ns.append(n / np.linalg.norm(n))
            UVs.append(((var + 0.04 + 0.92 * (j % 2)) / K.VARIANTS, K.LOCK_V0 + (0.05 + 0.3 * t) * (K.LOCK_V1 - K.LOCK_V0)))
    Vs.append(tip)
    Ns.append(T)
    UVs.append(((var + 0.5) / K.VARIANTS, K.LOCK_V0 + 0.36 * (K.LOCK_V1 - K.LOCK_V0)))
    Fs = []
    for k in range(SPIKE_RINGS - 1):
        for j in range(4):
            a, b = k * 4 + j, k * 4 + (j + 1) % 4
            Fs += [(a, b + 4, b), (a, a + 4, b + 4)]
    last = (SPIKE_RINGS - 1) * 4
    for j in range(4):
        Fs.append((last + j, len(Vs) - 1, last + (j + 1) % 4))
    kit.add(np.array(Vs), np.array(Ns), np.array(UVs), Fs)
    kit.parts.append({'part': 'spike', 'view': view, 'tip': [round(float(v), 3) for v in tip], 'width': round(width, 3)})
    return 1
