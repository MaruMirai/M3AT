"""Combing the mass's strips along the art's lines (dev_notes/hair.md, the kit's "Flow from the art's lines",
2026-12-10). Used by mass2.py (its `comb` switch, on), after mass.Mass.build and before the fit.

A strip's lines run from the source (a whorl's one point, or a parting) to its notches, and those ends are right; but
from a whorl every line is a near-straight ray down to the fringe, where the art draws its locks swept or curved. So
each strip's two edge lines (shared with its neighbours, so traced once) are drawn again in each view that sees them:
traced from the notch up the art's direction field (flow.Field; its sign kept agreeing with the last step), turning
more and more toward the line's source point as the field is less sure and as the trace runs long (COMB_HOME), until
it gets there. The vertices are spaced along the new path by their share of the old one's length; the pixel moves are
lifted onto the head's surface, each weighted by how squarely that place faces the view (a view sees the head's top
edge-on, where a pixel is a long way in depth), smoothed along the line, and each place kept at its distance from the
head's middle. The lines between a strip's edges move by a blend of the edges' moves, so a strip bends as one and
never twists (combed one by one they crumpled). The leaf below the notches is moved row by row with its middle line,
traced from the art's tip up to the notch row. Both ends of every line are held, so the mass stays joined and the
tips stay where the art draws them.
"""
import math, os
import numpy as np

import mass as M
import flow as FL

COMB_STEP = 0.5       # pixels a step of the trace
COMB_HOME = 1.6       # times the old line's length (in pixels) by which the trace is fully turned toward its source
COMB_LEAST = 0.15     # least field sureness that steers at all
COMB_MOST = 3.0       # times the old line's length the trace may run before it is sent straight home
COMB_DEPTH = 1.5     # a move's depth part at most this times its part across the view
COMB_ALONG = 2        # passes of smoothing along a line
COMB_STRENGTH = float(os.environ.get('COMB_STRENGTH', 1.0))  # share of the smoothed move made
COMB_LEAF = os.environ.get('COMB_NOLEAF') is None   # the leaves below the notches combed too
COMB_SEES = 0.45      # a line's mean facing toward a view from which that view combs it fully (blended below)


def pix(fr, rows, view, p):
    """A place's pixel x, y in a view (as score.project)."""
    Y = float(np.interp(-p[1], -rows, np.arange(256.0)))
    if view == 0:
        X = fr['midX'] + (fr['cx'] - p[0]) / fr['sx']
    elif view == 2:
        X = 255 - (fr['midX'] + (fr['cx'] - p[0]) / fr['sx'])
    else:
        X = fr['hz0'] + (p[2] - fr['back']) / fr['sz']
    return X, Y


def comb_line(F, fr, H, P, view):
    """A line's places P (source first, notch last) drawn again along the art in one view; None if it can't be."""
    fv = F.f[view]
    if fv is None:
        return None
    o, conf, _ = fv
    rows = fr['rows']
    XY = np.array([pix(fr, rows, view, p) for p in P])
    seg = np.linalg.norm(np.diff(XY, axis=0), axis=1)
    L = seg.sum()
    if L < 2:
        return None
    s_old = np.r_[0, np.cumsum(seg)] / L      # each vertex's share of the way, source 0 to notch 1
    home = XY[0]
    cur = XY[-1].copy()
    prev = XY[-2] - XY[-1]
    prev /= np.linalg.norm(prev) + 1e-9
    path = [cur.copy()]
    run = 0.0
    while True:
        to_home = home - cur
        dist = np.linalg.norm(to_home)
        if dist < COMB_STEP * 1.5 or run > COMB_MOST * L:
            path.append(home.copy())
            break
        to_home /= dist
        xi, yi = int(round(cur[0])), int(round(cur[1]))
        a = None
        c = 0.0
        if 0 <= xi < 256 and 0 <= yi < 256:
            c = float(conf[yi, xi])
            if c >= COMB_LEAST:
                a = o[yi, xi].copy()
                if a @ prev < 0:
                    a = -a
        # Home's pull: where the field is unsure, and more the longer the trace runs.
        h = max(1 - c, min(1.0, run / (COMB_HOME * L)) ** 2)
        d = to_home * h + (a * (1 - h) if a is not None else 0)
        nd = np.linalg.norm(d)
        d = to_home if nd < 1e-6 else d / nd
        cur = cur + d * COMB_STEP
        prev = d
        run += COMB_STEP
        path.append(cur.copy())
    path = np.array(path[::-1])        # source first
    sl = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    sl /= sl[-1] + 1e-12
    new = np.c_[np.interp(s_old, sl, path[:, 0]), np.interp(s_old, sl, path[:, 1])]
    return lift(fr, H, P, view, new - XY)


def lift(fr, H, P, view, dXY):
    """Pixel moves in a view as moves in cells along the head's surface at each place (the depth part solved so the move
    lies along the surface, held to COMB_DEPTH times the move across the view)."""
    sy = (fr['rows'][0] - fr['rows'][-1]) / 255.0
    n = (P - H.c) / H.r ** 2
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    out = np.zeros_like(P)
    dy = -dXY[:, 1] * sy
    if view in (0, 2):
        dx = -dXY[:, 0] * fr['sx'] if view == 0 else dXY[:, 0] * fr['sx']
        dz = -(n[:, 0] * dx + n[:, 1] * dy) / np.where(np.abs(n[:, 2]) > 0.2, n[:, 2], np.sign(n[:, 2] + 1e-9) * 0.2)
        lim = COMB_DEPTH * np.hypot(dx, dy)
        out[:, 0], out[:, 1], out[:, 2] = dx, dy, np.clip(dz, -lim, lim)
    else:
        dz = dXY[:, 0] * fr['sz']
        dx = -(n[:, 2] * dz + n[:, 1] * dy) / np.where(np.abs(n[:, 0]) > 0.2, n[:, 0], np.sign(n[:, 0] + 1e-9) * 0.2)
        lim = COMB_DEPTH * np.hypot(dz, dy)
        out[:, 0], out[:, 1], out[:, 2] = np.clip(dx, -lim, lim), dy, dz
    out[0] = 0
    out[-1] = 0
    return out


def vertex_facing(H, P, view):
    """Each place's facing toward a view (its outward direction's share toward it)."""
    n = (P - H.c) / H.r ** 2
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    return {0: n[:, 2], 1: -n[:, 0], 2: -n[:, 2], 3: n[:, 0]}[view]


def line_move(F, fr, H, P):
    """A line's moves (cells per place) from the views that see it, each place's move from a view weighted by how
    squarely that place faces it (a view sees the head's top edge-on: a pixel there is a long way in depth)."""
    acc = np.zeros_like(P)
    wsum = np.zeros(len(P))
    for view in (0, 1, 2, 3):
        w = np.clip((vertex_facing(H, P, view) - FL.FLOW_SEES) / (COMB_SEES - FL.FLOW_SEES), 0, 1)
        if w.max() <= 0:
            continue
        D = comb_line(F, fr, H, P, view)
        if D is None:
            continue
        acc += D * w[:, None]
        wsum += w
    D = np.where(wsum[:, None] > 0, acc / np.maximum(wsum, 1e-9)[:, None], 0) * np.minimum(wsum, 1)[:, None]
    # Smoothed along the line (no kinks), its ends held.
    for _ in range(COMB_ALONG):
        D[1:-1] = 0.25 * D[:-2] + 0.5 * D[1:-1] + 0.25 * D[2:]
    D[0] = D[-1] = 0
    return D * COMB_STRENGTH


def comb(kit, F, fr, strips):
    """Comb every strip's upper part (strips: (first vertex, count, lines across)): its two edge lines (shared with its
    neighbours, so traced once) moved along the art, the lines between moved by a blend of the two, so a strip
    bends as one and never twists within itself; each place kept at its distance from the head's middle."""
    H = kit.head
    V = np.array(kit.verts)
    V0 = V.copy()
    nrow = M.UPPER_ROWS + 1
    moves = {}

    def move_of(P):
        key = (tuple(np.round(P[0], 4)), tuple(np.round(P[-1], 4)))
        if key not in moves:
            moves[key] = line_move(F, fr, H, P)
        return moves[key]

    for v0, n, across in strips:
        G = np.arange(v0, v0 + n).reshape(-1, across)
        A = move_of(V0[G[:nrow, 0]])
        B = move_of(V0[G[:nrow, across - 1]])
        for k in range(across):
            idx = G[:nrow, k]
            f = k / (across - 1)
            P = V0[idx]
            Q = P + A * (1 - f) + B * f
            r = np.linalg.norm(P - H.c, axis=1, keepdims=True)
            V[idx] = H.c + (Q - H.c) / (np.linalg.norm(Q - H.c, axis=1, keepdims=True) + 1e-12) * r
        # The free part below the notches (a leaf to the tip): its middle line traced from the art's tip back up to
        # the notch row, both held; every row moved with it, so the leaf keeps its shape.
        if COMB_LEAF and len(G) > nrow:
            L = G[nrow - 1:]
            mid = (across - 1) / 2
            Pm = (V0[L[:, int(math.floor(mid))]] + V0[L[:, int(math.ceil(mid))]]) / 2
            D = line_move(F, fr, H, Pm)
            for q in range(1, len(L)):
                P = V0[L[q]]
                Q = P + D[q]
                r = np.linalg.norm(P - H.c, axis=1, keepdims=True)
                V[L[q]] = H.c + (Q - H.c) / (np.linalg.norm(Q - H.c, axis=1, keepdims=True) + 1e-12) * r
    for v0, n, across in strips:
        rows = n // across
        kit.norms[v0:v0 + n] = [tuple(x) for x in M.strip_normals(V[v0:v0 + n].reshape(rows, across, 3), H, 0.1)]
    kit.verts = [tuple(p) for p in V]
