"""Tails, drills and braids read from the art (mass2.py's "arttails"): the hair the art draws that the mesh doesn't
cover (front and back sprites), in connected pieces, each made a tube down its middle: per few rows of the sprite its
middle and width across, its depth and thickness from the side sprite (the uncovered hair there in the same rows, or
behind the head's middle). Braids keep the art's bulges (the width is read per row), drills their taper. The root is
carried up into the mass so it grows out of the hair.

Each tube: TUBE_SIDES round, a ring every RING_PX rows, the lock texture wound round in TUBE_LOCKS stripes.
"""
import math
import numpy as np

import kit as K
import score as S
import fit as FIT

LEAST_PX = 70        # pixels: a smaller uncovered piece is left (a stray tip, the outline)
RING_PX = 7          # sprite rows between a tube's rings
TUBE_SIDES = 8
TUBE_SMOOTH = 4      # passes the path and widths are smoothed (the art's per-row read is lumpy)
TUBE_LOCKS = 2       # lock stripes round a tube
ROOT_UP = 14         # pixels the tube is carried on up into the mass above the piece's top
DEPTH_LEAST = 0.75   # a tube's depth at least this share of its width (hair tails are round, not ribbons)
ROUND = 0.9          # a tube's thickness (depth) at most this share of its width, when the side sprite doesn't say
SLAB_PX = 20         # pixels: a piece whose middle half width is more is volume, not a tail
WIDEST_PX = 26       # half widths (pixels) held to this (a piece that is a whole slab of hair is no tail)
BAND_PX = 9          # pixels: the band over the head left to the fit
RUN_SLACK = 12       # pixels
EDGE_PX = 4          # pixels from the mesh an uncovered pixel must be to count
AWAY_PX = 8          # pixels from the mesh
AWAY_SHARE = 0.35    # share of a piece past AWAY_PX from the mesh for it to be a tail
BUN_LEAST = 110      # pixels: a smaller piece over the head is left (a tuft the fit stretches to)
BUN_SINK = 0.9       # share of a bun's least radius the hair must come within of its middle
BUN_GRID = (8, 12)   # a bun's rings and points round
CROWN_SHARE = 0.6    # share of the head's half width either side of its middle a crown tuft is taken in
OVER_HEAD = 0.4      # share of a piece's top over the head past which it is no tail
GATHER = (0.5, 0.85)   # a tube's first rings' share of their width
TALL_LEAST = 14      # rows a piece must run down to be a tail


def dilate(m, px):
    m = m.copy()
    for _ in range(px):
        e = m.copy()
        e[1:] |= m[:-1]
        e[:-1] |= m[1:]
        e[:, 1:] |= m[:, :-1]
        e[:, :-1] |= m[:, 1:]
        m = e
    return m


def components(mask):
    """Connected pieces (4-way) of a mask, as lists of (row, col) arrays, biggest first."""
    lab = np.zeros(mask.shape, int)
    out = []
    ys, xs = np.nonzero(mask)
    n = 0
    for y0, x0 in zip(ys, xs):
        if lab[y0, x0]:
            continue
        n += 1
        stack = [(y0, x0)]
        lab[y0, x0] = n
        pts = []
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < 256 and 0 <= xx < 256 and mask[yy, xx] and not lab[yy, xx]:
                    lab[yy, xx] = n
                    stack.append((yy, xx))
        out.append(np.array(pts))
    out.sort(key=len, reverse=True)
    return out


def px_to_x(fr, X, view):
    if view == 0:
        return fr['cx'] - (X - fr['midX']) * fr['sx']
    # The back sprite's column is 255 less the front's (HairBuilder).
    return fr['cx'] - ((255 - X) - fr['midX']) * fr['sx']


def px_to_z(fr, X):
    return fr['back'] + (X - fr['hz0']) * fr['sz']


def row_to_y(fr, r):
    rt = fr['rows']
    return float(np.interp(r, np.arange(256.0), rt))


def build(kit, fr, art, V, F):
    """Adds the tubes to kit (its verts, faces...) for the art's uncovered pieces; V, F the mesh so far."""
    H = kit.head
    made = []
    sil = {v: FIT.plain(fr, V, F, v) for v in (0, 1, 2) if v in art}
    heads = S.head_mask(fr)
    taken = []   # (x0, x1, y0, y1) in cells of tubes made, so a tail seen front and back is made once
    for view in (0, 2):
        if view not in art:
            continue
        miss = FIT.erode(art[view], 1) & ~dilate(sil[view], 2)
        # Not the thin band the art's outline stands out past the mesh over the head (the fit covers it; left in, it
        # joins two twin tails into one piece across the crown).
        cX, cY = [float(a[0]) for a in S.project(fr, fr['rows'], H.c[None], view)[:2]]
        band = dilate(sil[view], BAND_PX)
        band[int(cY):] = False
        miss &= ~band
        head = heads[view]
        away = FIT.distance_out(sil[view])
        # Not the thin band along the mesh's edge anywhere (it led Flowy's flares up the side to the crown).
        miss &= away > EDGE_PX
        for comp in components(miss):
            if len(comp) < LEAST_PX:
                break
            rows = comp[:, 0]
            if rows.max() - rows.min() < TALL_LEAST:
                continue
            # A tail hangs: a piece ending above the head's middle is a bun (or a tuft), not one.
            if rows.max() < cY + 4:
                if len(comp) >= BUN_LEAST and beyond_fit(comp, away, cX, cY):
                    for part in split_wide(comp):
                        if len(part) >= BUN_LEAST // 2:
                            bun_of(kit, fr, art, sil, view, part, taken)
                continue
            # A tail grows from beside the head (twin tails' ties) or below it; a piece whose top lies over the head
            # in this view is a lock the mass ran short of (Scrapper's long side lock), not a tail.
            # Most of a tail lies well away from the mesh; a band along its edge (the mesh narrower than the art) is
            # the fit's to close.
            if not beyond_fit(comp, away, cX, cY):
                continue
            top = comp[rows <= rows.min() + max(4, (rows.max() - rows.min()) * 0.2)]
            if head[top[:, 0], top[:, 1]].mean() > OVER_HEAD:
                continue
            # Not a tuft over the middle of the crown (F09's ran on down the side as one tube): pixels above the
            # head's top and over its middle are left out (twin tails' ties stand above it too, but beside it).
            hy, hx = np.nonzero(head)
            if len(hy):
                hw = (hx.max() - hx.min()) / 2
                crown = (comp[:, 0] < hy.min()) & (np.abs(comp[:, 1] - cX) < CROWN_SHARE * hw)
                if crown.any():
                    comp = comp[~crown]
                    if len(comp) < LEAST_PX or comp[:, 0].max() - comp[:, 0].min() < TALL_LEAST:
                        continue
            # From the first rows clear of the fit's reach (Flowy's flares are joined to the crown by a band up the
            # side the fit closes: a tube up it stood as a horn).
            past = past_reach(comp, away, cX, cY)
            rr_, n_ = np.unique(comp[past, 0], return_counts=True)
            clear = rr_[n_ >= 3]
            if len(clear):
                comp = comp[comp[:, 0] >= clear[0] - 2]
                if comp[:, 0].max() - comp[:, 0].min() < TALL_LEAST:
                    continue
            got = tube_of(kit, fr, art, sil, view, comp, taken)
            if got:
                made.append(got)
    return made


def beyond_fit(comp, away, cX, cY):
    """Whether enough of a piece lies past what the fit can stretch the mesh to (fit.FIT_RANGE's top, about a quarter
    of a place's distance from the head's middle, and AWAY_PX at least): a tail or bun, not hair the mesh is a little
    narrow for (Flowy's wide sides grew up into horns)."""
    return (past_reach(comp, away, cX, cY)).mean() >= AWAY_SHARE


def past_reach(comp, away, cX, cY):
    """Per pixel of a piece, whether it lies past the fit's reach (beyond_fit)."""
    r = np.hypot(comp[:, 1] - cX, comp[:, 0] - cY)
    reach = np.where(comp[:, 0] < cY, np.maximum(AWAY_PX, r * (1 - 1 / FIT.FIT_RANGE[1])), AWAY_PX)   # over the
    # head the fit stretches by the fan; below it the rows' stretch is the hanging hair's, which tails hang clear of
    return away[comp[:, 0], comp[:, 1]] > reach


def split_wide(comp):
    """A piece much wider than tall split at its narrowest column in its middle stretch (Cute's two buns and the bow
    between them came out as one flat bun), again while it can be."""
    c0, c1 = comp[:, 1].min(), comp[:, 1].max()
    r0, r1 = comp[:, 0].min(), comp[:, 0].max()
    w, h = c1 - c0 + 1, r1 - r0 + 1
    if w < 1.6 * h or w < 12:
        return [comp]
    cnt = np.bincount(comp[:, 1] - c0, minlength=w)
    lo, hi = int(w * 0.25), int(w * 0.75)
    k = lo + int(np.argmin(cnt[lo:hi]))
    if cnt[k] > 0.6 * cnt.max():
        return [comp]
    cut = c0 + k
    a, b = comp[comp[:, 1] < cut], comp[comp[:, 1] > cut]
    return split_wide(a) + split_wide(b)


def tube_of(kit, fr, art, sil, view, comp, taken):
    H = kit.head
    r0, r1 = comp[:, 0].min(), comp[:, 0].max()
    # Per ring: the piece's middle and half width in this view's rows.
    rs = list(range(r0, r1 + 1, RING_PX))
    if rs[-1] != r1:
        rs.append(r1)
    cx, hw, rr = [], [], []
    for r in rs:
        sel = np.abs(comp[:, 0] - r) <= RING_PX // 2
        if not sel.any():
            continue
        xs = comp[sel, 1]
        here = comp[sel & (comp[:, 0] == r), 1] if (sel & (comp[:, 0] == r)).any() else xs
        lo, hi = here.min(), here.max()
        # The art's whole run of hair round it at this row (the mesh may cover part of the tail), no more than
        # RUN_SLACK beyond the uncovered part either side.
        row = art[view][r]
        c = int((lo + hi) // 2)
        if row[c]:
            a = c
            while a > 0 and row[a - 1] and a > lo - RUN_SLACK:
                a -= 1
            b = c
            while b < 255 and row[b + 1] and b < hi + RUN_SLACK:
                b += 1
            lo, hi = min(lo, a), max(hi, b)
        cx.append((lo + hi) / 2)
        hw.append(min((hi - lo + 1) / 2, WIDEST_PX))
        rr.append(r)
    if len(rr) < 3:
        return None
    cx, hw, rr = np.array(cx, float), np.array(hw, float), np.array(rr, float)
    # A slab of hair (puffed volume), not a tail: left to the fit.
    if np.median(hw) > SLAB_PX:
        return None
    # Carried up into the mass: ROOT_UP rows straight on up, along the art's hair if it has some there.
    up = []
    for k in range(1, ROOT_UP // RING_PX + 1):
        r = rr[0] - RING_PX * k
        if r < 0:
            break
        up.append(r)
    if up:
        # Toward the head's middle across, as a tail's root leans into the hair it grows from.
        mid = fr['midX'] if view == 0 else 255 - fr['midX']
        lean = np.clip((mid - cx[0]) * 0.25, -RING_PX, RING_PX)
        rr = np.r_[up[::-1], rr]
        cx = np.r_[cx[0] + lean * np.arange(len(up), 0, -1), cx]
        hw = np.r_[np.full(len(up), hw[0] * 0.85), hw]
    xs = np.array([px_to_x(fr, c, view) for c in cx])
    ys = np.array([row_to_y(fr, r) for r in rr])
    wx = hw * fr['sx']
    # Overlap with a tube already made (the same tail seen from the other side).
    box = (xs.min() - wx.max(), xs.max() + wx.max(), ys.min(), ys.max())
    for b in taken:
        ox = max(0, min(box[1], b[1]) - max(box[0], b[0])) / max(box[1] - box[0], 1e-6)
        oy = max(0, min(box[3], b[3]) - max(box[2], b[2])) / max(box[3] - box[2], 1e-6)
        if ox > 0.5 and oy > 0.5:
            return None
    # Depth from the side sprite: per ring, the run of hair in that row nearest the ring above's depth (starting a
    # little behind the head's middle; behind it for a tail seen from the back), its middle and half its width.
    zs, wz = [], []
    side = art.get(1)
    z = H.c[2] - (0.5 if view == 2 else 0.2) * H.r[2]
    for r, w in zip(rr, wx):
        ri = int(round(r))
        if side is not None and 0 <= ri < 256 and side[ri].any():
            cols = np.nonzero(side[ri])[0]
            cuts = np.nonzero(np.diff(cols) > 1)[0]
            runs = np.split(cols, cuts + 1)
            mids = [px_to_z(fr, (q.min() + q.max()) / 2) for q in runs]
            k = int(np.argmin([abs(m - z) for m in mids]))
            q = runs[k]
            z = mids[k]
            d = (q.max() - q.min() + 1) / 2 * fr['sz']
            wz.append(min(max(d, w * DEPTH_LEAST), w * 1.2))
        else:
            wz.append(w * ROUND)
        zs.append(z)
    zs = np.array(zs)
    wz = np.array(wz)
    # Smooth the path and widths a little (the art's per-row read is noisy).
    for arr in (xs, zs):
        for _ in range(TUBE_SMOOTH):
            arr[1:-1] = 0.25 * arr[:-2] + 0.5 * arr[1:-1] + 0.25 * arr[2:]
    for arr in (wx, wz):
        for _ in range(TUBE_SMOOTH):
            arr[1:-1] = (arr[:-2] + arr[1:-1] + arr[2:]) / 3
    spine = np.c_[xs, ys, zs]
    # A point at the end, and a gathered root (where a tie would be) at the top.
    wx[-1] *= 0.15
    wz[-1] *= 0.15
    for k, g in enumerate(GATHER):
        if k < len(wx) - 2:
            wx[k] *= g
            wz[k] *= g
    var0 = len(taken) * 3
    def uv_strip(f):
        x = abs(((f * TUBE_LOCKS) % 1.0) * 2 - 1)
        return (var0 % K.VARIANTS + 0.04 + 0.92 * x) / K.VARIANTS
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spine, axis=0), axis=1))]
    def v_of(k):
        return K.LOCK_V0 + min((0.1 + seg[k]) / K.SPAN, 1) * (K.LOCK_V1 - K.LOCK_V0)
    Vt, Nt, UVt, Ft = K.tube(spine, wx, wz, np.tile([1.0, 0, 0], (len(spine), 1)), TUBE_SIDES, uv_strip, v_of)
    kit.add(Vt, Nt, UVt, Ft)
    taken.append(box)
    kit.parts.append({'part': 'art tail', 'view': view, 'rows': [int(rr[0]), int(rr[-1])], 'rings': len(spine),
                      'top': [round(float(v), 3) for v in spine[0]], 'tip': [round(float(v), 3) for v in spine[-1]]})
    return True


def bun_of(kit, fr, art, sil, view, comp, taken):
    """A bun: an ellipsoid over the piece (its middle and half extents across and down in this view, its depth from the
    side sprite's hair outside the mesh in the same rows, else the head's middle), sunk a little toward the head so it
    sits on the hair; the lock texture wound round it from its top."""
    H = kit.head
    r0, r1 = comp[:, 0].min(), comp[:, 0].max()
    c0, c1 = comp[:, 1].min(), comp[:, 1].max()
    x = px_to_x(fr, (c0 + c1) / 2, view)
    y = row_to_y(fr, (r0 + r1) / 2)
    rx = (c1 - c0 + 1) / 2 * fr['sx']
    ry = abs(row_to_y(fr, r0) - row_to_y(fr, r1)) / 2
    box = (x - rx, x + rx, y - ry, y + ry)
    for b in taken:
        ox = max(0, min(box[1], b[1]) - max(box[0], b[0])) / max(box[1] - box[0], 1e-6)
        oy = max(0, min(box[3], b[3]) - max(box[2], b[2])) / max(box[3] - box[2], 1e-6)
        if ox > 0.5 and oy > 0.5:
            return None
    z, rz = H.c[2], rx
    side = art.get(1)
    if side is not None and 1 in sil:
        out = FIT.erode(side, 1) & ~dilate(sil[1], 2)
        cols = np.nonzero(out[r0:r1 + 1].any(0))[0]
        if len(cols) >= 3:
            z = px_to_z(fr, (cols.min() + cols.max()) / 2)
            rz = float(np.clip((cols.max() - cols.min() + 1) / 2 * fr['sz'], 0.6 * rx, 1.3 * rx))
    c = np.array([x, y, z])
    # Sunk toward the head's middle until the hair is within BUN_SINK of its size from its middle, so no gap shows
    # under it (a fixed fifth left F81's top knot floating).
    d = c - H.c
    d /= np.linalg.norm(d) + 1e-12
    hair = np.array(kit.verts)
    r_min = min(rx, ry, rz)
    for _ in range(60):
        if not len(hair) or np.sqrt(((hair - c) ** 2).sum(1)).min() <= BUN_SINK * r_min:
            break
        c = c - d * 0.004
    nv, nu = BUN_GRID
    Vb, Nb, UVb = [], [], []
    var = len(taken) % K.VARIANTS
    for i in range(nv + 1):
        th = np.pi * i / nv
        for j in range(nu):
            ph = 2 * np.pi * j / nu
            e = np.array([math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)])
            Vb.append(c + e * [rx, ry, rz])
            n = e / np.array([rx, ry, rz])
            Nb.append(n / np.linalg.norm(n))
            xx = abs(((j / nu * 3) % 1.0) * 2 - 1)
            UVb.append(((var + 0.04 + 0.92 * xx) / K.VARIANTS, K.LOCK_V0 + (0.04 + 0.3 * i / nv) * (K.LOCK_V1 - K.LOCK_V0)))
    Fb = []
    for i in range(nv):
        for j in range(nu):
            a = i * nu + j
            b = i * nu + (j + 1) % nu
            cc = (i + 1) * nu + (j + 1) % nu
            dd = (i + 1) * nu + j
            if i > 0:
                Fb.append((a, dd, cc))
            if i < nv - 1:
                Fb.append((a, cc, b))
    kit.add(np.array(Vb), np.array(Nb), np.array(UVb), Fb)
    taken.append(box)
    kit.parts.append({'part': 'art bun', 'view': view, 'centre': [round(float(v), 3) for v in c],
                      'radii': [round(float(rx), 3), round(float(ry), 3), round(float(rz), 3)]})
    return True
